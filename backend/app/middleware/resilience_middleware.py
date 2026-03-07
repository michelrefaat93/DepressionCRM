"""
Resilience Middleware

Integrates circuit breakers and graceful degradation into request handling.
Automatically tracks request metrics for auto-scaling decisions.
"""

import time
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from app.services.auto_scaler import auto_scaler
from app.services.graceful_degradation import graceful_degradation_service, ServiceMode

logger = structlog.get_logger()


class ResilienceMiddleware(BaseHTTPMiddleware):
    """
    Middleware for resilience features.
    
    - Tracks active requests for auto-scaling
    - Monitors service health for graceful degradation
    - Adds resilience headers to responses
    """
    
    async def dispatch(self, request: Request, call_next):
        """
        Process request with resilience features.
        
        Args:
            request: Incoming request
            call_next: Next middleware/handler
            
        Returns:
            Response with resilience headers
        """
        # Increment active request counter for auto-scaling
        auto_scaler.increment_active_requests()
        
        start_time = time.time()
        
        try:
            # Check if system is in degraded mode
            system_status = graceful_degradation_service.get_system_status()
            
            # Add degradation warning header if system is degraded
            response = await call_next(request)
            
            if system_status["overall_mode"] != ServiceMode.FULL.value:
                response.headers["X-System-Mode"] = system_status["overall_mode"]
                response.headers["X-System-Status"] = "degraded"
            
            # Add performance metrics headers
            process_time = time.time() - start_time
            response.headers["X-Process-Time"] = str(round(process_time, 4))
            response.headers["X-Active-Instances"] = str(auto_scaler.current_instances)
            
            return response
            
        except Exception as e:
            logger.error(
                "Request processing failed",
                path=request.url.path,
                error=str(e)
            )
            raise
            
        finally:
            # Decrement active request counter
            auto_scaler.decrement_active_requests()


class RequestTrackingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for tracking request patterns and load.
    
    Helps auto-scaler make better scaling decisions by tracking
    request patterns and queue lengths.
    """
    
    def __init__(self, app):
        """Initialize request tracking middleware."""
        super().__init__(app)
        self.request_queue = []
    
    async def dispatch(self, request: Request, call_next):
        """
        Track request and update auto-scaler metrics.
        
        Args:
            request: Incoming request
            call_next: Next middleware/handler
            
        Returns:
            Response
        """
        # Add request to queue
        request_id = id(request)
        self.request_queue.append(request_id)
        
        # Update auto-scaler queue length
        auto_scaler.set_queue_length(len(self.request_queue))
        
        try:
            response = await call_next(request)
            return response
            
        finally:
            # Remove request from queue
            if request_id in self.request_queue:
                self.request_queue.remove(request_id)
            
            # Update auto-scaler queue length
            auto_scaler.set_queue_length(len(self.request_queue))
