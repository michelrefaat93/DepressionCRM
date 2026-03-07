"""
Basic tests for authentication service.

Tests core authentication functionality including registration,
login, password management, and JWT token operations.
"""

import pytest
from datetime import datetime, timedelta
import uuid

from app.core.database import Base
from app.services.auth_service import get_auth_service, AuthService
from app.services.auth_service import (
    InvalidCredentialsError, UserNotFoundError, 
    UserAlreadyExistsError, PasswordValidationError
)
from app.models.user import User, UserRole
from app.core.security import security_manager


@pytest.fixture
def auth_service(db_session, mock_redis_fixture):
    """Create authentication service instance."""
    return get_auth_service(db_session, mock_redis_fixture)


def test_user_registration(auth_service):
    """Test user registration with valid data."""
    user = auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe",
        role=UserRole.DOCTOR
    )
    
    assert user.id is not None
    assert user.email == "test@example.com"
    assert user.role == UserRole.DOCTOR
    assert user.is_active is True
    
    # Verify password is hashed
    assert user.password_hash != "SecurePass123!"
    assert security_manager.verify_password("SecurePass123!", user.password_hash)


def test_user_registration_duplicate_email(auth_service):
    """Test user registration with duplicate email."""
    # Register first user
    auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe"
    )
    
    # Try to register with same email
    with pytest.raises(UserAlreadyExistsError):
        auth_service.register_user(
            email="test@example.com",
            password="AnotherPass123!",
            first_name="Jane",
            last_name="Smith"
        )


def test_user_registration_weak_password(auth_service):
    """Test user registration with weak password."""
    with pytest.raises(PasswordValidationError):
        auth_service.register_user(
            email="test@example.com",
            password="weak",
            first_name="John",
            last_name="Doe"
        )


def test_user_authentication_success(auth_service):
    """Test successful user authentication."""
    # Register user
    auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe"
    )
    
    # Authenticate user
    user, tokens = auth_service.authenticate_user(
        email="test@example.com",
        password="SecurePass123!"
    )
    
    assert user.email == "test@example.com"
    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"


def test_user_authentication_invalid_credentials(auth_service):
    """Test authentication with invalid credentials."""
    # Register user
    auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe"
    )
    
    # Try to authenticate with wrong password
    with pytest.raises(InvalidCredentialsError):
        auth_service.authenticate_user(
            email="test@example.com",
            password="WrongPassword"
        )


def test_user_authentication_nonexistent_user(auth_service):
    """Test authentication with nonexistent user."""
    with pytest.raises(UserNotFoundError):
        auth_service.authenticate_user(
            email="nonexistent@example.com",
            password="SomePassword123!"
        )


def test_token_verification(auth_service):
    """Test JWT token verification."""
    # Register and authenticate user
    auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe"
    )
    
    user, tokens = auth_service.authenticate_user(
        email="test@example.com",
        password="SecurePass123!"
    )
    
    # Verify access token
    payload = auth_service.verify_token(tokens["access_token"])
    assert payload is not None
    assert payload["email"] == "test@example.com"
    assert payload["sub"] == str(user.id)


def test_get_current_user(auth_service):
    """Test getting current user from token."""
    # Register and authenticate user
    auth_service.register_user(
        email="test@example.com",
        password="SecurePass123!",
        first_name="John",
        last_name="Doe"
    )
    
    user, tokens = auth_service.authenticate_user(
        email="test@example.com",
        password="SecurePass123!"
    )
    
    # Get current user from token
    current_user = auth_service.get_current_user(tokens["access_token"])
    assert current_user is not None
    assert current_user.id == user.id
    assert current_user.email == user.email


def test_password_change(auth_service):
    """Test password change functionality."""
    # Register user
    user = auth_service.register_user(
        email="test@example.com",
        password="OldPass123!",
        first_name="John",
        last_name="Doe"
    )
    
    # Change password
    success = auth_service.change_password(
        user_id=str(user.id),
        current_password="OldPass123!",
        new_password="NewPass123!"
    )
    
    assert success is True
    
    # Verify old password no longer works
    with pytest.raises(InvalidCredentialsError):
        auth_service.authenticate_user(
            email="test@example.com",
            password="OldPass123!"
        )
    
    # Verify new password works
    user, tokens = auth_service.authenticate_user(
        email="test@example.com",
        password="NewPass123!"
    )
    assert user.email == "test@example.com"


def test_password_reset_flow(auth_service):
    """Test password reset functionality."""
    # Register user
    user = auth_service.register_user(
        email="test@example.com",
        password="OldPass123!",
        first_name="John",
        last_name="Doe"
    )
    
    # Request password reset
    reset_token = auth_service.request_password_reset("test@example.com")
    assert reset_token is not None
    assert len(reset_token) > 0
    
    # Reset password
    success = auth_service.reset_password(
        reset_token=reset_token,
        new_password="NewPass123!"
    )
    
    assert success is True
    
    # Verify new password works
    user, tokens = auth_service.authenticate_user(
        email="test@example.com",
        password="NewPass123!"
    )
    assert user.email == "test@example.com"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])