"""
Security Headers Middleware.

Implements comprehensive security headers including CORS
configuration and protection against common web vulnerabilities.

Implements Requirement 8.6
"""

from typing import List, Optional
import structlog
from fastapi import Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for security headers.
    
    Adds comprehensive security headers to all responses
    to protect against common web vulnerabilities.
    """
    
    def __init__(self, app, enable_hsts: bool = True):
        super().__init__(app)
        self.enable_hsts = enable_hsts
        logger.info("Security headers middleware initialized")
    
    async def dispatch(self, request: Request, call_next):
        """Add security headers to response."""
        response = await call_next(request)
        
        # Strict-Transport-Security (HSTS)
        if self.enable_hsts:
            response.headers['Strict-Transport-Security'] = (
                'max-age=31536000; includeSubDomains; preload'
            )
        
        # X-Content-Type-Options
        response.headers['X-Content-Type-Options'] = 'nosniff'
        
        # X-Frame-Options
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        
        # X-XSS-Protection
        response.headers['X-XSS-Protection'] = '1; mode=block'
        
        # Referrer-Policy
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        # Content-Security-Policy
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'self'"
        )
        
        # Permissions-Policy (formerly Feature-Policy)
        response.headers['Permissions-Policy'] = (
            'geolocation=(), microphone=(), camera=()'
        )
        
        # X-Permitted-Cross-Domain-Policies
        response.headers['X-Permitted-Cross-Domain-Policies'] = 'none'
        
        # Remove server header
        if 'Server' in response.headers:
            del response.headers['Server']
        
        # Remove X-Powered-By header
        if 'X-Powered-By' in response.headers:
            del response.headers['X-Powered-By']
        
        return response


def configure_cors(
    app,
    allowed_origins: Optional[List[str]] = None,
    allow_credentials: bool = True,
    allowed_methods: Optional[List[str]] = None,
    allowed_headers: Optional[List[str]] = None,
    max_age: int = 600
):
    """
    Configure CORS middleware for the application.
    
    Args:
        app: FastAPI application
        allowed_origins: List of allowed origins
        allow_credentials: Whether to allow credentials
        allowed_methods: List of allowed HTTP methods
        allowed_headers: List of allowed headers
        max_age: Max age for preflight requests
    """
    if allowed_origins is None:
        # Default to localhost for development
        allowed_origins = [
            "http://localhost:3000",
            "http://localhost:8000",
            "https://localhost:3000",
            "https://localhost:8000"
        ]
    
    if allowed_methods is None:
        allowed_methods = ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"]
    
    if allowed_headers is None:
        allowed_headers = ["*"]
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_credentials,
        allow_methods=allowed_methods,
        allow_headers=allowed_headers,
        max_age=max_age
    )
    
    logger.info(
        "CORS configured",
        allowed_origins=allowed_origins,
        allow_credentials=allow_credentials
    )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware for logging all API requests.
    
    Logs request details for security monitoring and debugging.
    """
    
    def __init__(self, app, log_body: bool = False):
        super().__init__(app)
        self.log_body = log_body
        logger.info("Request logging middleware initialized")
    
    async def dispatch(self, request: Request, call_next):
        """Log request details."""
        # Get client info
        client_ip = request.client.host if request.client else 'unknown'
        forwarded_for = request.headers.get('X-Forwarded-For')
        if forwarded_for:
            client_ip = forwarded_for.split(',')[0].strip()
        
        # Log request
        logger.info(
            "API request",
            method=request.method,
            path=request.url.path,
            client_ip=client_ip,
            user_agent=request.headers.get('User-Agent', 'unknown')
        )
        
        # Process request
        response = await call_next(request)
        
        # Log response
        logger.info(
            "API response",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code
        )
        
        return response


def setup_security_middleware(
    app,
    enable_rate_limiting: bool = True,
    enable_input_validation: bool = True,
    enable_security_headers: bool = True,
    enable_request_logging: bool = True,
    enable_cors: bool = True,
    cors_origins: Optional[List[str]] = None
):
    """
    Set up all security middleware for the application.
    
    Args:
        app: FastAPI application
        enable_rate_limiting: Enable rate limiting
        enable_input_validation: Enable input validation
        enable_security_headers: Enable security headers
        enable_request_logging: Enable request logging
        enable_cors: Enable CORS
        cors_origins: Allowed CORS origins
    """
    # Add middleware in reverse order (last added = first executed)
    
    # Security headers (last to execute, adds headers to response)
    if enable_security_headers:
        app.add_middleware(SecurityHeadersMiddleware)
    
    # Request logging
    if enable_request_logging:
        app.add_middleware(RequestLoggingMiddleware)
    
    # Input validation
    if enable_input_validation:
        from app.middleware.input_validator import InputValidationMiddleware
        app.add_middleware(InputValidationMiddleware)
    
    # Rate limiting
    if enable_rate_limiting:
        from app.middleware.rate_limiter import RateLimitMiddleware
        app.add_middleware(RateLimitMiddleware)
    
    # CORS (first to execute for preflight requests)
    if enable_cors:
        configure_cors(app, allowed_origins=cors_origins)
    
    logger.info(
        "Security middleware configured",
        rate_limiting=enable_rate_limiting,
        input_validation=enable_input_validation,
        security_headers=enable_security_headers,
        request_logging=enable_request_logging,
        cors=enable_cors
    )
