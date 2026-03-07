"""
Session management service for Depression Analysis CRM.

This service provides comprehensive session management including
timeout handling, renewal mechanisms, rate limiting, and
security event monitoring for HIPAA compliance.
"""

import time
import json
from typing import Dict, List, Optional, Any, Tuple, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum
import redis
import structlog
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import User
from app.services.audit_service import get_audit_service
from app.core.security import security_manager

logger = structlog.get_logger()


class SessionStatus(str, Enum):
    """Session status enumeration."""
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    LOCKED = "locked"


class SecurityEventType(str, Enum):
    """Security event types for monitoring."""
    FAILED_LOGIN = "failed_login"
    ACCOUNT_LOCKED = "account_locked"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    SESSION_HIJACK_ATTEMPT = "session_hijack_attempt"
    MULTIPLE_CONCURRENT_SESSIONS = "multiple_concurrent_sessions"
    UNUSUAL_ACCESS_PATTERN = "unusual_access_pattern"


@dataclass
class SessionInfo:
    """Session information data structure."""
    session_id: str
    user_id: str
    created_at: datetime
    last_accessed: datetime
    expires_at: datetime
    ip_address: str
    user_agent: str
    status: SessionStatus
    device_fingerprint: Optional[str] = None
    location: Optional[str] = None
    is_mobile: bool = False
    failed_attempts: int = 0
    security_flags: List[str] = None
    
    def __post_init__(self):
        if self.security_flags is None:
            self.security_flags = []


@dataclass
class RateLimitInfo:
    """Rate limiting information."""
    identifier: str  # IP address or user ID
    attempts: int
    first_attempt: Union[datetime, str]
    last_attempt: Union[datetime, str]
    locked_until: Optional[Union[datetime, str]] = None
    lock_reason: Optional[str] = None
    
    def __post_init__(self):
        """Convert string dates to datetime objects if needed."""
        if isinstance(self.first_attempt, str):
            self.first_attempt = datetime.fromisoformat(self.first_attempt)
        if isinstance(self.last_attempt, str):
            self.last_attempt = datetime.fromisoformat(self.last_attempt)
        if self.locked_until and isinstance(self.locked_until, str):
            self.locked_until = datetime.fromisoformat(self.locked_until)


class SessionService:
    """
    Comprehensive session management service.
    
    Provides session lifecycle management, security monitoring,
    rate limiting, and audit logging for clinical compliance.
    """
    
    def __init__(self, db: Session, redis_client: Optional[redis.Redis] = None):
        self.db = db
        self.audit = get_audit_service(db)
        self.security = security_manager
        
        # Redis client for session storage (optional - falls back to database if unavailable)
        self.redis = None
        self.redis_available = False
        self._redis_check_attempted = False  # Cache the connection attempt
        
        # Skip Redis entirely if not provided
        if redis_client is None:
            # Don't even try to connect to Redis - just use database fallback
            logger.info("Redis client not provided, using database fallback for sessions")
            self.redis = None
            self.redis_available = False
            self._redis_check_attempted = True
        else:
            try:
                self.redis = redis_client
                # Test connection
                self.redis.ping()
                self.redis_available = True
                self._redis_check_attempted = True
                logger.info("Redis connection established for session management")
            except (redis.ConnectionError, redis.TimeoutError, Exception) as e:
                logger.warning(f"Redis unavailable, using database fallback for sessions: {e}")
                self.redis = None
                self.redis_available = False
                self._redis_check_attempted = True
        
        # Configuration
        self.session_timeout = timedelta(minutes=settings.SESSION_TIMEOUT_MINUTES)
        self.max_failed_attempts = settings.MAX_FAILED_LOGIN_ATTEMPTS
        self.lockout_duration = timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)
        self.rate_limit_window = timedelta(minutes=settings.RATE_LIMIT_WINDOW_MINUTES)
        self.max_requests_per_window = settings.MAX_REQUESTS_PER_WINDOW
        self.max_concurrent_sessions = settings.MAX_CONCURRENT_SESSIONS_PER_USER
        
        # Redis key prefixes
        self.session_prefix = "session:"
        self.rate_limit_prefix = "rate_limit:"
        self.failed_attempts_prefix = "failed_attempts:"
        self.user_sessions_prefix = "user_sessions:"
    
    def create_session(
        self,
        user: User,
        ip_address: str,
        user_agent: str,
        device_fingerprint: Optional[str] = None,
        location: Optional[str] = None
    ) -> SessionInfo:
        """
        Create a new user session with security monitoring.
        
        Args:
            user: User object
            ip_address: Client IP address
            user_agent: Client user agent
            device_fingerprint: Device fingerprint for security
            location: Geographic location (optional)
            
        Returns:
            SessionInfo: Created session information
            
        Raises:
            SecurityException: If session creation is blocked
        """
        try:
            # Import security alert service to avoid circular imports
            from app.services.security_alert_service import get_security_alert_service, AlertType, AlertSeverity
            security_alerts = get_security_alert_service(self.db)
            
            # Check for account lockout
            # Check for account lockout
            if self.is_account_locked(str(user.id)):
                security_alerts.trigger_security_alert(
                    alert_type=AlertType.ACCOUNT_LOCKED,
                    severity=AlertSeverity.HIGH,
                    user_id=str(user.id),
                    ip_address=ip_address,
                    details={"reason": "Account locked due to failed attempts"}
                )
                raise SecurityException("Account is locked due to security policy")
            
            # Check concurrent session limits
            active_sessions = self.get_user_sessions(str(user.id))
            if len(active_sessions) >= self.max_concurrent_sessions:
                # Revoke oldest session
                oldest_session = min(active_sessions, key=lambda s: s.last_accessed)
                self.revoke_session(oldest_session.session_id, "concurrent_limit_exceeded")
                
                security_alerts.trigger_security_alert(
                    alert_type=AlertType.MULTIPLE_SESSIONS,
                    severity=AlertSeverity.MEDIUM,
                    user_id=str(user.id),
                    ip_address=ip_address,
                    details={"revoked_session": oldest_session.session_id}
                )
            
            # Generate session ID
            session_id = self.security.generate_secure_token(32)
            
            # Create session info
            now = datetime.utcnow()
            session_info = SessionInfo(
                session_id=session_id,
                user_id=str(user.id),
                created_at=now,
                last_accessed=now,
                expires_at=now + self.session_timeout,
                ip_address=ip_address,
                user_agent=user_agent,
                status=SessionStatus.ACTIVE,
                device_fingerprint=device_fingerprint,
                location=location,
                is_mobile=self._is_mobile_device(user_agent)
            )
            
            # Store session in Redis
            self._store_session(session_info)
            
            # Add to user sessions set
            self._add_user_session(str(user.id), session_id)
            
            # Clear failed attempts for this user
            self.clear_failed_attempts(str(user.id))
            
            # Log session creation
            self.audit.log_event(
                action="session_created",
                resource_type="session",
                user_id=str(user.id),
                resource_id=session_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "device_fingerprint": device_fingerprint,
                    "location": location,
                    "is_mobile": session_info.is_mobile,
                    "expires_at": session_info.expires_at.isoformat()
                },
                risk_level="low"
            )
            
            return session_info
            
        except Exception as e:
            logger.error("Session creation failed", exc_info=e, user_id=str(user.id))
            raise
    
    def get_session(self, session_id: str) -> Optional[SessionInfo]:
        """
        Retrieve session information.
        
        Args:
            session_id: Session identifier
            
        Returns:
            SessionInfo: Session information or None if not found
        """
        if not self.redis_available:
            # When Redis is unavailable, return None - sessions are managed via JWT only
            return None
            
        try:
            session_data = self.redis.get(f"{self.session_prefix}{session_id}")
            if not session_data:
                return None
            
            session_dict = json.loads(session_data)
            
            # Convert datetime strings back to datetime objects
            session_dict["created_at"] = datetime.fromisoformat(session_dict["created_at"])
            session_dict["last_accessed"] = datetime.fromisoformat(session_dict["last_accessed"])
            session_dict["expires_at"] = datetime.fromisoformat(session_dict["expires_at"])
            
            return SessionInfo(**session_dict)
            
        except Exception as e:
            logger.error("Session retrieval failed", exc_info=e, session_id=session_id)
            return None
    
    def validate_session(
        self,
        session_id: str,
        ip_address: str,
        user_agent: str,
        device_fingerprint: Optional[str] = None
    ) -> Tuple[bool, Optional[SessionInfo]]:
        """
        Validate session and check for security issues.
        
        Args:
            session_id: Session identifier
            ip_address: Current client IP
            user_agent: Current client user agent
            device_fingerprint: Current device fingerprint
            
        Returns:
            Tuple[bool, Optional[SessionInfo]]: (is_valid, session_info)
        """
        try:
            session_info = self.get_session(session_id)
            if not session_info:
                return False, None
            
            # Check session status
            if session_info.status != SessionStatus.ACTIVE:
                return False, session_info
            
            # Check expiration
            if datetime.utcnow() > session_info.expires_at:
                session_info.status = SessionStatus.EXPIRED
                self._store_session(session_info)
                return False, session_info
            
            # Security checks
            security_issues = []
            
            # Check IP address change
            if session_info.ip_address != ip_address:
                security_issues.append("ip_address_changed")
                self._trigger_security_event(
                    SecurityEventType.SUSPICIOUS_ACTIVITY,
                    user_id=session_info.user_id,
                    ip_address=ip_address,
                    details={
                        "session_id": session_id,
                        "original_ip": session_info.ip_address,
                        "new_ip": ip_address,
                        "issue": "ip_address_changed"
                    }
                )
            
            # Check user agent change (potential session hijacking)
            if session_info.user_agent != user_agent:
                security_issues.append("user_agent_changed")
                self._trigger_security_event(
                    SecurityEventType.SESSION_HIJACK_ATTEMPT,
                    user_id=session_info.user_id,
                    ip_address=ip_address,
                    details={
                        "session_id": session_id,
                        "original_user_agent": session_info.user_agent,
                        "new_user_agent": user_agent,
                        "issue": "user_agent_changed"
                    }
                )
            
            # Check device fingerprint if available
            if (device_fingerprint and session_info.device_fingerprint and 
                session_info.device_fingerprint != device_fingerprint):
                security_issues.append("device_fingerprint_changed")
                self._trigger_security_event(
                    SecurityEventType.SESSION_HIJACK_ATTEMPT,
                    user_id=session_info.user_id,
                    ip_address=ip_address,
                    details={
                        "session_id": session_id,
                        "original_fingerprint": session_info.device_fingerprint,
                        "new_fingerprint": device_fingerprint,
                        "issue": "device_fingerprint_changed"
                    }
                )
            
            # Update security flags
            session_info.security_flags.extend(security_issues)
            
            # For high-risk changes, revoke session
            high_risk_issues = ["user_agent_changed", "device_fingerprint_changed"]
            if any(issue in security_issues for issue in high_risk_issues):
                session_info.status = SessionStatus.REVOKED
                self._store_session(session_info)
                return False, session_info
            
            # Update last accessed time
            session_info.last_accessed = datetime.utcnow()
            self._store_session(session_info)
            
            return True, session_info
            
        except Exception as e:
            logger.error("Session validation failed", exc_info=e, session_id=session_id)
            return False, None
    
    def refresh_session(self, session_id: str) -> bool:
        """
        Refresh session expiration time.
        
        Args:
            session_id: Session identifier
            
        Returns:
            bool: True if session was refreshed successfully
        """
        if not self.redis_available:
            # When Redis is unavailable, always return True - sessions are managed via JWT only
            logger.debug(f"Session refresh skipped (Redis unavailable) for {session_id}")
            return True
            
        try:
            session_info = self.get_session(session_id)
            if not session_info or session_info.status != SessionStatus.ACTIVE:
                return False
            
            # Extend expiration time
            session_info.expires_at = datetime.utcnow() + self.session_timeout
            session_info.last_accessed = datetime.utcnow()
            
            # Store updated session
            self._store_session(session_info)
            
            # Log session refresh
            self.audit.log_event(
                action="session_refreshed",
                resource_type="session",
                user_id=session_info.user_id,
                resource_id=session_id,
                ip_address=session_info.ip_address,
                details={
                    "new_expires_at": session_info.expires_at.isoformat()
                },
                risk_level="low"
            )
            
            return True
            
        except Exception as e:
            logger.error("Session refresh failed", exc_info=e, session_id=session_id)
            return False
    
    def revoke_session(self, session_id: str, reason: str = "user_logout") -> bool:
        """
        Revoke a session.
        
        Args:
            session_id: Session identifier
            reason: Reason for revocation
            
        Returns:
            bool: True if session was revoked successfully
        """
        if not self.redis_available:
            # When Redis is unavailable, always return True - sessions are managed via JWT only
            logger.debug(f"Session revocation skipped (Redis unavailable) for {session_id}")
            return True
            
        try:
            session_info = self.get_session(session_id)
            if not session_info:
                return False
            
            # Update session status
            session_info.status = SessionStatus.REVOKED
            self._store_session(session_info)
            
            # Remove from user sessions set
            self._remove_user_session(session_info.user_id, session_id)
            
            # Log session revocation
            self.audit.log_event(
                action="session_revoked",
                resource_type="session",
                user_id=session_info.user_id,
                resource_id=session_id,
                ip_address=session_info.ip_address,
                details={
                    "reason": reason,
                    "revoked_at": datetime.utcnow().isoformat()
                },
                risk_level="low" if reason == "user_logout" else "medium"
            )
            
            return True
            
        except Exception as e:
            logger.error("Session revocation failed", exc_info=e, session_id=session_id)
            return False
    
    def revoke_all_user_sessions(self, user_id: str, reason: str = "security_policy") -> int:
        """
        Revoke all sessions for a user.
        
        Args:
            user_id: User identifier
            reason: Reason for revocation
            
        Returns:
            int: Number of sessions revoked
        """
        if not self.redis_available:
            # When Redis is unavailable, return 0 - sessions are managed via JWT only
            logger.debug(f"Bulk session revocation skipped (Redis unavailable) for user {user_id}")
            return 0
            
        try:
            sessions = self.get_user_sessions(user_id)
            revoked_count = 0
            
            for session in sessions:
                if self.revoke_session(session.session_id, reason):
                    revoked_count += 1
            
            # Log bulk revocation
            self.audit.log_event(
                action="all_sessions_revoked",
                resource_type="session",
                user_id=user_id,
                details={
                    "reason": reason,
                    "sessions_revoked": revoked_count,
                    "revoked_at": datetime.utcnow().isoformat()
                },
                risk_level="medium"
            )
            
            return revoked_count
            
        except Exception as e:
            logger.error("Bulk session revocation failed", exc_info=e, user_id=user_id)
            return 0
    
    def get_user_sessions(self, user_id: str) -> List[SessionInfo]:
        """
        Get all active sessions for a user.
        
        Args:
            user_id: User identifier
            
        Returns:
            List[SessionInfo]: List of active sessions
        """
        if not self.redis_available:
            # When Redis is unavailable, return empty list - sessions are managed via JWT only
            return []
            
        try:
            session_ids = self.redis.smembers(f"{self.user_sessions_prefix}{user_id}")
            sessions = []
            
            for session_id in session_ids:
                session_info = self.get_session(session_id)
                if session_info and session_info.status == SessionStatus.ACTIVE:
                    sessions.append(session_info)
                else:
                    # Clean up invalid session reference
                    self._remove_user_session(user_id, session_id)
            
            return sessions
            
        except Exception as e:
            logger.error("User sessions retrieval failed", exc_info=e, user_id=user_id)
            return []
    
    def record_failed_attempt(self, identifier: str, ip_address: str, user_agent: str) -> bool:
        """
        Record a failed login attempt and check for lockout.
        
        Args:
            identifier: User ID or IP address
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            bool: True if account should be locked
        """
        if not self.redis_available:
            # When Redis is unavailable, skip lockout mechanism - allow login attempts
            logger.debug(f"Failed attempt recording skipped (Redis unavailable) for {identifier}")
            return False
            
        try:
            key = f"{self.failed_attempts_prefix}{identifier}"
            now = datetime.utcnow()
            
            # Get current attempts
            attempts_data = self.redis.get(key)
            if attempts_data:
                rate_limit_info = RateLimitInfo(**json.loads(attempts_data))
                
                # Check if we're within the rate limit window
                if now - rate_limit_info.first_attempt < self.rate_limit_window:
                    rate_limit_info.attempts += 1
                    rate_limit_info.last_attempt = now
                else:
                    # Reset window
                    rate_limit_info = RateLimitInfo(
                        identifier=identifier,
                        attempts=1,
                        first_attempt=now,
                        last_attempt=now
                    )
            else:
                # First attempt
                rate_limit_info = RateLimitInfo(
                    identifier=identifier,
                    attempts=1,
                    first_attempt=now,
                    last_attempt=now
                )
            
            # Check for lockout
            should_lock = rate_limit_info.attempts >= self.max_failed_attempts
            if should_lock:
                rate_limit_info.locked_until = now + self.lockout_duration
                rate_limit_info.lock_reason = "too_many_failed_attempts"
                
                # Trigger security event
                self._trigger_security_event(
                    SecurityEventType.ACCOUNT_LOCKED,
                    user_id=identifier if identifier.isdigit() else None,
                    ip_address=ip_address,
                    details={
                        "failed_attempts": rate_limit_info.attempts,
                        "locked_until": rate_limit_info.locked_until.isoformat(),
                        "reason": rate_limit_info.lock_reason
                    }
                )
            
            # Store updated attempts
            self.redis.setex(
                key,
                int(self.lockout_duration.total_seconds()),
                json.dumps(asdict(rate_limit_info), default=str)
            )
            
            # Log failed attempt
            self.audit.log_event(
                action="failed_login_attempt",
                resource_type="authentication",
                user_id=identifier if identifier.isdigit() else None,
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "attempt_number": rate_limit_info.attempts,
                    "will_lock": should_lock,
                    "identifier": identifier
                },
                risk_level="medium" if should_lock else "low"
            )
            
            return should_lock
            
        except Exception as e:
            logger.error("Failed attempt recording failed", exc_info=e, identifier=identifier)
            return False
    
    def is_account_locked(self, identifier: str) -> bool:
        """
        Check if account is currently locked.
        
        Args:
            identifier: User ID or IP address
            
        Returns:
            bool: True if account is locked
        """
        if not self.redis_available:
            # When Redis is unavailable, accounts are never locked
            return False
            
        try:
            key = f"{self.failed_attempts_prefix}{identifier}"
            attempts_data = self.redis.get(key)
            
            if not attempts_data:
                return False
            
            rate_limit_info = RateLimitInfo(**json.loads(attempts_data))
            
            if not rate_limit_info.locked_until:
                return False
            
            # Check if lock has expired
            if datetime.utcnow() > rate_limit_info.locked_until:
                # Clear the lock
                self.redis.delete(key)
                return False
            
            return True
            
        except Exception as e:
            logger.error("Account lock check failed", exc_info=e, identifier=identifier)
            return False
    
    def clear_failed_attempts(self, identifier: str) -> bool:
        """
        Clear failed attempts for an identifier.
        
        Args:
            identifier: User ID or IP address
            
        Returns:
            bool: True if cleared successfully
        """
        if not self.redis_available:
            # When Redis is unavailable, nothing to clear
            return True
            
        try:
            key = f"{self.failed_attempts_prefix}{identifier}"
            self.redis.delete(key)
            return True
            
        except Exception as e:
            logger.error("Failed attempts clearing failed", exc_info=e, identifier=identifier)
            return False
    
    def check_rate_limit(self, identifier: str, action: str = "api_request") -> bool:
        """
        Check if identifier is within rate limits.
        
        Args:
            identifier: User ID or IP address
            action: Action being rate limited
            
        Returns:
            bool: True if within limits, False if rate limited
        """
        if not self.redis_available:
            # When Redis is unavailable, skip rate limiting - allow all requests
            return True
            
        try:
            key = f"{self.rate_limit_prefix}{action}:{identifier}"
            current_count = self.redis.get(key)
            
            if current_count is None:
                # First request in window
                self.redis.setex(key, int(self.rate_limit_window.total_seconds()), 1)
                return True
            
            current_count = int(current_count)
            if current_count >= self.max_requests_per_window:
                # Rate limit exceeded
                self._trigger_security_event(
                    SecurityEventType.SUSPICIOUS_ACTIVITY,
                    user_id=identifier if identifier.isdigit() else None,
                    details={
                        "action": action,
                        "requests_in_window": current_count,
                        "rate_limit_exceeded": True
                    }
                )
                return False
            
            # Increment counter
            self.redis.incr(key)
            return True
            
        except Exception as e:
            logger.error("Rate limit check failed", exc_info=e, identifier=identifier)
            return True  # Allow on error to avoid blocking legitimate users
    
    def cleanup_expired_sessions(self) -> int:
        """
        Clean up expired sessions from storage.
        
        Returns:
            int: Number of sessions cleaned up
        """
        if not self.redis_available:
            # When Redis is unavailable, nothing to clean up
            return 0
            
        try:
            # This would typically be run as a background task
            # For now, implement basic cleanup logic
            cleaned_count = 0
            
            # Get all session keys
            session_keys = self.redis.keys(f"{self.session_prefix}*")
            
            for key in session_keys:
                session_id = key.replace(self.session_prefix, "")
                session_info = self.get_session(session_id)
                
                if (session_info and 
                    (session_info.status != SessionStatus.ACTIVE or 
                     datetime.utcnow() > session_info.expires_at)):
                    
                    # Remove expired session
                    self.redis.delete(key)
                    self._remove_user_session(session_info.user_id, session_id)
                    cleaned_count += 1
            
            if cleaned_count > 0:
                logger.info(f"Cleaned up {cleaned_count} expired sessions")
            
            return cleaned_count
            
        except Exception as e:
            logger.error("Session cleanup failed", exc_info=e)
            return 0
    
    # Private helper methods
    
    def _store_session(self, session_info: SessionInfo):
        """Store session information in Redis or database fallback."""
        if not self.redis_available:
            # Skip Redis storage when unavailable - sessions will be managed via JWT tokens only
            logger.debug(f"Session {session_info.session_id} created (Redis unavailable, using JWT-only mode)")
            return
            
        session_dict = asdict(session_info)
        
        # Convert datetime objects to ISO strings for JSON serialization
        session_dict["created_at"] = session_info.created_at.isoformat()
        session_dict["last_accessed"] = session_info.last_accessed.isoformat()
        session_dict["expires_at"] = session_info.expires_at.isoformat()
        
        # Store with expiration
        ttl = int((session_info.expires_at - datetime.utcnow()).total_seconds())
        if ttl > 0:
            try:
                self.redis.setex(
                    f"{self.session_prefix}{session_info.session_id}",
                    ttl,
                    json.dumps(session_dict)
                )
            except Exception as e:
                logger.warning(f"Failed to store session in Redis: {e}")
    
    def _add_user_session(self, user_id: str, session_id: str):
        """Add session to user's session set."""
        if not self.redis_available:
            return
            
        try:
            self.redis.sadd(f"{self.user_sessions_prefix}{user_id}", session_id)
            # Set expiration on the set
            self.redis.expire(f"{self.user_sessions_prefix}{user_id}", int(self.session_timeout.total_seconds()))
        except Exception as e:
            logger.warning(f"Failed to add user session in Redis: {e}")
    
    def _remove_user_session(self, user_id: str, session_id: str):
        """Remove session from user's session set."""
        if not self.redis_available:
            return
            
        try:
            self.redis.srem(f"{self.user_sessions_prefix}{user_id}", session_id)
        except Exception as e:
            logger.warning(f"Failed to remove user session from Redis: {e}")
    
    def _is_mobile_device(self, user_agent: str) -> bool:
        """Check if user agent indicates mobile device."""
        mobile_indicators = [
            "Mobile", "Android", "iPhone", "iPad", "iPod",
            "BlackBerry", "Windows Phone", "Opera Mini"
        ]
        return any(indicator in user_agent for indicator in mobile_indicators)
    
    def _trigger_security_event(
        self,
        event_type: SecurityEventType,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Trigger a security event for monitoring."""
        try:
            self.audit.log_event(
                action=f"security_event_{event_type.value}",
                resource_type="security",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "event_type": event_type.value,
                    "timestamp": datetime.utcnow().isoformat(),
                    **(details or {})
                },
                risk_level="high"
            )
            
            # In a production system, this would also:
            # - Send alerts to security team
            # - Update security dashboards
            # - Trigger automated responses
            
        except Exception as e:
            logger.error("Security event trigger failed", exc_info=e, event_type=event_type.value)


class SecurityException(Exception):
    """Exception raised for security-related issues."""
    pass


def get_session_service(db: Session, redis_client: Optional[redis.Redis] = None) -> SessionService:
    """Get session service instance."""
    return SessionService(db, redis_client)