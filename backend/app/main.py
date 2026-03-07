"""
Depression Analysis CRM - Main FastAPI Application

This is the main entry point for the Depression Analysis CRM backend API.
It sets up the FastAPI application with all necessary middleware, routers,
and configurations for a production-ready clinical research system.
"""

import asyncio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
import structlog
import time
from datetime import datetime
from contextlib import asynccontextmanager

from app.core.config import settings
from app.core.security import SecurityManager
from app.core.database import init_db
from app.api.v1.api import api_router
from app.middleware.rbac_middleware import RBACMiddleware
from app.middleware.resilience_middleware import ResilienceMiddleware, RequestTrackingMiddleware

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown events."""
    # Startup
    logger.info("Starting Depression Analysis CRM API")
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Initialize security manager
    security_manager = SecurityManager()
    app.state.security_manager = security_manager
    logger.info("Security manager initialized")
    
    # Initialize model service
    from app.services.model_service import initialize_model_service
    model_service = initialize_model_service()
    app.state.model_service = model_service
    logger.info("Model service initialized", device=str(model_service.device))
    
    # Initialize service discovery
    from app.services.service_discovery import service_registry
    app.state.service_registry = service_registry
    
    # Register internal services
    service_registry.register_service(
        name="backend",
        url="http://localhost:8000",
        health_endpoint="/health/live",
        metadata={"type": "api", "version": "1.0.0"}
    )
    
    # Start service monitoring
    service_registry.start_monitoring()
    logger.info("Service discovery initialized")
    
    # Initialize circuit breakers for critical services
    from app.services.circuit_breaker import circuit_breaker_registry
    circuit_breaker_registry.register("database", failure_threshold=5, recovery_timeout=60)
    circuit_breaker_registry.register("text_analysis", failure_threshold=3, recovery_timeout=30)
    circuit_breaker_registry.register("voice_analysis", failure_threshold=3, recovery_timeout=30)
    logger.info("Circuit breakers initialized")
    
    # Start auto-scaling background task
    from app.services.auto_scaler import auto_scaling_loop
    auto_scaling_task = asyncio.create_task(auto_scaling_loop())
    app.state.auto_scaling_task = auto_scaling_task
    logger.info("Auto-scaling loop started")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Depression Analysis CRM API")
    
    # Stop auto-scaling task
    if hasattr(app.state, 'auto_scaling_task'):
        app.state.auto_scaling_task.cancel()
        try:
            await app.state.auto_scaling_task
        except asyncio.CancelledError:
            pass
        logger.info("Auto-scaling loop stopped")
    
    # Stop service monitoring
    service_registry.stop_monitoring()
    logger.info("Service monitoring stopped")


# Create FastAPI application
app = FastAPI(
    title="Depression Analysis CRM API",
    description="Production-ready Clinical Depression Analysis CRM system for doctoral research",
    version="1.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan
)

# Security middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=settings.ALLOWED_HOSTS
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# RBAC middleware for automatic permission checking
app.add_middleware(RBACMiddleware)

# Resilience middleware for auto-scaling and graceful degradation
app.add_middleware(ResilienceMiddleware)
app.add_middleware(RequestTrackingMiddleware)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    
    # Security headers for HIPAA compliance
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    
    return response


@app.middleware("http")
async def audit_logging_middleware(request: Request, call_next):
    """Log all API requests for audit compliance."""
    start_time = time.time()
    
    # Extract request information
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    method = request.method
    url = str(request.url)
    
    # Process request
    response = await call_next(request)
    
    # Calculate processing time
    process_time = time.time() - start_time
    
    # Log request for audit trail
    logger.info(
        "API request processed",
        method=method,
        url=url,
        status_code=response.status_code,
        client_ip=client_ip,
        user_agent=user_agent,
        process_time=round(process_time, 4)
    )
    
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler for security and logging."""
    logger.error(
        "Unhandled exception",
        exc_info=exc,
        method=request.method,
        url=str(request.url),
        client_ip=request.client.host if request.client else "unknown"
    )
    
    # Return generic error message for security
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error_id": "Please contact system administrator"
        }
    )


# Health check endpoints
@app.get("/health")
async def health_check():
    """Basic health check endpoint for monitoring and load balancers."""
    from app.services.health_service import health_service
    return await health_service.liveness_check()


@app.get("/health/live")
async def liveness_check():
    """Kubernetes liveness probe - checks if service is alive."""
    from app.services.health_service import health_service
    return await health_service.liveness_check()


@app.get("/health/ready")
async def readiness_check(request: Request):
    """Kubernetes readiness probe - checks if service can accept traffic."""
    from app.services.health_service import health_service
    from app.core.database import get_db
    
    # Get database session
    async for db in get_db():
        result = await health_service.readiness_check(
            db=db,
            model_service=request.app.state.model_service
        )
        return result


@app.get("/health/detailed")
async def detailed_health_check(request: Request):
    """Comprehensive health check with all component statuses."""
    from app.services.health_service import health_service
    from app.core.database import get_db
    
    # Get database session
    async for db in get_db():
        result = await health_service.comprehensive_health_check(
            db=db,
            model_service=request.app.state.model_service
        )
        return result


@app.get("/services")
async def list_services(request: Request):
    """List all registered services and their health status."""
    service_registry = request.app.state.service_registry
    services = service_registry.get_all_services()
    
    return {
        "services": services,
        "healthy_count": len(service_registry.get_healthy_services()),
        "total_count": len(services),
        "timestamp": datetime.utcnow().isoformat()
    }


# Include API routes
app.include_router(api_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info"
    )