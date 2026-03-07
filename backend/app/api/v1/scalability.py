"""
Scalability and Resilience API Endpoints

Provides endpoints for monitoring and controlling auto-scaling,
circuit breakers, graceful degradation, and deployment management.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Dict, Any
import structlog

from app.services.auto_scaler import auto_scaler, ScalingAction
from app.services.circuit_breaker import circuit_breaker_registry
from app.services.graceful_degradation import graceful_degradation_service, ServiceMode
from app.services.deployment_manager import deployment_manager
from app.api.dependencies import get_current_user
from app.models.user import User

logger = structlog.get_logger()

router = APIRouter()


# Auto-Scaling Endpoints

@router.get("/auto-scaler/status")
async def get_auto_scaler_status(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get current auto-scaler status.
    
    Returns:
        Auto-scaler status information
    """
    return auto_scaler.get_status()


@router.post("/auto-scaler/evaluate")
async def evaluate_scaling(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Manually trigger scaling evaluation.
    
    Returns:
        Scaling evaluation result
    """
    action = auto_scaler.evaluate_scaling()
    
    return {
        "recommended_action": action.value,
        "current_instances": auto_scaler.current_instances,
        "status": auto_scaler.get_status()
    }


@router.post("/auto-scaler/scale-up")
async def manual_scale_up(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Manually trigger scale up.
    
    Returns:
        Scale up result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can manually scale services"
        )
    
    success = await auto_scaler.scale_up()
    
    return {
        "success": success,
        "current_instances": auto_scaler.current_instances,
        "status": auto_scaler.get_status()
    }


@router.post("/auto-scaler/scale-down")
async def manual_scale_down(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Manually trigger scale down.
    
    Returns:
        Scale down result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can manually scale services"
        )
    
    success = await auto_scaler.scale_down()
    
    return {
        "success": success,
        "current_instances": auto_scaler.current_instances,
        "status": auto_scaler.get_status()
    }


# Circuit Breaker Endpoints

@router.get("/circuit-breakers/status")
async def get_circuit_breakers_status(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get status of all circuit breakers.
    
    Returns:
        Circuit breaker statuses
    """
    return circuit_breaker_registry.get_all_status()


@router.get("/circuit-breakers/{breaker_name}/status")
async def get_circuit_breaker_status(
    breaker_name: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get status of specific circuit breaker.
    
    Args:
        breaker_name: Name of circuit breaker
        
    Returns:
        Circuit breaker status
    """
    breaker = circuit_breaker_registry.get(breaker_name)
    
    if not breaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Circuit breaker '{breaker_name}' not found"
        )
    
    return breaker.get_status()


# Graceful Degradation Endpoints

@router.get("/degradation/status")
async def get_degradation_status(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get system degradation status.
    
    Returns:
        System degradation status
    """
    return graceful_degradation_service.get_system_status()


@router.post("/degradation/service/{service_name}/mode")
async def set_service_mode(
    service_name: str,
    mode: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Set service operation mode.
    
    Args:
        service_name: Name of service
        mode: New operation mode (full, degraded, minimal, unavailable)
        
    Returns:
        Updated service status
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can change service modes"
        )
    
    try:
        service_mode = ServiceMode(mode.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid mode: {mode}. Must be one of: full, degraded, minimal, unavailable"
        )
    
    graceful_degradation_service.set_service_mode(service_name, service_mode)
    
    return {
        "service": service_name,
        "mode": service_mode.value,
        "system_status": graceful_degradation_service.get_system_status()
    }


# Deployment Management Endpoints

@router.get("/deployment/status")
async def get_deployment_status(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get current deployment status.
    
    Returns:
        Deployment status information
    """
    return deployment_manager.get_deployment_status()


@router.post("/deployment/blue-green")
async def trigger_blue_green_deployment(
    version: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Trigger blue-green deployment.
    
    Args:
        version: Version to deploy
        
    Returns:
        Deployment result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can trigger deployments"
        )
    
    logger.info(
        "Blue-green deployment triggered",
        version=version,
        user=current_user.email
    )
    
    success = await deployment_manager.blue_green_deploy(version)
    
    return {
        "success": success,
        "version": version,
        "deployment_status": deployment_manager.get_deployment_status()
    }


@router.post("/deployment/canary")
async def trigger_canary_deployment(
    version: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Trigger canary deployment with gradual traffic shift.
    
    Args:
        version: Version to deploy
        
    Returns:
        Deployment result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can trigger deployments"
        )
    
    logger.info(
        "Canary deployment triggered",
        version=version,
        user=current_user.email
    )
    
    success = await deployment_manager.canary_deploy(version)
    
    return {
        "success": success,
        "version": version,
        "deployment_status": deployment_manager.get_deployment_status()
    }


@router.post("/deployment/rollback")
async def trigger_rollback(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Rollback to previous deployment.
    
    Returns:
        Rollback result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can trigger rollbacks"
        )
    
    logger.warning(
        "Deployment rollback triggered",
        user=current_user.email
    )
    
    success = await deployment_manager.rollback()
    
    return {
        "success": success,
        "deployment_status": deployment_manager.get_deployment_status()
    }


@router.post("/deployment/traffic-switch")
async def switch_traffic(
    percentage: int,
    gradual: bool = False,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Switch traffic between environments.
    
    Args:
        percentage: Percentage of traffic to switch (0-100)
        gradual: If True, switch gradually
        
    Returns:
        Traffic switch result
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can switch traffic"
        )
    
    if not 0 <= percentage <= 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Percentage must be between 0 and 100"
        )
    
    logger.info(
        "Traffic switch triggered",
        percentage=percentage,
        gradual=gradual,
        user=current_user.email
    )
    
    success = await deployment_manager.switch_traffic(percentage, gradual)
    
    return {
        "success": success,
        "percentage": percentage,
        "gradual": gradual,
        "deployment_status": deployment_manager.get_deployment_status()
    }


# System Overview Endpoint

@router.get("/system/overview")
async def get_system_overview(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get comprehensive system overview including all scalability and resilience metrics.
    
    Returns:
        Complete system overview
    """
    return {
        "auto_scaler": auto_scaler.get_status(),
        "circuit_breakers": circuit_breaker_registry.get_all_status(),
        "degradation": graceful_degradation_service.get_system_status(),
        "deployment": deployment_manager.get_deployment_status()
    }
