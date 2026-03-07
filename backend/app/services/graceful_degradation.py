"""
Graceful Degradation Service

Implements graceful degradation patterns to maintain system functionality
when individual services are unavailable. Provides fallback mechanisms
and degraded service modes.

Requirements: 8.9
"""

import structlog
from typing import Any, Optional, Dict, Callable
from datetime import datetime
from enum import Enum

logger = structlog.get_logger()


class ServiceMode(Enum):
    """Service operation modes."""
    FULL = "full"  # All features available
    DEGRADED = "degraded"  # Limited features available
    MINIMAL = "minimal"  # Only critical features available
    UNAVAILABLE = "unavailable"  # Service unavailable


class GracefulDegradationService:
    """
    Manages graceful degradation across system services.
    
    When services fail, this provides fallback mechanisms and
    degraded operation modes to maintain critical functionality.
    """
    
    def __init__(self):
        """Initialize graceful degradation service."""
        self.service_modes: Dict[str, ServiceMode] = {}
        self.fallback_handlers: Dict[str, Callable] = {}
        
        logger.info("Graceful degradation service initialized")
    
    def register_service(
        self,
        service_name: str,
        fallback_handler: Optional[Callable] = None
    ) -> None:
        """
        Register a service for degradation management.
        
        Args:
            service_name: Name of the service
            fallback_handler: Optional fallback function
        """
        self.service_modes[service_name] = ServiceMode.FULL
        
        if fallback_handler:
            self.fallback_handlers[service_name] = fallback_handler
        
        logger.info(
            "Service registered for degradation management",
            service=service_name,
            has_fallback=fallback_handler is not None
        )
    
    def set_service_mode(
        self,
        service_name: str,
        mode: ServiceMode
    ) -> None:
        """
        Set service operation mode.
        
        Args:
            service_name: Name of the service
            mode: New operation mode
        """
        old_mode = self.service_modes.get(service_name, ServiceMode.FULL)
        self.service_modes[service_name] = mode
        
        logger.warning(
            "Service mode changed",
            service=service_name,
            old_mode=old_mode.value,
            new_mode=mode.value,
            timestamp=datetime.utcnow().isoformat()
        )
    
    def get_service_mode(self, service_name: str) -> ServiceMode:
        """
        Get current service operation mode.
        
        Args:
            service_name: Name of the service
            
        Returns:
            Current service mode
        """
        return self.service_modes.get(service_name, ServiceMode.FULL)
    
    def is_service_available(self, service_name: str) -> bool:
        """
        Check if service is available (not unavailable).
        
        Args:
            service_name: Name of the service
            
        Returns:
            True if service is available
        """
        mode = self.get_service_mode(service_name)
        return mode != ServiceMode.UNAVAILABLE
    
    def get_fallback_handler(
        self,
        service_name: str
    ) -> Optional[Callable]:
        """
        Get fallback handler for a service.
        
        Args:
            service_name: Name of the service
            
        Returns:
            Fallback handler or None
        """
        return self.fallback_handlers.get(service_name)
    
    async def execute_with_fallback(
        self,
        service_name: str,
        primary_func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute function with automatic fallback on failure.
        
        Args:
            service_name: Name of the service
            primary_func: Primary function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
            
        Returns:
            Function result or fallback result
        """
        mode = self.get_service_mode(service_name)
        
        # If service is unavailable, use fallback immediately
        if mode == ServiceMode.UNAVAILABLE:
            logger.warning(
                "Service unavailable, using fallback",
                service=service_name
            )
            
            fallback = self.get_fallback_handler(service_name)
            if fallback:
                return await fallback(*args, **kwargs)
            
            raise Exception(f"Service {service_name} is unavailable and no fallback configured")
        
        # Try primary function
        try:
            result = await primary_func(*args, **kwargs)
            
            # If we were degraded and succeeded, consider upgrading
            if mode != ServiceMode.FULL:
                logger.info(
                    "Service operation successful in degraded mode",
                    service=service_name,
                    current_mode=mode.value
                )
            
            return result
            
        except Exception as e:
            logger.error(
                "Service operation failed",
                service=service_name,
                error=str(e)
            )
            
            # Degrade service mode
            if mode == ServiceMode.FULL:
                self.set_service_mode(service_name, ServiceMode.DEGRADED)
            elif mode == ServiceMode.DEGRADED:
                self.set_service_mode(service_name, ServiceMode.MINIMAL)
            elif mode == ServiceMode.MINIMAL:
                self.set_service_mode(service_name, ServiceMode.UNAVAILABLE)
            
            # Try fallback
            fallback = self.get_fallback_handler(service_name)
            if fallback:
                logger.info(
                    "Using fallback handler",
                    service=service_name
                )
                return await fallback(*args, **kwargs)
            
            raise
    
    def get_system_status(self) -> Dict[str, Any]:
        """
        Get overall system degradation status.
        
        Returns:
            System status information
        """
        service_statuses = {
            name: mode.value
            for name, mode in self.service_modes.items()
        }
        
        # Calculate overall system health
        total_services = len(self.service_modes)
        full_services = sum(
            1 for mode in self.service_modes.values()
            if mode == ServiceMode.FULL
        )
        unavailable_services = sum(
            1 for mode in self.service_modes.values()
            if mode == ServiceMode.UNAVAILABLE
        )
        
        # Determine overall system mode
        if unavailable_services == total_services:
            overall_mode = ServiceMode.UNAVAILABLE
        elif unavailable_services > 0 or full_services < total_services:
            overall_mode = ServiceMode.DEGRADED
        else:
            overall_mode = ServiceMode.FULL
        
        return {
            "overall_mode": overall_mode.value,
            "services": service_statuses,
            "total_services": total_services,
            "full_services": full_services,
            "degraded_services": total_services - full_services - unavailable_services,
            "unavailable_services": unavailable_services,
            "timestamp": datetime.utcnow().isoformat()
        }


# Global graceful degradation service
graceful_degradation_service = GracefulDegradationService()


# Fallback functions for critical services

async def text_analysis_fallback(*args, **kwargs) -> Dict[str, Any]:
    """
    Fallback for text analysis when AI service is unavailable.
    
    Returns basic analysis based on simple heuristics.
    """
    logger.warning("Using text analysis fallback - AI service unavailable")
    
    return {
        "depression_score": 50.0,  # Neutral score
        "severity_level": "unknown",
        "confidence_score": 0.0,
        "message": "AI service temporarily unavailable. Please try again later.",
        "fallback_mode": True
    }


async def voice_analysis_fallback(*args, **kwargs) -> Dict[str, Any]:
    """
    Fallback for voice analysis when AI service is unavailable.
    
    Returns basic analysis indicating service unavailability.
    """
    logger.warning("Using voice analysis fallback - AI service unavailable")
    
    return {
        "depression_score": 50.0,  # Neutral score
        "severity_level": "unknown",
        "confidence_score": 0.0,
        "message": "AI service temporarily unavailable. Please try again later.",
        "fallback_mode": True
    }


async def database_fallback(*args, **kwargs) -> Dict[str, Any]:
    """
    Fallback for database operations when database is unavailable.
    
    Returns cached data or error message.
    """
    logger.warning("Using database fallback - database unavailable")
    
    return {
        "success": False,
        "message": "Database temporarily unavailable. Please try again later.",
        "fallback_mode": True
    }


# Register services with fallbacks
graceful_degradation_service.register_service(
    "text_analysis",
    fallback_handler=text_analysis_fallback
)

graceful_degradation_service.register_service(
    "voice_analysis",
    fallback_handler=voice_analysis_fallback
)

graceful_degradation_service.register_service(
    "database",
    fallback_handler=database_fallback
)
