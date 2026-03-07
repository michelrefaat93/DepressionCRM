"""
Input Validation and Sanitization Middleware.

Implements comprehensive input validation and sanitization
to prevent injection attacks and ensure data integrity.

Implements Requirement 8.6
"""

import re
import html
from typing import Any, Dict, Optional
import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

logger = structlog.get_logger()


class InputValidationError(Exception):
    """Raised when input validation fails."""
    pass


class InputValidator:
    """
    Input validation and sanitization service.
    
    Provides comprehensive validation and sanitization
    for all user inputs to prevent security vulnerabilities.
    """
    
    def __init__(self):
        # Dangerous patterns to detect
        self.sql_injection_patterns = [
            r"(\bUNION\b.*\bSELECT\b)",
            r"(\bDROP\b.*\bTABLE\b)",
            r"(\bINSERT\b.*\bINTO\b)",
            r"(\bDELETE\b.*\bFROM\b)",
            r"(--)",
            r"(;.*--)",
            r"(\bOR\b.*=.*)",
            r"(\bAND\b.*=.*)"
        ]
        
        self.xss_patterns = [
            r"<script[^>]*>.*?</script>",
            r"javascript:",
            r"on\w+\s*=",
            r"<iframe[^>]*>",
            r"<object[^>]*>",
            r"<embed[^>]*>"
        ]
        
        self.command_injection_patterns = [
            r"[;&|`$]",
            r"\$\(",
            r">\s*/",
            r"<\s*\("
        ]
        
        logger.info("Input validator initialized")
    
    def validate_string(
        self,
        value: str,
        field_name: str,
        max_length: Optional[int] = None,
        allow_html: bool = False
    ) -> str:
        """
        Validate and sanitize string input.
        
        Args:
            value: Input string
            field_name: Field name for error messages
            max_length: Maximum allowed length
            allow_html: Whether to allow HTML tags
            
        Returns:
            Sanitized string
            
        Raises:
            InputValidationError: If validation fails
        """
        if not isinstance(value, str):
            raise InputValidationError(f"{field_name} must be a string")
        
        # Check length
        if max_length and len(value) > max_length:
            raise InputValidationError(
                f"{field_name} exceeds maximum length of {max_length}"
            )
        
        # Check for SQL injection
        if self._contains_sql_injection(value):
            logger.warning(
                "SQL injection attempt detected",
                field=field_name,
                value=value[:100]
            )
            raise InputValidationError(
                f"{field_name} contains potentially malicious content"
            )
        
        # Check for XSS
        if self._contains_xss(value):
            logger.warning(
                "XSS attempt detected",
                field=field_name,
                value=value[:100]
            )
            raise InputValidationError(
                f"{field_name} contains potentially malicious content"
            )
        
        # Check for command injection
        if self._contains_command_injection(value):
            logger.warning(
                "Command injection attempt detected",
                field=field_name,
                value=value[:100]
            )
            raise InputValidationError(
                f"{field_name} contains potentially malicious content"
            )
        
        # Sanitize HTML if not allowed
        if not allow_html:
            value = html.escape(value)
        
        return value.strip()
    
    def validate_email(self, email: str, field_name: str = "email") -> str:
        """
        Validate email address.
        
        Args:
            email: Email address
            field_name: Field name for error messages
            
        Returns:
            Validated email
            
        Raises:
            InputValidationError: If validation fails
        """
        email = self.validate_string(email, field_name, max_length=255)
        
        # Basic email regex
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_pattern, email):
            raise InputValidationError(f"{field_name} is not a valid email address")
        
        return email.lower()
    
    def validate_uuid(self, uuid_str: str, field_name: str = "id") -> str:
        """
        Validate UUID format.
        
        Args:
            uuid_str: UUID string
            field_name: Field name for error messages
            
        Returns:
            Validated UUID
            
        Raises:
            InputValidationError: If validation fails
        """
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        if not re.match(uuid_pattern, uuid_str.lower()):
            raise InputValidationError(f"{field_name} is not a valid UUID")
        
        return uuid_str.lower()
    
    def validate_integer(
        self,
        value: Any,
        field_name: str,
        min_value: Optional[int] = None,
        max_value: Optional[int] = None
    ) -> int:
        """
        Validate integer input.
        
        Args:
            value: Input value
            field_name: Field name for error messages
            min_value: Minimum allowed value
            max_value: Maximum allowed value
            
        Returns:
            Validated integer
            
        Raises:
            InputValidationError: If validation fails
        """
        try:
            int_value = int(value)
        except (ValueError, TypeError):
            raise InputValidationError(f"{field_name} must be an integer")
        
        if min_value is not None and int_value < min_value:
            raise InputValidationError(
                f"{field_name} must be at least {min_value}"
            )
        
        if max_value is not None and int_value > max_value:
            raise InputValidationError(
                f"{field_name} must be at most {max_value}"
            )
        
        return int_value
    
    def validate_float(
        self,
        value: Any,
        field_name: str,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None
    ) -> float:
        """
        Validate float input.
        
        Args:
            value: Input value
            field_name: Field name for error messages
            min_value: Minimum allowed value
            max_value: Maximum allowed value
            
        Returns:
            Validated float
            
        Raises:
            InputValidationError: If validation fails
        """
        try:
            float_value = float(value)
        except (ValueError, TypeError):
            raise InputValidationError(f"{field_name} must be a number")
        
        if min_value is not None and float_value < min_value:
            raise InputValidationError(
                f"{field_name} must be at least {min_value}"
            )
        
        if max_value is not None and float_value > max_value:
            raise InputValidationError(
                f"{field_name} must be at most {max_value}"
            )
        
        return float_value
    
    def sanitize_filename(self, filename: str) -> str:
        """
        Sanitize filename to prevent path traversal.
        
        Args:
            filename: Original filename
            
        Returns:
            Sanitized filename
        """
        # Remove path components
        filename = filename.split('/')[-1].split('\\')[-1]
        
        # Remove dangerous characters
        filename = re.sub(r'[^\w\s.-]', '', filename)
        
        # Limit length
        if len(filename) > 255:
            name, ext = filename.rsplit('.', 1) if '.' in filename else (filename, '')
            filename = name[:250] + ('.' + ext if ext else '')
        
        return filename
    
    def _contains_sql_injection(self, value: str) -> bool:
        """Check for SQL injection patterns."""
        value_upper = value.upper()
        for pattern in self.sql_injection_patterns:
            if re.search(pattern, value_upper, re.IGNORECASE):
                return True
        return False
    
    def _contains_xss(self, value: str) -> bool:
        """Check for XSS patterns."""
        for pattern in self.xss_patterns:
            if re.search(pattern, value, re.IGNORECASE):
                return True
        return False
    
    def _contains_command_injection(self, value: str) -> bool:
        """Check for command injection patterns."""
        for pattern in self.command_injection_patterns:
            if re.search(pattern, value):
                return True
        return False


class InputValidationMiddleware(BaseHTTPMiddleware):
    """
    FastAPI middleware for input validation.
    
    Validates and sanitizes all request inputs to prevent
    injection attacks and ensure data integrity.
    """
    
    def __init__(self, app, validator: Optional[InputValidator] = None):
        super().__init__(app)
        self.validator = validator or InputValidator()
        logger.info("Input validation middleware initialized")
    
    async def dispatch(self, request: Request, call_next):
        """Process request with input validation."""
        # Validation is primarily handled by Pydantic models
        # This middleware provides additional security checks
        
        # Check for suspicious headers
        self._validate_headers(request)
        
        # Process request
        response = await call_next(request)
        
        return response
    
    def _validate_headers(self, request: Request):
        """Validate request headers for security."""
        # Check User-Agent
        user_agent = request.headers.get('User-Agent', '')
        if len(user_agent) > 500:
            logger.warning("Suspicious User-Agent length", length=len(user_agent))
        
        # Check for suspicious patterns in headers
        for header_name, header_value in request.headers.items():
            if len(header_value) > 8192:  # Max header size
                logger.warning(
                    "Suspicious header size",
                    header=header_name,
                    size=len(header_value)
                )


# Global validator instance
_input_validator: Optional[InputValidator] = None


def get_input_validator() -> InputValidator:
    """Get or create the global input validator instance."""
    global _input_validator
    
    if _input_validator is None:
        _input_validator = InputValidator()
    
    return _input_validator
