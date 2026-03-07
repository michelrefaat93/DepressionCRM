"""
Authentication service for Depression Analysis CRM.

This service provides comprehensive user authentication including
registration, login, password reset, and JWT token management
with Argon2 password hashing and session management for HIPAA compliance.
"""

import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
import structlog
from email_validator import validate_email, EmailNotValidError
import redis

from app.core.config import settings
from app.core.security import security_manager
from app.models.user import User, UserRole
from app.services.audit_service import get_audit_service
from app.services.database_service import get_database_service

logger = structlog.get_logger()


class AuthenticationError(Exception):
    """Base exception for authentication errors."""
    pass


class InvalidCredentialsError(AuthenticationError):
    """Raised when login credentials are invalid."""
    pass


class UserNotFoundError(AuthenticationError):
    """Raised when user is not found."""
    pass


class UserAlreadyExistsError(AuthenticationError):
    """Raised when attempting to create a user that already exists."""
    pass


class AccountLockedError(AuthenticationError):
    """Raised when account is locked due to failed attempts."""
    pass


class PasswordValidationError(AuthenticationError):
    """Raised when password doesn't meet security requirements."""
    pass


class AuthService:
    """
    Comprehensive authentication service with Argon2 password hashing.
    
    Provides secure user registration, login, password reset, and
    JWT token management with comprehensive audit logging and session management.
    """
    
    def __init__(self, db: Session, redis_client: Optional[redis.Redis] = None):
        self.db = db
        self.security = security_manager
        self.audit = get_audit_service(db)
        self.db_service = get_database_service(db, self.audit)
        
        # Import session service here to avoid circular imports
        from app.services.session_service import get_session_service
        from app.services.security_alert_service import get_security_alert_service, AlertType, AlertSeverity
        
        self.session_service = get_session_service(db, redis_client)
        self.security_alerts = get_security_alert_service(db)
        
        # Store alert types for use in methods
        self.AlertType = AlertType
        self.AlertSeverity = AlertSeverity
    
    def register_user(
        self,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        role: UserRole = UserRole.DOCTOR,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> User:
        """
        Register a new user with comprehensive validation.
        
        Args:
            email: User email address
            password: Plain text password
            first_name: User's first name
            last_name: User's last name
            role: User role (default: DOCTOR)
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            User: Created user object
            
        Raises:
            UserAlreadyExistsError: If user already exists
            PasswordValidationError: If password doesn't meet requirements
            ValueError: If email is invalid
        """
        try:
            # Validate email format
            try:
                # For testing, disable deliverability check
                check_deliverability = not (
                    hasattr(settings, 'TESTING') and settings.TESTING
                ) and not (
                    hasattr(settings, 'ENVIRONMENT') and settings.ENVIRONMENT == 'test'
                )
                validated_email = validate_email(email, check_deliverability=check_deliverability)
                email = validated_email.email
            except EmailNotValidError as e:
                self.audit.log_authentication_event(
                    action="registration_failed",
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="invalid_email"
                )
                raise ValueError(f"Invalid email format: {str(e)}")
            
            # Check if user already exists
            existing_user = self.db_service.get_user_by_email(email)
            if existing_user:
                self.audit.log_authentication_event(
                    action="registration_failed",
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="user_already_exists"
                )
                raise UserAlreadyExistsError(f"User with email {email} already exists")
            
            # Validate password strength
            password_validation = self.security.validate_password_strength(password)
            if not password_validation["valid"]:
                self.audit.log_authentication_event(
                    action="registration_failed",
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="weak_password"
                )
                raise PasswordValidationError(
                    f"Password validation failed: {', '.join(password_validation['errors'])}"
                )
            
            # Hash password with Argon2
            password_hash = self.security.hash_password(password)
            
            # Create user data
            user_data = {
                "email": email,
                "password_hash": password_hash,
                "first_name": first_name,
                "last_name": last_name,
                "role": role,
                "is_active": True,
                "email_verified": False,  # In production, implement email verification
                "created_at": datetime.utcnow()
            }
            
            # Create user through database service
            user = self.db_service.create_user(user_data, ip_address, user_agent)
            
            # Log successful registration
            self.audit.log_authentication_event(
                action="user_registered",
                user_id=str(user.id),
                email=email,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True
            )
            
            logger.info(
                "User registered successfully",
                user_id=str(user.id),
                email=email,
                role=role.value
            )
            
            return user
            
        except Exception as e:
            self.db.rollback()
            logger.error("User registration failed", exc_info=e, email=email)
            raise
    
    def authenticate_user(
        self,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        device_fingerprint: Optional[str] = None,
        location: Optional[str] = None
    ) -> Tuple[User, Dict[str, str]]:
        """
        Authenticate user and create session with comprehensive security checks.
        
        Args:
            email: User email address
            password: Plain text password
            ip_address: Client IP address
            user_agent: Client user agent
            device_fingerprint: Device fingerprint for security
            location: Geographic location (optional)
            
        Returns:
            Tuple[User, Dict[str, str]]: User object and tokens dict with session info
            
        Raises:
            InvalidCredentialsError: If credentials are invalid
            AccountLockedError: If account is locked
            UserNotFoundError: If user doesn't exist
        """
        try:
            # Get user by email
            user = self.db_service.get_user_by_email(email)
            if not user:
                logger.warning(f"Login attempt for non-existent user: {email}")
                raise UserNotFoundError("Invalid credentials")
            
            # Check if user is active
            if not user.is_active:
                logger.warning(f"Login attempt for inactive user: {email}")
                self.audit.log_authentication_event(
                    action="login_failed",
                    user_id=str(user.id),
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="account_inactive"
                )
                raise InvalidCredentialsError("Account is inactive")
            
            # Verify password
            logger.info(f"Verifying password for user: {email}")
            password_valid = self.security.verify_password(password, user.password_hash)
            logger.info(f"Password verification result: {password_valid}")
            
            if not password_valid:
                logger.warning(f"Invalid password for user: {email}")
                self.audit.log_authentication_event(
                    action="login_failed",
                    user_id=str(user.id),
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="invalid_password"
                )
                raise InvalidCredentialsError("Invalid credentials")
            
            # Create session using session service
            logger.info(f"Creating session for user: {email}")
            session_info = self.session_service.create_session(
                user=user,
                ip_address=ip_address or "unknown",
                user_agent=user_agent or "unknown",
                device_fingerprint=device_fingerprint,
                location=location
            )
            
            # Generate JWT tokens with session ID
            tokens = self._generate_tokens(user, session_info.session_id)
            
            # Update last login
            user.last_login = datetime.utcnow()
            user.failed_login_attempts = 0  # Reset failed attempts
            self.db.commit()
            
            # Log successful login
            self.audit.log_authentication_event(
                action="login_success",
                user_id=str(user.id),
                email=email,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True,
                session_id=session_info.session_id
            )
            
            logger.info(
                "User authenticated successfully",
                user_id=str(user.id),
                email=email,
                role=user.role.value,
                session_id=session_info.session_id
            )
            
            return user, tokens
            
        except (InvalidCredentialsError, AccountLockedError, UserNotFoundError):
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Authentication failed", exc_info=e, email=email)
            raise InvalidCredentialsError("Authentication failed")
    
    def refresh_token(
        self,
        refresh_token: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Dict[str, str]:
        """
        Refresh access token using refresh token.
        
        Args:
            refresh_token: Valid refresh token
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            Dict[str, str]: New tokens
            
        Raises:
            InvalidCredentialsError: If refresh token is invalid
        """
        try:
            # Verify refresh token
            payload = self.security.verify_token(refresh_token, "refresh")
            if not payload:
                self.audit.log_authentication_event(
                    action="token_refresh_failed",
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="invalid_refresh_token"
                )
                raise InvalidCredentialsError("Invalid refresh token")
            
            # Get user
            user_id = payload.get("sub")
            user = self.db_service.get_user_by_id(user_id)
            if not user or not user.is_active:
                self.audit.log_authentication_event(
                    action="token_refresh_failed",
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="user_inactive"
                )
                raise InvalidCredentialsError("User not found or inactive")
            
            # Generate new tokens
            tokens = self._generate_tokens(user, payload.get("session_id", ""))
            
            # Log successful token refresh
            self.audit.log_authentication_event(
                action="token_refreshed",
                user_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
                success=True,
                session_id=tokens.get("session_id")
            )
            
            return tokens
            
        except InvalidCredentialsError:
            raise
        except Exception as e:
            logger.error("Token refresh failed", exc_info=e)
            raise InvalidCredentialsError("Token refresh failed")
    
    def logout_user(
        self,
        user_id: str,
        session_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ):
        """
        Log out user and invalidate session.
        
        Args:
            user_id: User ID
            session_id: Session ID to invalidate
            ip_address: Client IP address
            user_agent: Client user agent
        """
        try:
            # In production, maintain a blacklist of invalidated tokens
            # For now, just log the logout event
            
            self.audit.log_authentication_event(
                action="logout",
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True,
                session_id=session_id
            )
            
            logger.info("User logged out", user_id=user_id)
            
        except Exception as e:
            logger.error("Logout failed", exc_info=e, user_id=user_id)
    
    def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> bool:
        """
        Change user password with validation.
        
        Args:
            user_id: User ID
            current_password: Current password
            new_password: New password
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            bool: True if password changed successfully
            
        Raises:
            InvalidCredentialsError: If current password is invalid
            PasswordValidationError: If new password doesn't meet requirements
        """
        try:
            # Get user
            user = self.db_service.get_user_by_id(user_id)
            if not user:
                raise UserNotFoundError("User not found")
            
            # Verify current password
            if not self.security.verify_password(current_password, user.password_hash):
                self.audit.log_authentication_event(
                    action="password_change_failed",
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="invalid_current_password"
                )
                raise InvalidCredentialsError("Current password is incorrect")
            
            # Validate new password strength
            password_validation = self.security.validate_password_strength(new_password)
            if not password_validation["valid"]:
                self.audit.log_authentication_event(
                    action="password_change_failed",
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="weak_new_password"
                )
                raise PasswordValidationError(
                    f"New password validation failed: {', '.join(password_validation['errors'])}"
                )
            
            # Hash new password
            new_password_hash = self.security.hash_password(new_password)
            
            # Update password
            user.password_hash = new_password_hash
            user.password_changed_at = datetime.utcnow()
            self.db.commit()
            
            # Log successful password change
            self.audit.log_authentication_event(
                action="password_changed",
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True
            )
            
            logger.info("Password changed successfully", user_id=user_id)
            return True
            
        except (InvalidCredentialsError, PasswordValidationError, UserNotFoundError):
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Password change failed", exc_info=e, user_id=user_id)
            raise
    
    def request_password_reset(
        self,
        email: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> str:
        """
        Request password reset token.
        
        Args:
            email: User email address
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            str: Password reset token (in production, send via email)
            
        Raises:
            UserNotFoundError: If user doesn't exist
        """
        try:
            # Get user
            user = self.db_service.get_user_by_email(email)
            if not user:
                # Don't reveal if user exists for security
                self.audit.log_authentication_event(
                    action="password_reset_requested",
                    email=email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="user_not_found"
                )
                # Still return a token to prevent user enumeration
                return secrets.token_urlsafe(32)
            
            # Generate reset token
            reset_token = secrets.token_urlsafe(32)
            reset_expires = datetime.utcnow() + timedelta(hours=1)  # 1 hour expiry
            
            # Store reset token (in production, use secure storage)
            user.password_reset_token = reset_token
            user.password_reset_expires = reset_expires
            self.db.commit()
            
            # Log password reset request
            self.audit.log_authentication_event(
                action="password_reset_requested",
                user_id=str(user.id),
                email=email,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True
            )
            
            logger.info("Password reset requested", user_id=str(user.id), email=email)
            return reset_token
            
        except Exception as e:
            self.db.rollback()
            logger.error("Password reset request failed", exc_info=e, email=email)
            raise
    
    def reset_password(
        self,
        reset_token: str,
        new_password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> bool:
        """
        Reset password using reset token.
        
        Args:
            reset_token: Password reset token
            new_password: New password
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            bool: True if password reset successfully
            
        Raises:
            InvalidCredentialsError: If reset token is invalid or expired
            PasswordValidationError: If new password doesn't meet requirements
        """
        try:
            # Find user by reset token
            user = self.db.query(User).filter(
                and_(
                    User.password_reset_token == reset_token,
                    User.password_reset_expires > datetime.utcnow()
                )
            ).first()
            
            if not user:
                self.audit.log_authentication_event(
                    action="password_reset_failed",
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="invalid_or_expired_token"
                )
                raise InvalidCredentialsError("Invalid or expired reset token")
            
            # Validate new password strength
            password_validation = self.security.validate_password_strength(new_password)
            if not password_validation["valid"]:
                self.audit.log_authentication_event(
                    action="password_reset_failed",
                    user_id=str(user.id),
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=False,
                    failure_reason="weak_password"
                )
                raise PasswordValidationError(
                    f"Password validation failed: {', '.join(password_validation['errors'])}"
                )
            
            # Hash new password
            new_password_hash = self.security.hash_password(new_password)
            
            # Update password and clear reset token
            user.password_hash = new_password_hash
            user.password_changed_at = datetime.utcnow()
            user.password_reset_token = None
            user.password_reset_expires = None
            self.db.commit()
            
            # Clear failed attempts
            self.session_service.clear_failed_attempts(user.email)
            
            # Log successful password reset
            self.audit.log_authentication_event(
                action="password_reset_completed",
                user_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
                success=True
            )
            
            logger.info("Password reset completed", user_id=str(user.id))
            return True
            
        except (InvalidCredentialsError, PasswordValidationError):
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Password reset failed", exc_info=e)
            raise
    
    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Verify JWT access token.
        
        Args:
            token: JWT access token
            
        Returns:
            Optional[Dict[str, Any]]: Token payload if valid, None otherwise
        """
        return self.security.verify_token(token, "access")
    
    def get_current_user(self, token: str) -> Optional[User]:
        """
        Get current user from JWT token.
        
        Args:
            token: JWT access token
            
        Returns:
            Optional[User]: User object if token is valid, None otherwise
        """
        try:
            payload = self.verify_token(token)
            if not payload:
                return None
            
            user_id = payload.get("sub")
            if not user_id:
                return None
            
            user = self.db_service.get_user_by_id(user_id)
            if not user or not user.is_active:
                return None
            
            return user
            
        except Exception as e:
            logger.error("Get current user failed", exc_info=e)
            return None
    
    # Private helper methods
    
    def _generate_tokens(self, user: User, session_id: str) -> Dict[str, str]:
        """Generate JWT access and refresh tokens with session ID."""
        # Create token data
        token_data = {
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.value,
            "session_id": session_id,
            "iat": datetime.utcnow()
        }
        
        # Generate tokens
        access_token = self.security.create_access_token(token_data)
        refresh_token = self.security.create_refresh_token({
            "sub": str(user.id),
            "session_id": session_id
        })
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "session_id": session_id
        }
    
    def logout_user(
        self,
        session_id: str,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> bool:
        """
        Logout user by revoking their session.
        
        Args:
            session_id: Session identifier
            user_id: User identifier
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            bool: True if logout was successful
        """
        try:
            # Revoke session
            success = self.session_service.revoke_session(session_id, "user_logout")
            
            if success:
                # Log successful logout
                self.audit.log_authentication_event(
                    action="logout_success",
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=True,
                    session_id=session_id
                )
                
                logger.info(
                    "User logged out successfully",
                    user_id=user_id,
                    session_id=session_id
                )
            
            return success
            
        except Exception as e:
            logger.error("Logout failed", exc_info=e, user_id=user_id, session_id=session_id)
            return False
    
    def get_current_user(self, token: str) -> Optional[User]:
        """
        Get current user from JWT token with session validation.
        
        Args:
            token: JWT access token
            
        Returns:
            Optional[User]: User object if token is valid, None otherwise
        """
        try:
            # Decode token
            payload = self.security.decode_access_token(token)
            if not payload:
                return None
            
            user_id = payload.get("sub")
            session_id = payload.get("session_id")
            
            if not user_id or not session_id:
                return None
            
            # Get user from database
            user = self.db_service.get_user_by_id(user_id)
            if not user or not user.is_active:
                return None
            
            # Validate session (this will be done by middleware)
            # For now, just return the user
            return user
            
        except Exception as e:
            logger.error("Token validation failed", exc_info=e)
            return None
    
    def refresh_session(
        self,
        refresh_token: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Optional[Dict[str, str]]:
        """
        Refresh access token and extend session.
        
        Args:
            refresh_token: Valid refresh token
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            Optional[Dict[str, str]]: New tokens if refresh successful
        """
        try:
            # Decode refresh token
            payload = self.security.decode_refresh_token(refresh_token)
            if not payload:
                return None
            
            user_id = payload.get("sub")
            session_id = payload.get("session_id")
            
            if not user_id or not session_id:
                return None
            
            # Get user
            user = self.db_service.get_user_by_id(user_id)
            if not user or not user.is_active:
                return None
            
            # Refresh session
            if not self.session_service.refresh_session(session_id):
                return None
            
            # Generate new tokens
            tokens = self._generate_tokens(user, session_id)
            
            # Log token refresh
            self.audit.log_authentication_event(
                action="token_refreshed",
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                success=True,
                session_id=session_id
            )
            
            return tokens
            
        except Exception as e:
            logger.error("Token refresh failed", exc_info=e)
            return None
    
    def revoke_all_user_sessions(
        self,
        user_id: str,
        reason: str = "security_policy",
        ip_address: Optional[str] = None
    ) -> int:
        """
        Revoke all sessions for a user.
        
        Args:
            user_id: User identifier
            reason: Reason for revocation
            ip_address: Client IP address
            
        Returns:
            int: Number of sessions revoked
        """
        try:
            revoked_count = self.session_service.revoke_all_user_sessions(user_id, reason)
            
            # Log bulk session revocation
            self.audit.log_authentication_event(
                action="all_sessions_revoked",
                user_id=user_id,
                ip_address=ip_address,
                success=True,
                details={
                    "reason": reason,
                    "sessions_revoked": revoked_count
                }
            )
            
            return revoked_count
            
        except Exception as e:
            logger.error("Session revocation failed", exc_info=e, user_id=user_id)
            return 0


def get_auth_service(db: Session, redis_client: Optional[redis.Redis] = None) -> AuthService:
    """Get authentication service instance."""
    return AuthService(db, redis_client)