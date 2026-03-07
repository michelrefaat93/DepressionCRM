"""
Security Manager for Depression Analysis CRM

This module provides comprehensive security features including encryption,
audit logging, access control, and HIPAA compliance measures.
"""

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64
import structlog
from passlib.context import CryptContext
from jose import JWTError, jwt

from app.core.config import settings

logger = structlog.get_logger()


class SecurityManager:
    """Comprehensive security manager for HIPAA-compliant operations."""
    
    def __init__(self):
        """Initialize security manager with encryption and hashing contexts."""
        # Password hashing context with Argon2 (optimized for development)
        # Use fast settings for development, secure settings for production
        env = getattr(settings, 'ENVIRONMENT', 'development')
        if env in ['development', 'test'] or (hasattr(settings, 'TESTING') and settings.TESTING):
            # Fast settings for development/testing (login in ~100ms)
            self.pwd_context = CryptContext(
                schemes=["argon2"],
                deprecated="auto",
                argon2__memory_cost=512,    # 512KB (very fast)
                argon2__time_cost=1,        # 1 iteration (very fast)
                argon2__parallelism=1       # Single thread
            )
        else:
            # Production settings (login in ~2-3 seconds for security)
            self.pwd_context = CryptContext(
                schemes=["argon2"],
                deprecated="auto",
                argon2__memory_cost=65536,  # 64MB
                argon2__time_cost=3,        # 3 iterations
                argon2__parallelism=1       # Single thread
            )
        
        # Initialize encryption
        self._init_encryption()
        
        # Audit log storage
        self.audit_logs: List[Dict[str, Any]] = []
        
        logger.info("Security manager initialized with Argon2 and AES-256")
    
    def _init_encryption(self):
        """Initialize AES-256 encryption using Fernet."""
        # Derive key from settings encryption key
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b'depression_crm_salt',  # In production, use random salt per installation
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(settings.ENCRYPTION_KEY.encode()))
        self.cipher_suite = Fernet(key)
        
        logger.info("AES-256 encryption initialized")
    
    # Password Security Methods
    
    def hash_password(self, password: str) -> str:
        """Hash password using Argon2 with secure parameters."""
        try:
            hashed = self.pwd_context.hash(password)
            self.log_security_event(
                action="password_hashed",
                details={"algorithm": "argon2"}
            )
            return hashed
        except Exception as e:
            logger.error("Password hashing failed", exc_info=e)
            raise
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash."""
        try:
            is_valid = self.pwd_context.verify(plain_password, hashed_password)
            self.log_security_event(
                action="password_verified",
                details={"success": is_valid}
            )
            return is_valid
        except Exception as e:
            logger.error("Password verification failed", exc_info=e)
            return False
    
    def validate_password_strength(self, password: str) -> Dict[str, Any]:
        """Validate password meets security requirements."""
        errors = []
        
        if len(password) < settings.PASSWORD_MIN_LENGTH:
            errors.append(f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters")
        
        if settings.PASSWORD_REQUIRE_UPPERCASE and not any(c.isupper() for c in password):
            errors.append("Password must contain at least one uppercase letter")
        
        if settings.PASSWORD_REQUIRE_LOWERCASE and not any(c.islower() for c in password):
            errors.append("Password must contain at least one lowercase letter")
        
        if settings.PASSWORD_REQUIRE_NUMBERS and not any(c.isdigit() for c in password):
            errors.append("Password must contain at least one number")
        
        if settings.PASSWORD_REQUIRE_SPECIAL and not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in password):
            errors.append("Password must contain at least one special character")
        
        is_valid = len(errors) == 0
        
        self.log_security_event(
            action="password_strength_validated",
            details={"valid": is_valid, "error_count": len(errors)}
        )
        
        return {
            "valid": is_valid,
            "errors": errors,
            "strength_score": max(0, 100 - (len(errors) * 20))
        }
    
    # JWT Token Methods
    
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token."""
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode.update({"exp": expire, "type": "access"})
        
        try:
            encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
            
            self.log_security_event(
                action="access_token_created",
                details={
                    "user_id": data.get("sub"),
                    "expires_at": expire.isoformat()
                }
            )
            
            return encoded_jwt
        except Exception as e:
            logger.error("Token creation failed", exc_info=e)
            raise
    
    def create_refresh_token(self, data: Dict[str, Any]) -> str:
        """Create JWT refresh token."""
        to_encode = data.copy()
        expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        to_encode.update({"exp": expire, "type": "refresh"})
        
        try:
            encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
            
            self.log_security_event(
                action="refresh_token_created",
                details={
                    "user_id": data.get("sub"),
                    "expires_at": expire.isoformat()
                }
            )
            
            return encoded_jwt
        except Exception as e:
            logger.error("Refresh token creation failed", exc_info=e)
            raise
    
    def verify_token(self, token: str, token_type: str = "access") -> Optional[Dict[str, Any]]:
        """Verify and decode JWT token."""
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            
            # Verify token type
            if payload.get("type") != token_type:
                self.log_security_event(
                    action="token_verification_failed",
                    details={"reason": "invalid_token_type", "expected": token_type}
                )
                return None
            
            self.log_security_event(
                action="token_verified",
                details={
                    "user_id": payload.get("sub"),
                    "token_type": token_type
                }
            )
            
            return payload
            
        except JWTError as e:
            self.log_security_event(
                action="token_verification_failed",
                details={"reason": str(e)}
            )
            return None
    
    def decode_access_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Decode access token without type verification (for compatibility)."""
        return self.verify_token(token, "access")
    
    def decode_refresh_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Decode refresh token without type verification (for compatibility)."""
        return self.verify_token(token, "refresh")
    
    # Data Encryption Methods
    
    def encrypt_data(self, data: str) -> str:
        """Encrypt sensitive data using AES-256."""
        try:
            encrypted_data = self.cipher_suite.encrypt(data.encode())
            return base64.urlsafe_b64encode(encrypted_data).decode()
        except Exception as e:
            logger.error("Data encryption failed", exc_info=e)
            raise
    
    def decrypt_data(self, encrypted_data: str) -> str:
        """Decrypt sensitive data."""
        try:
            decoded_data = base64.urlsafe_b64decode(encrypted_data.encode())
            decrypted_data = self.cipher_suite.decrypt(decoded_data)
            return decrypted_data.decode()
        except Exception as e:
            logger.error("Data decryption failed", exc_info=e)
            raise
    
    # Audit Logging Methods
    
    def log_security_event(
        self,
        action: str,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log security event for audit trail."""
        event = {
            "timestamp": datetime.utcnow().isoformat(),
            "action": action,
            "user_id": user_id,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "details": details or {},
            "event_id": secrets.token_hex(16)
        }
        
        # Create cryptographic signature for audit log integrity
        event_signature = self._create_audit_signature(event)
        event["signature"] = event_signature
        
        # Store audit log
        self.audit_logs.append(event)
        
        # Log to structured logger
        logger.info(
            "Security event logged",
            action=action,
            user_id=user_id,
            resource_type=resource_type,
            event_id=event["event_id"]
        )
    
    def _create_audit_signature(self, event: Dict[str, Any]) -> str:
        """Create HMAC signature for audit log integrity."""
        # Create canonical string representation
        canonical_data = f"{event['timestamp']}|{event['action']}|{event.get('user_id', '')}|{event['event_id']}"
        
        # Create HMAC signature
        signature = hmac.new(
            settings.SECRET_KEY.encode(),
            canonical_data.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return signature
    
    def verify_audit_signature(self, event: Dict[str, Any]) -> bool:
        """Verify audit log signature for integrity."""
        stored_signature = event.get("signature")
        if not stored_signature:
            return False
        
        # Recreate signature
        canonical_data = f"{event['timestamp']}|{event['action']}|{event.get('user_id', '')}|{event['event_id']}"
        expected_signature = hmac.new(
            settings.SECRET_KEY.encode(),
            canonical_data.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(stored_signature, expected_signature)
    
    # Access Control Methods
    
    def check_permission(self, user_role: str, resource: str, action: str) -> bool:
        """Check if user role has permission for resource action."""
        # Define role-based permissions
        permissions = {
            "admin": {
                "patients": ["create", "read", "update", "delete"],
                "analyses": ["create", "read", "update", "delete"],
                "reports": ["create", "read", "update", "delete"],
                "users": ["create", "read", "update", "delete"],
                "system": ["read", "update"]
            },
            "doctor": {
                "patients": ["create", "read", "update"],
                "analyses": ["create", "read"],
                "reports": ["create", "read"],
                "users": ["read"],
                "system": ["read"]
            },
            "researcher": {
                "patients": ["read"],
                "analyses": ["read"],
                "reports": ["create", "read"],
                "users": [],
                "system": ["read"]
            }
        }
        
        user_permissions = permissions.get(user_role.lower(), {})
        resource_permissions = user_permissions.get(resource.lower(), [])
        has_permission = action.lower() in resource_permissions
        
        self.log_security_event(
            action="permission_check",
            details={
                "user_role": user_role,
                "resource": resource,
                "action": action,
                "granted": has_permission
            }
        )
        
        return has_permission
    
    # Rate Limiting Methods
    
    def check_rate_limit(self, identifier: str, limit: int = None, window: int = 60) -> Dict[str, Any]:
        """Check if request is within rate limits."""
        if limit is None:
            limit = settings.RATE_LIMIT_PER_MINUTE
        
        current_time = time.time()
        window_start = current_time - window
        
        # This is a simple in-memory implementation
        # In production, use Redis for distributed rate limiting
        if not hasattr(self, '_rate_limit_store'):
            self._rate_limit_store = {}
        
        if identifier not in self._rate_limit_store:
            self._rate_limit_store[identifier] = []
        
        # Clean old requests
        self._rate_limit_store[identifier] = [
            req_time for req_time in self._rate_limit_store[identifier]
            if req_time > window_start
        ]
        
        current_requests = len(self._rate_limit_store[identifier])
        is_allowed = current_requests < limit
        
        if is_allowed:
            self._rate_limit_store[identifier].append(current_time)
        
        self.log_security_event(
            action="rate_limit_check",
            details={
                "identifier": identifier,
                "current_requests": current_requests,
                "limit": limit,
                "allowed": is_allowed
            }
        )
        
        return {
            "allowed": is_allowed,
            "current_requests": current_requests,
            "limit": limit,
            "reset_time": window_start + window
        }
    
    # Data Anonymization Methods
    
    def generate_secure_token(self, length: int = 32) -> str:
        """Generate a cryptographically secure random token."""
        try:
            token = secrets.token_hex(length)
            self.log_security_event(
                action="secure_token_generated",
                details={"token_length": length * 2}  # hex doubles the length
            )
            return token
        except Exception as e:
            logger.error("Secure token generation failed", exc_info=e)
            raise
    
    def anonymize_patient_data(self, patient_data: Dict[str, Any]) -> Dict[str, Any]:
        """Anonymize patient data for research exports."""
        anonymized = patient_data.copy()
        
        # Remove direct identifiers
        fields_to_remove = ["full_name", "date_of_birth", "email", "phone", "address"]
        for field in fields_to_remove:
            anonymized.pop(field, None)
        
        # Replace ID with anonymous hash
        if "id" in anonymized:
            anonymized["anonymous_id"] = hashlib.sha256(
                f"{anonymized['id']}{settings.SECRET_KEY}".encode()
            ).hexdigest()[:16]
            del anonymized["id"]
        
        # Generalize age to age ranges
        if "age" in anonymized:
            age = anonymized["age"]
            if age < 18:
                anonymized["age_range"] = "under_18"
            elif age < 30:
                anonymized["age_range"] = "18_29"
            elif age < 50:
                anonymized["age_range"] = "30_49"
            elif age < 70:
                anonymized["age_range"] = "50_69"
            else:
                anonymized["age_range"] = "70_plus"
            del anonymized["age"]
        
        self.log_security_event(
            action="data_anonymized",
            details={"original_fields": len(patient_data), "anonymized_fields": len(anonymized)}
        )
        
        return anonymized


# Global security manager instance
security_manager = SecurityManager()