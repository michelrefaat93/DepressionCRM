"""
Authentication API endpoints.

This module provides REST API endpoints for user authentication
including registration, login, logout, password management, and
JWT token operations with comprehensive security and audit logging.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, Dict, Any
from datetime import datetime

from app.core.database import get_db
from app.core.security import security_manager
from app.services.auth_service import (
    get_auth_service, AuthService, 
    InvalidCredentialsError, UserNotFoundError, 
    UserAlreadyExistsError, AccountLockedError, 
    PasswordValidationError
)
from app.models.user import User, UserRole

# Security scheme
security = HTTPBearer()

# Router
router = APIRouter(prefix="/auth", tags=["authentication"])


# Request/Response Models

class UserRegistrationRequest(BaseModel):
    """User registration request model."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    first_name: str = Field(..., min_length=1, max_length=50)
    last_name: str = Field(..., min_length=1, max_length=50)
    role: UserRole = UserRole.DOCTOR
    
    @validator("password")
    def validate_password(cls, v):
        """Validate password meets security requirements."""
        # Basic validation - detailed validation in service
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class UserLoginRequest(BaseModel):
    """User login request model."""
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class PasswordChangeRequest(BaseModel):
    """Password change request model."""
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    
    @validator("new_password")
    def validate_new_password(cls, v):
        """Validate new password meets security requirements."""
        if len(v) < 8:
            raise ValueError("New password must be at least 8 characters long")
        return v


class PasswordResetRequest(BaseModel):
    """Password reset request model."""
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Password reset confirmation model."""
    reset_token: str = Field(..., min_length=1, max_length=255)
    new_password: str = Field(..., min_length=8, max_length=128)
    
    @validator("new_password")
    def validate_new_password(cls, v):
        """Validate new password meets security requirements."""
        if len(v) < 8:
            raise ValueError("New password must be at least 8 characters long")
        return v


class TokenRefreshRequest(BaseModel):
    """Token refresh request model."""
    refresh_token: str = Field(..., min_length=1)


class UserResponse(BaseModel):
    """User response model."""
    id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: UserRole
    is_active: bool
    email_verified: bool
    last_login: Optional[datetime] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    """Token response model with session information."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    session_id: str
    user: UserResponse


class MessageResponse(BaseModel):
    """Generic message response model."""
    message: str
    success: bool = True


# Helper functions

def get_client_info(request: Request) -> tuple[Optional[str], Optional[str]]:
    """Extract client IP and user agent from request."""
    # Get real IP (considering proxies)
    ip_address = (
        request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or
        request.headers.get("X-Real-IP") or
        request.client.host if request.client else None
    )
    
    user_agent = request.headers.get("User-Agent")
    
    return ip_address, user_agent


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    """Get current authenticated user from JWT token."""
    auth_service = get_auth_service(db)
    
    try:
        user = auth_service.get_current_user(credentials.credentials)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Get current active user."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user


# API Endpoints

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserRegistrationRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Register a new user.
    
    Creates a new user account with encrypted personal information
    and comprehensive audit logging.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        user = auth_service.register_user(
            email=user_data.email,
            password=user_data.password,
            first_name=user_data.first_name,
            last_name=user_data.last_name,
            role=user_data.role,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        # Decrypt fields for response
        response_data = {
            "id": str(user.id),
            "email": user.email,
            "first_name": security_manager.decrypt_data(user.first_name) if user.first_name else None,
            "last_name": security_manager.decrypt_data(user.last_name) if user.last_name else None,
            "role": user.role,
            "is_active": user.is_active,
            "email_verified": user.email_verified,
            "last_login": user.last_login,
            "created_at": user.created_at
        }
        
        return UserResponse(**response_data)
        
    except UserAlreadyExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except PasswordValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed"
        )


@router.post("/login", response_model=TokenResponse)
async def login_user(
    login_data: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Authenticate user and return JWT tokens with session management.
    
    Validates credentials, creates secure session, and returns access and refresh tokens
    with comprehensive security logging and device fingerprinting.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    # Extract device fingerprint from headers (if provided by client)
    device_fingerprint = request.headers.get("X-Device-Fingerprint")
    location = request.headers.get("X-User-Location")
    
    try:
        user, tokens = auth_service.authenticate_user(
            email=login_data.email,
            password=login_data.password,
            ip_address=ip_address,
            user_agent=user_agent,
            device_fingerprint=device_fingerprint,
            location=location
        )
        
        # Decrypt fields for response
        user_data = {
            "id": str(user.id),
            "email": user.email,
            "first_name": security_manager.decrypt_data(user.first_name) if user.first_name else None,
            "last_name": security_manager.decrypt_data(user.last_name) if user.last_name else None,
            "role": user.role,
            "is_active": user.is_active,
            "email_verified": user.email_verified,
            "last_login": user.last_login,
            "created_at": user.created_at
        }
        
        return TokenResponse(
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_type=tokens["token_type"],
            expires_in=tokens["expires_in"],
            session_id=tokens["session_id"],
            user=UserResponse(**user_data)
        )
        
    except (InvalidCredentialsError, UserNotFoundError) as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )
    except AccountLockedError as e:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed"
        )


@router.post("/refresh", response_model=Dict[str, Any])
async def refresh_token(
    refresh_data: TokenRefreshRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Refresh access token using refresh token with session validation.
    
    Generates new access token from valid refresh token and extends session.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        tokens = auth_service.refresh_session(
            refresh_token=refresh_data.refresh_token,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not tokens:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )
        
        return tokens
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token refresh failed"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token refresh failed"
        )


@router.post("/logout", response_model=MessageResponse)
async def logout_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Log out current user by revoking their session.
    
    Invalidates user session and logs logout event with comprehensive audit trail.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        # Decode token to get user and session information
        payload = security_manager.decode_access_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        user_id = payload.get("sub")
        session_id = payload.get("session_id")
        
        if not user_id or not session_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format"
            )
        
        # Logout user (revoke session)
        success = auth_service.logout_user(
            session_id=session_id,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Logout failed"
            )
        
        return MessageResponse(message="Successfully logged out")
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed"
        )


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    password_data: PasswordChangeRequest,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Change user password.
    
    Updates user password with validation and security logging.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        success = auth_service.change_password(
            user_id=str(current_user.id),
            current_password=password_data.current_password,
            new_password=password_data.new_password,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if success:
            return MessageResponse(message="Password changed successfully")
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Password change failed"
            )
            
    except InvalidCredentialsError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect"
        )
    except PasswordValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password change failed"
        )


@router.post("/request-password-reset", response_model=MessageResponse)
async def request_password_reset(
    reset_data: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Request password reset.
    
    Generates password reset token and sends reset instructions.
    In production, this would send an email with the reset link.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        reset_token = auth_service.request_password_reset(
            email=reset_data.email,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        # In production, send email with reset link
        # For development, return the token (remove in production)
        return MessageResponse(
            message="Password reset instructions sent to your email",
            # Remove this in production:
            # reset_token=reset_token
        )
        
    except Exception as e:
        # Always return success to prevent user enumeration
        return MessageResponse(
            message="Password reset instructions sent to your email"
        )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    reset_data: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Reset password using reset token.
    
    Completes password reset process with new password.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        success = auth_service.reset_password(
            reset_token=reset_data.reset_token,
            new_password=reset_data.new_password,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if success:
            return MessageResponse(message="Password reset successfully")
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Password reset failed"
            )
            
    except InvalidCredentialsError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token"
        )
    except PasswordValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset failed"
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_active_user)
):
    """
    Get current user information.
    
    Returns the authenticated user's profile information.
    """
    try:
        # Decrypt fields for response
        user_data = {
            "id": str(current_user.id),
            "email": current_user.email,
            "first_name": security_manager.decrypt_data(current_user.first_name) if current_user.first_name else None,
            "last_name": security_manager.decrypt_data(current_user.last_name) if current_user.last_name else None,
            "role": current_user.role,
            "is_active": current_user.is_active,
            "email_verified": current_user.email_verified,
            "last_login": current_user.last_login,
            "created_at": current_user.created_at
        }
        
        return UserResponse(**user_data)
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve user information"
        )


@router.get("/verify-token")
async def verify_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """
    Verify JWT token validity.
    
    Returns token information if valid.
    """
    auth_service = get_auth_service(db)
    
    try:
        payload = auth_service.verify_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        return {
            "valid": True,
            "user_id": payload.get("sub"),
            "email": payload.get("email"),
            "role": payload.get("role"),
            "expires_at": payload.get("exp")
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )


@router.get("/sessions", response_model=Dict[str, Any])
async def get_user_sessions(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Get all active sessions for the current user.
    
    Returns list of active sessions with security information.
    """
    auth_service = get_auth_service(db)
    
    try:
        # Get session service
        from app.services.session_service import get_session_service
        session_service = get_session_service(db)
        
        sessions = session_service.get_user_sessions(str(current_user.id))
        
        # Convert sessions to response format
        session_data = []
        for session in sessions:
            session_data.append({
                "session_id": session.session_id,
                "created_at": session.created_at.isoformat(),
                "last_accessed": session.last_accessed.isoformat(),
                "expires_at": session.expires_at.isoformat(),
                "ip_address": session.ip_address,
                "user_agent": session.user_agent,
                "location": session.location,
                "is_mobile": session.is_mobile,
                "status": session.status.value,
                "security_flags": session.security_flags
            })
        
        return {
            "sessions": session_data,
            "total_sessions": len(session_data)
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve sessions"
        )


@router.post("/revoke-all-sessions", response_model=MessageResponse)
async def revoke_all_sessions(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Revoke all sessions for the current user.
    
    Logs out user from all devices and sessions for security purposes.
    """
    auth_service = get_auth_service(db)
    ip_address, user_agent = get_client_info(request)
    
    try:
        revoked_count = auth_service.revoke_all_user_sessions(
            user_id=str(current_user.id),
            reason="user_requested",
            ip_address=ip_address
        )
        
        return MessageResponse(
            message=f"Successfully revoked {revoked_count} sessions",
            success=True
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to revoke sessions"
        )


@router.post("/revoke-session/{session_id}", response_model=MessageResponse)
async def revoke_specific_session(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """
    Revoke a specific session for the current user.
    
    Allows users to log out from specific devices/sessions.
    """
    try:
        # Get session service
        from app.services.session_service import get_session_service
        session_service = get_session_service(db)
        
        # Verify session belongs to current user
        session_info = session_service.get_session(session_id)
        if not session_info or session_info.user_id != str(current_user.id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found"
            )
        
        # Revoke session
        success = session_service.revoke_session(session_id, "user_requested")
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to revoke session"
            )
        
        return MessageResponse(
            message="Session revoked successfully",
            success=True
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to revoke session"
        )