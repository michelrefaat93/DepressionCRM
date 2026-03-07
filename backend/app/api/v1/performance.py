"""
Performance Monitoring API endpoints for Depression Analysis CRM.

This module provides REST API endpoints for monitoring and optimizing
model performance, including inference time monitoring, GPU utilization,
cache statistics, and performance recommendations.

Validates Requirements 5.6, 5.10, 8.5
"""

from typing import Dict, Any, Optional, List
from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from datetime import datetime, timedelta
import structlog

from app.services.model_performance_service import (
    get_performance_service,
    PerformanceConfig,
    ModelPerformanceService
)
from app.api.dependencies import get_current_user, require_admin_or_doctor
from app.models.user import User

logger = structlog.get_logger()

router = APIRouter(prefix="/performance", tags=["performance"])


class PerformanceStatsResponse(BaseModel):
    """Response model for performance statistics."""
    total_inferences: int
    text_inferences: int
    voice_inferences: int
    cache_stats: Optional[Dict[str, Any]]
    gpu_stats: Dict[str, Any]
    alerts_count: int
    recent_alerts: List[Dict[str, Any]]
    adaptive_batch_sizes: Dict[str, int]
    model_warmup_status: Dict[str, bool]
    optimization_recommendations: Dict[str, Any]
    text_performance: Optional[Dict[str, float]] = None
    voice_performance: Optional[Dict[str, float]] = None


class OptimizationRequest(BaseModel):
    """Request model for forced optimization."""
    model_type: Optional[str] = Field(None, description="Specific model type to optimize ('text' or 'voice'), or None for all")
    clear_cache: bool = Field(False, description="Whether to clear the model cache")
    clear_gpu_cache: bool = Field(False, description="Whether to clear GPU memory cache")


class OptimizationResponse(BaseModel):
    """Response model for optimization operations."""
    timestamp: str
    optimizations_performed: List[str]
    gpu_cache_cleared: Optional[bool] = None
    cache_optimized: Optional[bool] = None
    error: Optional[str] = None


class CacheStatsResponse(BaseModel):
    """Response model for cache statistics."""
    size: Optional[int] = None
    max_size: Optional[int] = None
    hit_count: Optional[int] = None
    miss_count: Optional[int] = None
    hit_rate: Optional[float] = None
    total_requests: Optional[int] = None
    caching_disabled: Optional[bool] = None


class GPUStatsResponse(BaseModel):
    """Response model for GPU statistics."""
    gpu_available: bool
    device_count: Optional[int] = None
    current_device: Optional[int] = None
    device_name: Optional[str] = None
    memory_allocated_mb: Optional[float] = None
    memory_reserved_mb: Optional[float] = None
    max_memory_allocated_mb: Optional[float] = None
    memory_utilization: Optional[float] = None
    error: Optional[str] = None


class PerformanceConfigResponse(BaseModel):
    """Response model for performance configuration."""
    max_inference_time_text: float
    max_inference_time_voice: float
    enable_gpu: bool
    enable_caching: bool
    cache_size: int
    batch_size: int
    max_batch_wait_time: float
    enable_batch_processing: bool
    gpu_memory_fraction: float
    performance_monitoring: bool
    alert_threshold_multiplier: float


@router.get("/stats", response_model=PerformanceStatsResponse)
async def get_performance_stats(
    current_user: User = Depends(require_admin_or_doctor)
) -> PerformanceStatsResponse:
    """
    Get comprehensive performance statistics.
    
    Returns detailed performance metrics including inference times,
    cache statistics, GPU utilization, and optimization recommendations.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        stats = performance_service.get_performance_stats()
        
        if stats.get('no_data'):
            return PerformanceStatsResponse(
                total_inferences=0,
                text_inferences=0,
                voice_inferences=0,
                cache_stats=None,
                gpu_stats={'gpu_available': False},
                alerts_count=0,
                recent_alerts=[],
                adaptive_batch_sizes={},
                model_warmup_status={},
                optimization_recommendations={'recommendations': []}
            )
        
        return PerformanceStatsResponse(**stats)
        
    except Exception as e:
        logger.error("Failed to get performance stats", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve performance statistics: {str(e)}"
        )


@router.get("/cache", response_model=CacheStatsResponse)
async def get_cache_stats(
    current_user: User = Depends(require_admin_or_doctor)
) -> CacheStatsResponse:
    """
    Get model cache statistics.
    
    Returns cache hit rates, size information, and performance metrics.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        cache_stats = performance_service.get_cache_stats()
        
        return CacheStatsResponse(**cache_stats)
        
    except Exception as e:
        logger.error("Failed to get cache stats", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve cache statistics: {str(e)}"
        )


@router.get("/gpu", response_model=GPUStatsResponse)
async def get_gpu_stats(
    current_user: User = Depends(require_admin_or_doctor)
) -> GPUStatsResponse:
    """
    Get GPU utilization statistics.
    
    Returns GPU memory usage, device information, and utilization metrics.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        gpu_stats = performance_service.get_gpu_stats()
        
        return GPUStatsResponse(**gpu_stats)
        
    except Exception as e:
        logger.error("Failed to get GPU stats", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve GPU statistics: {str(e)}"
        )


@router.get("/recommendations")
async def get_optimization_recommendations(
    current_user: User = Depends(require_admin_or_doctor)
) -> Dict[str, Any]:
    """
    Get performance optimization recommendations.
    
    Returns actionable recommendations based on current performance metrics
    and system utilization patterns.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        recommendations = performance_service.get_optimization_recommendations()
        
        return recommendations
        
    except Exception as e:
        logger.error("Failed to get optimization recommendations", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve optimization recommendations: {str(e)}"
        )


@router.post("/optimize", response_model=OptimizationResponse)
async def force_optimization(
    request: OptimizationRequest,
    current_user: User = Depends(require_admin_or_doctor)
) -> OptimizationResponse:
    """
    Force performance optimization.
    
    Triggers immediate performance optimization for specified model types,
    including cache clearing and GPU memory optimization.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        
        # Perform forced optimization
        result = performance_service.force_optimization(request.model_type)
        
        # Clear cache if requested
        if request.clear_cache:
            performance_service.clear_cache()
            result['cache_cleared'] = True
        
        # Clear GPU cache if requested
        if request.clear_gpu_cache:
            performance_service.clear_gpu_cache()
            result['gpu_cache_cleared'] = True
        
        logger.info(
            "Performance optimization triggered",
            user_id=current_user.id,
            model_type=request.model_type,
            clear_cache=request.clear_cache,
            clear_gpu_cache=request.clear_gpu_cache
        )
        
        return OptimizationResponse(**result)
        
    except Exception as e:
        logger.error("Failed to perform optimization", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to perform optimization: {str(e)}"
        )


@router.delete("/cache")
async def clear_cache(
    current_user: User = Depends(require_admin_or_doctor)
) -> Dict[str, str]:
    """
    Clear model cache.
    
    Clears all cached inference results to free memory and reset cache statistics.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        performance_service.clear_cache()
        
        logger.info("Model cache cleared", user_id=current_user.id)
        
        return {
            "message": "Model cache cleared successfully",
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error("Failed to clear cache", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear cache: {str(e)}"
        )


@router.delete("/gpu-cache")
async def clear_gpu_cache(
    current_user: User = Depends(require_admin_or_doctor)
) -> Dict[str, str]:
    """
    Clear GPU memory cache.
    
    Clears GPU memory cache to free VRAM and optimize GPU utilization.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        performance_service.clear_gpu_cache()
        
        logger.info("GPU cache cleared", user_id=current_user.id)
        
        return {
            "message": "GPU cache cleared successfully",
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error("Failed to clear GPU cache", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear GPU cache: {str(e)}"
        )


@router.get("/config", response_model=PerformanceConfigResponse)
async def get_performance_config(
    current_user: User = Depends(require_admin_or_doctor)
) -> PerformanceConfigResponse:
    """
    Get current performance configuration.
    
    Returns the current performance optimization settings and thresholds.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        config = performance_service.config
        
        return PerformanceConfigResponse(
            max_inference_time_text=config.max_inference_time_text,
            max_inference_time_voice=config.max_inference_time_voice,
            enable_gpu=config.enable_gpu,
            enable_caching=config.enable_caching,
            cache_size=config.cache_size,
            batch_size=config.batch_size,
            max_batch_wait_time=config.max_batch_wait_time,
            enable_batch_processing=config.enable_batch_processing,
            gpu_memory_fraction=config.gpu_memory_fraction,
            performance_monitoring=config.performance_monitoring,
            alert_threshold_multiplier=config.alert_threshold_multiplier
        )
        
    except Exception as e:
        logger.error("Failed to get performance config", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve performance configuration: {str(e)}"
        )


@router.get("/batch-sizes")
async def get_adaptive_batch_sizes(
    current_user: User = Depends(require_admin_or_doctor)
) -> Dict[str, int]:
    """
    Get current adaptive batch sizes.
    
    Returns the current optimal batch sizes for text and voice models
    as determined by the adaptive optimization system.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        
        return {
            "text": performance_service.get_adaptive_batch_size("text"),
            "voice": performance_service.get_adaptive_batch_size("voice"),
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error("Failed to get adaptive batch sizes", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve adaptive batch sizes: {str(e)}"
        )


@router.get("/alerts")
async def get_performance_alerts(
    limit: int = Query(50, ge=1, le=1000, description="Maximum number of alerts to return"),
    hours: int = Query(24, ge=1, le=168, description="Number of hours to look back for alerts"),
    current_user: User = Depends(require_admin_or_doctor)
) -> Dict[str, Any]:
    """
    Get recent performance alerts.
    
    Returns performance alerts from the specified time period,
    including threshold violations and optimization recommendations.
    
    Requires: Admin or Doctor role
    """
    try:
        performance_service = get_performance_service()
        
        # Filter alerts by time period
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        recent_alerts = [
            alert for alert in performance_service.performance_alerts
            if alert.get('timestamp', datetime.min) >= cutoff_time
        ]
        
        # Limit results
        recent_alerts = recent_alerts[-limit:] if len(recent_alerts) > limit else recent_alerts
        
        # Sort by timestamp (newest first)
        recent_alerts.sort(key=lambda x: x.get('timestamp', datetime.min), reverse=True)
        
        return {
            "alerts": recent_alerts,
            "total_count": len(recent_alerts),
            "time_period_hours": hours,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error("Failed to get performance alerts", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve performance alerts: {str(e)}"
        )


@router.get("/health")
async def performance_health_check() -> Dict[str, Any]:
    """
    Performance service health check.
    
    Returns the health status of the performance monitoring service
    and its components.
    
    Public endpoint - no authentication required.
    """
    try:
        performance_service = get_performance_service()
        
        health_info = {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "components": {
                "performance_service": "healthy",
                "caching": "enabled" if performance_service.cache else "disabled",
                "batch_processing": "enabled" if performance_service.batch_processor else "disabled",
                "gpu_optimization": "enabled" if performance_service.gpu_optimizer.gpu_available else "disabled",
                "monitoring": "enabled" if performance_service.config.performance_monitoring else "disabled"
            }
        }
        
        # Check for recent critical alerts
        recent_critical_alerts = [
            alert for alert in performance_service.performance_alerts[-10:]
            if alert.get('priority') == 'high' and 
            (datetime.utcnow() - alert.get('timestamp', datetime.min)).total_seconds() < 3600
        ]
        
        if recent_critical_alerts:
            health_info["status"] = "degraded"
            health_info["critical_alerts_count"] = len(recent_critical_alerts)
        
        return health_info
        
    except Exception as e:
        logger.error("Performance health check failed", error=str(e))
        return {
            "status": "unhealthy",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }