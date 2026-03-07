"""
Health Check Service

Provides comprehensive health monitoring for all system components including
database, Redis, AI models, and external dependencies. Used for container
orchestration, load balancing, and system monitoring.
"""

import asyncio
import time
from typing import Dict, Any, Optional
from datetime import datetime
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings

logger = structlog.get_logger()


class HealthCheckService:
    """Service for monitoring system health and component status."""
    
    def __init__(self):
        """Initialize health check service."""
        self.start_time = time.time()
        self.last_check_time: Optional[float] = None
        self.check_results: Dict[str, Any] = {}
    
    async def check_database(self, db: AsyncSession) -> Dict[str, Any]:
        """
        Check database connectivity and performance.
        
        Args:
            db: Database session
            
        Returns:
            Database health status with connection info
        """
        try:
            start = time.time()
            
            # Simple query to check connectivity
            result = await db.execute(text("SELECT 1"))
            # Just execute the query, don't need to fetch the result
            
            # Check connection pool status
            pool = db.get_bind().pool
            pool_size = pool.size()
            checked_out = pool.checkedout()
            
            latency = time.time() - start
            
            return {
                "status": "healthy",
                "latency_ms": round(latency * 1000, 2),
                "pool_size": pool_size,
                "connections_in_use": checked_out,
                "connections_available": pool_size - checked_out
            }
        except Exception as e:
            logger.error("Database health check failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e)
            }
    
    async def check_redis(self) -> Dict[str, Any]:
        """
        Check Redis connectivity and performance.
        
        Returns:
            Redis health status
        """
        try:
            import redis.asyncio as redis
            
            start = time.time()
            
            # Connect to Redis
            redis_client = redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True
            )
            
            # Ping Redis
            await redis_client.ping()
            
            # Get Redis info
            info = await redis_client.info()
            
            latency = time.time() - start
            
            await redis_client.close()
            
            return {
                "status": "healthy",
                "latency_ms": round(latency * 1000, 2),
                "version": info.get("redis_version", "unknown"),
                "connected_clients": info.get("connected_clients", 0),
                "used_memory_human": info.get("used_memory_human", "unknown")
            }
        except Exception as e:
            logger.error("Redis health check failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e)
            }
    
    async def check_ai_models(self, model_service) -> Dict[str, Any]:
        """
        Check AI model availability and readiness.
        
        Args:
            model_service: Model service instance
            
        Returns:
            AI model health status
        """
        try:
            models_status = {
                "text_model": {
                    "loaded": model_service.text_model is not None,
                    "version": model_service.text_model_version
                },
                "voice_model": {
                    "loaded": model_service.voice_model is not None,
                    "version": model_service.voice_model_version
                },
                "device": str(model_service.device),
                "gpu_available": model_service.device.type == "cuda"
            }
            
            # Check if at least one model is loaded
            if models_status["text_model"]["loaded"] or models_status["voice_model"]["loaded"]:
                return {
                    "status": "healthy",
                    **models_status
                }
            else:
                return {
                    "status": "degraded",
                    "message": "No models loaded",
                    **models_status
                }
        except Exception as e:
            logger.error("AI model health check failed", error=str(e))
            return {
                "status": "unhealthy",
                "error": str(e)
            }
    
    async def check_disk_space(self) -> Dict[str, Any]:
        """
        Check available disk space for models, reports, and backups.
        
        Returns:
            Disk space status
        """
        try:
            import shutil
            
            paths = {
                "models": "/app/models",
                "reports": "/app/reports",
                "backups": "/app/backups"
            }
            
            disk_status = {}
            
            for name, path in paths.items():
                try:
                    usage = shutil.disk_usage(path)
                    disk_status[name] = {
                        "total_gb": round(usage.total / (1024**3), 2),
                        "used_gb": round(usage.used / (1024**3), 2),
                        "free_gb": round(usage.free / (1024**3), 2),
                        "percent_used": round((usage.used / usage.total) * 100, 2)
                    }
                except Exception as e:
                    disk_status[name] = {"error": str(e)}
            
            # Check if any path has less than 10% free space
            low_space = any(
                info.get("percent_used", 0) > 90 
                for info in disk_status.values() 
                if "error" not in info
            )
            
            return {
                "status": "warning" if low_space else "healthy",
                "paths": disk_status
            }
        except Exception as e:
            logger.error("Disk space check failed", error=str(e))
            return {
                "status": "unknown",
                "error": str(e)
            }
    
    async def check_memory(self) -> Dict[str, Any]:
        """
        Check system memory usage.
        
        Returns:
            Memory usage status
        """
        try:
            import psutil
            
            memory = psutil.virtual_memory()
            
            return {
                "status": "warning" if memory.percent > 90 else "healthy",
                "total_gb": round(memory.total / (1024**3), 2),
                "available_gb": round(memory.available / (1024**3), 2),
                "used_gb": round(memory.used / (1024**3), 2),
                "percent_used": round(memory.percent, 2)
            }
        except Exception as e:
            logger.error("Memory check failed", error=str(e))
            return {
                "status": "unknown",
                "error": str(e)
            }
    
    async def comprehensive_health_check(
        self,
        db: AsyncSession,
        model_service
    ) -> Dict[str, Any]:
        """
        Perform comprehensive health check of all system components.
        
        Args:
            db: Database session
            model_service: Model service instance
            
        Returns:
            Complete system health status
        """
        self.last_check_time = time.time()
        
        # Run all checks concurrently
        database_check, redis_check, models_check, disk_check, memory_check = await asyncio.gather(
            self.check_database(db),
            self.check_redis(),
            self.check_ai_models(model_service),
            self.check_disk_space(),
            self.check_memory(),
            return_exceptions=True
        )
        
        # Handle exceptions from concurrent checks
        def safe_result(result, name):
            if isinstance(result, Exception):
                logger.error(f"{name} check failed", error=str(result))
                return {"status": "error", "error": str(result)}
            return result
        
        database_status = safe_result(database_check, "Database")
        redis_status = safe_result(redis_check, "Redis")
        models_status = safe_result(models_check, "Models")
        disk_status = safe_result(disk_check, "Disk")
        memory_status = safe_result(memory_check, "Memory")
        
        # Determine overall status
        statuses = [
            database_status.get("status"),
            redis_status.get("status"),
            models_status.get("status"),
            disk_status.get("status"),
            memory_status.get("status")
        ]
        
        if "unhealthy" in statuses or "error" in statuses:
            overall_status = "unhealthy"
        elif "degraded" in statuses or "warning" in statuses:
            overall_status = "degraded"
        else:
            overall_status = "healthy"
        
        uptime = time.time() - self.start_time
        
        result = {
            "status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": round(uptime, 2),
            "service": "depression-analysis-crm",
            "version": "1.0.0",
            "components": {
                "database": database_status,
                "redis": redis_status,
                "ai_models": models_status,
                "disk": disk_status,
                "memory": memory_status
            }
        }
        
        self.check_results = result
        
        return result
    
    async def liveness_check(self) -> Dict[str, Any]:
        """
        Simple liveness check for Kubernetes/Docker.
        
        Returns:
            Basic liveness status
        """
        return {
            "status": "alive",
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": round(time.time() - self.start_time, 2)
        }
    
    async def readiness_check(
        self,
        db: AsyncSession,
        model_service
    ) -> Dict[str, Any]:
        """
        Readiness check to determine if service can accept traffic.
        
        Args:
            db: Database session
            model_service: Model service instance
            
        Returns:
            Readiness status
        """
        # Check critical components
        db_check = await self.check_database(db)
        models_check = await self.check_ai_models(model_service)
        
        # Service is ready if database is healthy and at least one model is loaded
        is_ready = (
            db_check.get("status") == "healthy" and
            (models_check.get("text_model", {}).get("loaded") or 
             models_check.get("voice_model", {}).get("loaded"))
        )
        
        return {
            "status": "ready" if is_ready else "not_ready",
            "timestamp": datetime.utcnow().isoformat(),
            "database": db_check.get("status"),
            "models_loaded": is_ready
        }


# Global health check service instance
health_service = HealthCheckService()
