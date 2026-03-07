"""
Middleware package for Depression Analysis CRM.

Provides security middleware including rate limiting,
input validation, security headers, and CORS configuration.
"""

from app.middleware.rate_limiter import (
    RateLimiter,
    RateLimitMiddleware,
    RateLimitExceeded,
    get_rate_limiter
)
from app.middleware.input_validator import (
    InputValidator,
    InputValidationMiddleware,
    InputValidationError,
    get_input_validator
)
from app.middleware.security_headers import (
    SecurityHeadersMiddleware,
    RequestLoggingMiddleware,
    configure_cors,
    setup_security_middleware
)

__all__ = [
    # Rate limiting
    'RateLimiter',
    'RateLimitMiddleware',
    'RateLimitExceeded',
    'get_rate_limiter',
    
    # Input validation
    'InputValidator',
    'InputValidationMiddleware',
    'InputValidationError',
    'get_input_validator',
    
    # Security headers
    'SecurityHeadersMiddleware',
    'RequestLoggingMiddleware',
    'configure_cors',
    'setup_security_middleware'
]
