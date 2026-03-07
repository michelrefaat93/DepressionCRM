"""
Rate Limiting Middleware for Depression Analysis CRM.

Implements rate limiting and request throttling to protect
the API from abuse and ensure fair resource usage.

Implements Requirement 8.6
"""

import time
from typing import Dict, Optional, Callable
from collections import defaultdict
from datetime import datetime, timedelta
import structlog
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()


class RateLimitExceeded(Exception):
    """Raised when rate limit is exceeded."""
    pass


class RateLimiter:
    """
    Token bucket rate limiter.
    
    Implements rate limiting using the token bucket algorithm
    with configurable limits per endpoint and user.
    """
    
    def __init__(
        self,
        requests_per_minute: int = 60,
        requests_per_hour: int = 1000,
        burst_size: int = 10
    ):
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        self.burst_size = burst_size
        
        # Storage for rate limit tracking
        self.minute_buckets: Dict[str, Dict] = defaultdict(lambda: {
            'tokens': self.requests_per_minute,
            'last_update': time.time()
        })
        self.hour_buckets: Dict[str, Dict] = defaultdict(lambda: {
            'tokens': self.requests_per_hour,
            'last_update': time.time()
        })
        
        logger.info(
            "Rate limiter initialized",
            requests_per_minute=requests_per_minute,
            requests_per_hour=requests_per_hour
        )
    
    def check_rate_limit(
        self,
        identifier: str,
        cost: int = 1
    ) -> bool:
        """
        Check if request is within rate limits.
        
        Args:
            identifier: Unique identifier (user_id, IP, etc.)
            cost: Cost of the request in tokens
            
        Returns:
            bool: True if within limits
            
        Raises:
            RateLimitExceeded: If rate limit exceeded
        """
        current_time = time.time()
        
        # Check minute limit
        minute_key = f"{identifier}:minute"
        if not self._check_bucket(
            self.minute_buckets[minute_key],
            self.requests_per_minute,
            60,  # 1 minute
            current_time,
            cost
        ):
            logger.warning(
                "Rate limit exceeded (minute)",
                identifier=identifier,
                limit=self.requests_per_minute
            )
            raise RateLimitExceeded(
                f"Rate limit exceeded: {self.requests_per_minute} requests per minute"
            )
        
        # Check hour limit
        hour_key = f"{identifier}:hour"
        if not self._check_bucket(
            self.hour_buckets[hour_key],
            self.requests_per_hour,
            3600,  # 1 hour
            current_time,
            cost
        ):
            logger.warning(
                "Rate limit exceeded (hour)",
                identifier=identifier,
                limit=self.requests_per_hour
            )
            raise RateLimitExceeded(
                f"Rate limit exceeded: {self.requests_per_hour} requests per hour"
            )
        
        return True
    
    def _check_bucket(
        self,
        bucket: Dict,
        capacity: int,
        refill_time: float,
        current_time: float,
        cost: int
    ) -> bool:
        """
        Check and update token bucket.
        
        Args:
            bucket: Token bucket dict
            capacity: Maximum tokens
            refill_time: Time to refill bucket (seconds)
            current_time: Current timestamp
            cost: Tokens to consume
            
        Returns:
            bool: True if tokens available
        """
        # Calculate tokens to add based on time elapsed
        time_elapsed = current_time - bucket['last_update']
        tokens_to_add = (time_elapsed / refill_time) * capacity
        
        # Update bucket
        bucket['tokens'] = min(capacity, bucket['tokens'] + tokens_to_add)
        bucket['last_update'] = current_time
        
        # Check if enough tokens
        if bucket['tokens'] >= cost:
            bucket['tokens'] -= cost
            return True
        
        return False
    
    def get_rate_limit_status(self, identifier: str) -> Dict[str, any]:
        """
        Get current rate limit status for identifier.
        
        Args:
            identifier: Unique identifier
            
        Returns:
            Dict with rate limit status
        """
        current_time = time.time()
        
        minute_key = f"{identifier}:minute"
        hour_key = f"{identifier}:hour"
        
        # Update buckets
        minute_bucket = self.minute_buckets[minute_key]
        hour_bucket = self.hour_buckets[hour_key]
        
        self._check_bucket(minute_bucket, self.requests_per_minute, 60, current_time, 0)
        self._check_bucket(hour_bucket, self.requests_per_hour, 3600, current_time, 0)
        
        return {
            'requests_remaining_minute': int(minute_bucket['tokens']),
            'requests_limit_minute': self.requests_per_minute,
            'requests_remaining_hour': int(hour_bucket['tokens']),
            'requests_limit_hour': self.requests_per_hour,
            'reset_minute': datetime.fromtimestamp(
                minute_bucket['last_update'] + 60
            ).isoformat(),
            'reset_hour': datetime.fromtimestamp(
                hour_bucket['last_update'] + 3600
            ).isoformat()
        }


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for rate limiting.
    
    Applies rate limiting to all API requests with
    configurable limits and exemptions.
    """
    
    def __init__(
        self,
        app,
        rate_limiter: Optional[RateLimiter] = None,
        exempt_paths: Optional[list] = None
    ):
        super().__init__(app)
        self.rate_limiter = rate_limiter or RateLimiter()
        self.exempt_paths = exempt_paths or ['/docs', '/redoc', '/openapi.json', '/health']
        logger.info("Rate limit middleware initialized")
    
    async def dispatch(self, request: Request, call_next: Callable):
        """Process request with rate limiting."""
        # Skip rate limiting for exempt paths
        if any(request.url.path.startswith(path) for path in self.exempt_paths):
            return await call_next(request)
        
        # Get identifier (user ID or IP address)
        identifier = self._get_identifier(request)
        
        try:
            # Check rate limit
            self.rate_limiter.check_rate_limit(identifier)
            
            # Get rate limit status
            status = self.rate_limiter.get_rate_limit_status(identifier)
            
            # Process request
            response = await call_next(request)
            
            # Add rate limit headers
            response.headers['X-RateLimit-Limit-Minute'] = str(status['requests_limit_minute'])
            response.headers['X-RateLimit-Remaining-Minute'] = str(status['requests_remaining_minute'])
            response.headers['X-RateLimit-Limit-Hour'] = str(status['requests_limit_hour'])
            response.headers['X-RateLimit-Remaining-Hour'] = str(status['requests_remaining_hour'])
            response.headers['X-RateLimit-Reset-Minute'] = status['reset_minute']
            response.headers['X-RateLimit-Reset-Hour'] = status['reset_hour']
            
            return response
            
        except RateLimitExceeded as e:
            # Return 429 Too Many Requests
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    'error': 'rate_limit_exceeded',
                    'message': str(e),
                    'identifier': identifier
                },
                headers={
                    'Retry-After': '60'
                }
            )
    
    def _get_identifier(self, request: Request) -> str:
        """Get unique identifier for rate limiting."""
        # Try to get user ID from request state (set by auth middleware)
        if hasattr(request.state, 'user') and request.state.user:
            return f"user:{request.state.user.id}"
        
        # Fall back to IP address
        client_ip = request.client.host if request.client else 'unknown'
        forwarded_for = request.headers.get('X-Forwarded-For')
        if forwarded_for:
            client_ip = forwarded_for.split(',')[0].strip()
        
        return f"ip:{client_ip}"


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get or create the global rate limiter instance."""
    global _rate_limiter
    
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    
    return _rate_limiter
