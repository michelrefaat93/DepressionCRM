"""
Performance monitoring API endpoints.

Provides endpoints for monitoring model performance, GPU utilization,
cache statistics, and system optimization.
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer
import structlog

from app.services.model_performance_service import get_performance_service
from app.services.performance_optimization import get_performance_optimizer
from app.services.auth_service import get_current_user
from app.models.database import User

router = APIRouter(prefix="/performance", tags=["performance"])
security = HTTPBearer()
logger = structlog.get_logger()


@router.get("/stats")
async def get_performance_stats(
    model_type: Optional[str] = None,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get model performance statistics.
    
    Args:
        model_type: Optional model type filter ('text' or 'voice')
        current_user: Current authenticated user
        
    Returns:
        Performance statistics
    """
    try:
        service = get_performance_service()
        stats = service.get_performance_stats(model_type)
        
        logger.info(
            "Performance stats requested",
            user_id=current_user.id,
            model_type=model_type
        )
        
        return {
            "status": "success",
            "data": stats,
            "timestamp": service.performance_stats.get(model_type or 'text', {}).get('last_updated') if model_type else None
        }
        
    except Exception as e:
        logger.error("Failed to get performance stats", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve performance statistics"
        )


@router.get("/gpu")
async def get_gpu_stats(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get GPU utilization statistics.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        GPU statistics
    """
    try:
        service = get_performance_service()
        gpu_stats = service.get_gpu_stats()
        
        logger.info(
            "GPU stats requested",
            user_id=current_user.id,
            gpu_available=gpu_stats.get('available', False)
        )
        
        return {
            "status": "success",
            "data": gpu_stats
        }
        
    except Exception as e:
        logger.error("Failed to get GPU stats", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve GPU statistics"
        )


@router.get("/cache")
async def get_cache_stats(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get model cache statistics.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Cache statistics
    """
    try:
        service = get_performance_service()
        cache_stats = service.get_cache_stats()
        
        logger.info(
            "Cache stats requested",
            user_id=current_user.id,
            cache_size=cache_stats.get('size', 0)
        )
        
        return {
            "status": "success",
            "data": cache_stats
        }
        
    except Exception as e:
        logger.error("Failed to get cache stats", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve cache statistics"
        )


@router.post("/optimize")
async def optimize_performance(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Perform comprehensive performance optimization.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Optimization results
    """
    try:
        # Check if user has admin role
        if current_user.role != "Admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can perform system optimization"
            )
        
        service = get_performance_service()
        optimizer = get_performance_optimizer()
        
        # Perform comprehensive optimization
        optimization_results = optimizer.force_comprehensive_optimization()
        
        logger.info(
            "Performance optimization performed",
            user_id=current_user.id,
            optimizations=optimization_results.get('optimizations_performed', [])
        )
        
        return {
            "status": "success",
            "data": optimization_results
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to optimize performance", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to perform performance optimization"
        )


@router.post("/optimize/workload")
async def optimize_for_workload(
    workload_type: str,
    expected_text_load: int = 0,
    expected_voice_load: int = 0,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Optimize system for a specific workload pattern.
    
    Args:
        workload_type: Type of workload ('batch', 'realtime', 'mixed')
        expected_text_load: Expected text analysis requests
        expected_voice_load: Expected voice analysis requests
        current_user: Current authenticated user
        
    Returns:
        Optimization results
    """
    try:
        # Check if user has admin role
        if current_user.role != "Admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can perform system optimization"
            )
        
        if workload_type not in ['batch', 'realtime', 'mixed']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid workload type. Must be 'batch', 'realtime', or 'mixed'"
            )
        
        optimizer = get_performance_optimizer()
        
        expected_load = {}
        if expected_text_load > 0:
            expected_load['text'] = expected_text_load
        if expected_voice_load > 0:
            expected_load['voice'] = expected_voice_load
        
        # Perform workload-specific optimization
        optimization_results = await optimizer.optimize_for_workload(workload_type, expected_load)
        
        logger.info(
            "Workload optimization performed",
            user_id=current_user.id,
            workload_type=workload_type,
            expected_load=expected_load
        )
        
        return {
            "status": "success",
            "data": optimization_results
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to optimize for workload", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to perform workload optimization"
        )


@router.get("/recommendations")
async def get_optimization_recommendations(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get intelligent optimization recommendations.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Optimization recommendations
    """
    try:
        optimizer = get_performance_optimizer()
        recommendations = optimizer.get_optimization_recommendations()
        
        logger.info(
            "Optimization recommendations requested",
            user_id=current_user.id,
            recommendation_count=len(recommendations.get('recommendations', []))
        )
        
        return {
            "status": "success",
            "data": recommendations
        }
        
    except Exception as e:
        logger.error("Failed to get optimization recommendations", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve optimization recommendations"
        )


@router.get("/report")
async def get_performance_report(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get comprehensive performance report.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Comprehensive performance report
    """
    try:
        optimizer = get_performance_optimizer()
        report = optimizer.get_performance_report()
        
        logger.info(
            "Performance report requested",
            user_id=current_user.id
        )
        
        return {
            "status": "success",
            "data": report
        }
        
    except Exception as e:
        logger.error("Failed to get performance report", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve performance report"
        )


@router.delete("/cache")
async def clear_cache(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Clear model cache.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Success message
    """
    try:
        # Check if user has admin role
        if current_user.role != "Admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can clear the cache"
            )
        
        service = get_performance_service()
        service.clear_cache()
        
        logger.info(
            "Cache cleared",
            user_id=current_user.id
        )
        
        return {
            "status": "success",
            "message": "Model cache cleared successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to clear cache", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clear cache"
        )


@router.get("/health")
async def get_performance_health(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get overall performance health status.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Performance health status
    """
    try:
        service = get_performance_service()
        
        # Get all stats
        performance_stats = service.get_performance_stats()
        gpu_stats = service.get_gpu_stats()
        cache_stats = service.get_cache_stats()
        
        # Calculate health score
        health_score = 100.0
        issues = []
        
        # Check SLA compliance
        if not performance_stats.get('no_data'):
            text_perf = performance_stats.get('text_performance', {})
            voice_perf = performance_stats.get('voice_performance', {})
            
            # Text SLA check
            text_sla = text_perf.get('sla_compliance_rate', 1.0)
            if text_sla < 0.9:
                health_score -= 20
                issues.append(f"Low text SLA compliance: {text_sla:.1%}")
            
            # Voice SLA check
            voice_sla = voice_perf.get('sla_compliance_rate', 1.0)
            if voice_sla < 0.9:
                health_score -= 20
                issues.append(f"Low voice SLA compliance: {voice_sla:.1%}")
        
        # Check cache hit rate
        if cache_stats.get('hit_rate', 0) < 0.3:
            health_score -= 10
            issues.append(f"Low cache hit rate: {cache_stats.get('hit_rate', 0):.1%}")
        
        # Check GPU availability and utilization
        if gpu_stats.get('available') and gpu_stats.get('devices'):
            for device in gpu_stats['devices']:
                memory_util = device.get('memory_utilization', 0)
                if memory_util > 0.9:
                    health_score -= 15
                    issues.append(f"High GPU memory usage on device {device['device_id']}: {memory_util:.1%}")
        
        # Determine health status
        if health_score >= 90:
            status_level = "excellent"
        elif health_score >= 70:
            status_level = "good"
        elif health_score >= 50:
            status_level = "fair"
        else:
            status_level = "poor"
        
        logger.info(
            "Performance health checked",
            user_id=current_user.id,
            health_score=health_score,
            status=status_level
        )
        
        return {
            "status": "success",
            "data": {
                "health_score": health_score,
                "status": status_level,
                "issues": issues,
                "performance_stats": performance_stats,
                "gpu_stats": gpu_stats,
                "cache_stats": cache_stats,
                "sla_thresholds": {
                    "text_max_time": 5.0,
                    "voice_max_time": 10.0,
                    "target_compliance": 0.9
                }
            }
        }
        
    except Exception as e:
        logger.error("Failed to get performance health", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve performance health status"
        )


@router.post("/initialize")
async def initialize_performance_optimization(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Initialize comprehensive performance optimization.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Initialization results
    """
    try:
        # Check if user has admin role
        if current_user.role != "Admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can initialize performance optimization"
            )
        
        from app.services.performance_integration import initialize_performance_integration
        
        # Initialize all performance services
        results = initialize_performance_integration()
        
        logger.info(
            "Performance optimization initialized",
            user_id=current_user.id,
            success=results.get('success', False),
            services_count=len(results.get('services_initialized', []))
        )
        
        return {
            "status": "success",
            "data": results
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to initialize performance optimization", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize performance optimization"
        )


@router.get("/integration/status")
async def get_integration_status(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get performance integration status.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Integration status
    """
    try:
        from app.services.performance_integration import get_performance_integration_status
        
        status_info = get_performance_integration_status()
        
        logger.info(
            "Performance integration status requested",
            user_id=current_user.id,
            initialized=status_info.get('initialized', False)
        )
        
        return {
            "status": "success",
            "data": status_info
        }
        
    except Exception as e:
        logger.error("Failed to get integration status", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve integration status"
        )