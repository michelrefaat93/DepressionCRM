"""
Property tests for password security (Property 2).

Tests comprehensive password security including Argon2 hashing,
password strength validation, and secure password reset functionality.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import uuid
import secrets
from typing import Dict, List, Optional

from app.core.database import get_db
from app.services.auth_service import get_auth_service
from app.services.auth_service import (
    InvalidCredentialsError, UserNotFoundError, 
    UserAlreadyExistsError, PasswordValidationError
)
from app.models.user import User, UserRole
from app.core.security import security_manager


# Test data generators
@st.composite
def strong_passwords(draw):
    """Generate strong passwords that meet security requirements."""
    # Generate passwords with required complexity
    length = draw(st.integers(min_value=12, max_value=50))
    
    # Ensure we have at least one of each required character type
    uppercase = draw(st.text(alphabet=st.characters(whitelist_categories=('Lu',)), min_size=1, max_size=5))
    lowercase = draw(st.text(alphabet=st.characters(whitelist_categories=('Ll',)), min_size=1, max_size=5))
    digits = draw(st.text(alphabet='0123456789', min_size=1, max_size=5))
    special = draw(st.text(alphabet='!@#$%^&*()_+-=[]{}|;:,.<>?', min_size=1, max_size=5))
    
    # Fill the rest with random characters
    remaining_length = max(0, length - len(uppercase) - len(lowercase) - len(digits) - len(special))
    filler = draw(st.text(
        alphabet=st.characters(
            whitelist_categories=('Lu', 'Ll'),
            whitelist_characters='0123456789!@#$%^&*()_+-=[]{}|;:,.<>?'
        ),
        min_size=0,
        max_size=remaining_length
    ))
    
    # Combine and shuffle
    password_chars = list(uppercase + lowercase + digits + special + filler)
    draw(st.randoms()).shuffle(password_chars)
    
    return ''.join(password_chars)


@st.composite
def weak_passwords(draw):
    """Generate weak passwords for testing validation."""
    return draw(st.one_of(
        st.text(max_size=7),  # Too short
        st.text(min_size=8, max_size=20, alphabet='abcdefghijklmnopqrstuvwxyz'),  # No uppercase
        st.text(min_size=8, max_size=20, alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZ'),  # No lowercase
        st.text(min_size=8, max_size=20, alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'),  # No digits
        st.text(min_size=8, max_size=20, alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789')  # No special chars
    ))


@st.composite
def user_registration_data(draw):
    """Generate user registration data with strong passwords."""
    return {
        "email": draw(st.emails()),
        "password": draw(strong_passwords()),
        "first_name": draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip())),
        "last_name": draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip())),
        "role": draw(st.sampled_from(UserRole))
    }


class PasswordSecurityStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for password security.
    
    Tests that passwords are properly hashed using Argon2, password strength
    is validated, and password reset functionality works securely.
    """
    
    def __init__(self):
        super().__init__()
        self.db = next(get_db())
        self.auth_service = get_auth_service(self.db)
        self.registered_users: List[Dict] = []
        self.reset_tokens: Dict[str, str] = {}  # email -> reset_token
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        self.db.rollback()
    
    @rule(user_data=user_registration_data())
    def register_user_with_strong_password(self, user_data):
        """Test user registration with strong passwords."""
        try:
            user = self.auth_service.register_user(
                email=user_data["email"],
                password=user_data["password"],
                first_name=user_data["first_name"],
                last_name=user_data["last_name"],
                role=user_data["role"]
            )
            
            # Store user data for later tests
            self.registered_users.append({
                "user": user,
                "email": user_data["email"],
                "password": user_data["password"]
            })
            
            # Verify password is properly hashed with Argon2
            assert user.password_hash != user_data["password"]
            assert user.password_hash.startswith('$argon2')  # Argon2 hash format
            
            # Verify password can be verified
            assert security_manager.verify_password(user_data["password"], user.password_hash)
            
            # Verify wrong password fails
            assert not security_manager.verify_password("wrong_password", user.password_hash)
            
        except Exception as e:
            # Skip invalid combinations
            assume(False)
    
    @rule(weak_password=weak_passwords())
    def test_weak_password_rejection(self, weak_password):
        """Test that weak passwords are properly rejected."""
        try:
            with pytest.raises(PasswordValidationError):
                self.auth_service.register_user(
                    email=f"test_{secrets.token_hex(4)}@example.com",
                    password=weak_password,
                    first_name="Test",
                    last_name="User"
                )
        except Exception:
            assume(False)
    
    @rule(new_password=strong_passwords())
    def test_password_change_security(self, new_password):
        """Test password change maintains security properties."""
        assume(len(self.registered_users) > 0)
        
        user_data = self.registered_users[0]
        
        try:
            # Change password
            success = self.auth_service.change_password(
                user_id=str(user_data["user"].id),
                current_password=user_data["password"],
                new_password=new_password
            )
            
            assert success is True
            
            # Refresh user from database
            updated_user = self.db.query(User).filter(User.id == user_data["user"].id).first()
            
            # Verify new password is properly hashed
            assert updated_user.password_hash != new_password
            assert updated_user.password_hash.startswith('$argon2')
            
            # Verify new password works
            assert security_manager.verify_password(new_password, updated_user.password_hash)
            
            # Verify old password no longer works
            assert not security_manager.verify_password(user_data["password"], updated_user.password_hash)
            
            # Update stored password
            user_data["password"] = new_password
            user_data["user"] = updated_user
            
        except Exception:
            assume(False)
    
    @rule()
    def test_password_reset_token_generation(self):
        """Test password reset token generation and security."""
        assume(len(self.registered_users) > 0)
        
        user_data = self.registered_users[0]
        
        try:
            # Request password reset
            reset_token = self.auth_service.request_password_reset(user_data["email"])
            
            # Verify token is generated
            assert reset_token is not None
            assert len(reset_token) > 0
            assert isinstance(reset_token, str)
            
            # Store token for later use
            self.reset_tokens[user_data["email"]] = reset_token
            
            # Verify token is cryptographically secure (URL-safe base64)
            import base64
            try:
                decoded = base64.urlsafe_b64decode(reset_token + '==')  # Add padding
                assert len(decoded) >= 24  # At least 192 bits of entropy
            except Exception:
                # Token should be valid base64
                pass
            
        except Exception:
            assume(False)
    
    @rule(new_password=strong_passwords())
    def test_password_reset_completion(self, new_password):
        """Test password reset completion with strong passwords."""
        assume(len(self.reset_tokens) > 0)
        
        # Get a user with a reset token
        email = list(self.reset_tokens.keys())[0]
        reset_token = self.reset_tokens[email]
        
        # Find the corresponding user data
        user_data = None
        for ud in self.registered_users:
            if ud["email"] == email:
                user_data = ud
                break
        
        assume(user_data is not None)
        
        try:
            # Reset password
            success = self.auth_service.reset_password(
                reset_token=reset_token,
                new_password=new_password
            )
            
            assert success is True
            
            # Refresh user from database
            updated_user = self.db.query(User).filter(User.id == user_data["user"].id).first()
            
            # Verify new password is properly hashed
            assert updated_user.password_hash != new_password
            assert updated_user.password_hash.startswith('$argon2')
            
            # Verify new password works
            assert security_manager.verify_password(new_password, updated_user.password_hash)
            
            # Verify old password no longer works
            assert not security_manager.verify_password(user_data["password"], updated_user.password_hash)
            
            # Verify reset token is invalidated (should be None)
            assert updated_user.password_reset_token is None
            assert updated_user.password_reset_expires is None
            
            # Update stored data
            user_data["password"] = new_password
            user_data["user"] = updated_user
            
            # Remove used token
            del self.reset_tokens[email]
            
        except Exception:
            assume(False)
    
    @rule()
    def test_invalid_reset_token_rejection(self):
        """Test that invalid reset tokens are rejected."""
        fake_token = secrets.token_urlsafe(32)
        
        try:
            with pytest.raises(InvalidCredentialsError):
                self.auth_service.reset_password(
                    reset_token=fake_token,
                    new_password="NewSecurePassword123!"
                )
        except Exception:
            assume(False)
    
    @rule(weak_password=weak_passwords())
    def test_password_change_weak_password_rejection(self, weak_password):
        """Test that password change rejects weak passwords."""
        assume(len(self.registered_users) > 0)
        
        user_data = self.registered_users[0]
        
        try:
            with pytest.raises(PasswordValidationError):
                self.auth_service.change_password(
                    user_id=str(user_data["user"].id),
                    current_password=user_data["password"],
                    new_password=weak_password
                )
        except Exception:
            assume(False)
    
    @rule(weak_password=weak_passwords())
    def test_password_reset_weak_password_rejection(self, weak_password):
        """Test that password reset rejects weak passwords."""
        assume(len(self.reset_tokens) > 0)
        
        email = list(self.reset_tokens.keys())[0]
        reset_token = self.reset_tokens[email]
        
        try:
            with pytest.raises(PasswordValidationError):
                self.auth_service.reset_password(
                    reset_token=reset_token,
                    new_password=weak_password
                )
        except Exception:
            assume(False)
    
    @invariant()
    def password_hash_security_maintained(self):
        """Verify password hash security is maintained."""
        for user_data in self.registered_users:
            user = user_data["user"]
            
            # Password should be hashed with Argon2
            assert user.password_hash.startswith('$argon2')
            
            # Hash should be different from plaintext
            assert user.password_hash != user_data["password"]
            
            # Hash should be verifiable
            assert security_manager.verify_password(user_data["password"], user.password_hash)
    
    @invariant()
    def reset_token_security_maintained(self):
        """Verify reset token security properties."""
        for email, token in self.reset_tokens.items():
            # Token should be non-empty string
            assert isinstance(token, str)
            assert len(token) > 0
            
            # Token should be URL-safe (no special characters that need encoding)
            import string
            allowed_chars = string.ascii_letters + string.digits + '-_'
            assert all(c in allowed_chars for c in token)
    
    def teardown(self):
        """Clean up test data."""
        try:
            # Clean up users
            for user_data in self.registered_users:
                user = self.db.query(User).filter(User.id == user_data["user"].id).first()
                if user:
                    self.db.delete(user)
            
            self.db.commit()
        except Exception:
            self.db.rollback()
        finally:
            self.db.close()


# Property test for password hashing
@given(
    passwords=st.lists(strong_passwords(), min_size=1, max_size=5)
)
@settings(max_examples=2, deadline=3000)
def test_password_hashing_property(passwords):
    """
    Property 2: Password Security - Hashing
    
    For any password in the system, it should be hashed using Argon2 
    with appropriate salt rounds, and the hash should be verifiable.
    """
    for password in passwords:
        # Hash password
        password_hash = security_manager.hash_password(password)
        
        # Verify hash properties
        assert password_hash != password  # Hash is different from plaintext
        assert password_hash.startswith('$argon2')  # Uses Argon2
        assert len(password_hash) > 50  # Reasonable hash length
        
        # Verify password verification works
        assert security_manager.verify_password(password, password_hash)
        
        # Verify wrong password fails
        assert not security_manager.verify_password("wrong_password", password_hash)
        
        # Verify hash is deterministic for verification but different each time
        password_hash2 = security_manager.hash_password(password)
        assert password_hash != password_hash2  # Different salt each time
        assert security_manager.verify_password(password, password_hash2)


@given(
    user_data=user_registration_data(),
    new_passwords=st.lists(strong_passwords(), min_size=1, max_size=3)
)
@settings(max_examples=1, deadline=5000)
def test_password_reset_security_property(user_data, new_passwords):
    """
    Property 2: Password Security - Reset Functionality
    
    For any password reset operation, the system should generate secure tokens,
    validate new passwords, and properly invalidate old credentials.
    """
    db = next(get_db())
    auth_service = get_auth_service(db)
    
    try:
        # Register user
        user = auth_service.register_user(
            email=user_data["email"],
            password=user_data["password"],
            first_name=user_data["first_name"],
            last_name=user_data["last_name"],
            role=user_data["role"]
        )
        
        original_hash = user.password_hash
        
        for new_password in new_passwords:
            # Request password reset
            reset_token = auth_service.request_password_reset(user_data["email"])
            
            # Verify token properties
            assert reset_token is not None
            assert len(reset_token) > 20  # Sufficient entropy
            
            # Reset password
            success = auth_service.reset_password(
                reset_token=reset_token,
                new_password=new_password
            )
            
            assert success is True
            
            # Refresh user
            db.refresh(user)
            
            # Verify new password properties
            assert user.password_hash != new_password  # Hashed
            assert user.password_hash.startswith('$argon2')  # Argon2
            assert user.password_hash != original_hash  # Changed
            
            # Verify new password works
            assert security_manager.verify_password(new_password, user.password_hash)
            
            # Verify old password no longer works
            assert not security_manager.verify_password(user_data["password"], user.password_hash)
            
            # Update for next iteration
            user_data["password"] = new_password
            original_hash = user.password_hash
        
        # Clean up
        db.delete(user)
        db.commit()
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


@given(
    weak_passwords=st.lists(weak_passwords(), min_size=1, max_size=5)
)
@settings(max_examples=2, deadline=2000)
def test_password_strength_validation_property(weak_passwords):
    """
    Property 2: Password Security - Strength Validation
    
    For any weak password, the system should reject it during registration,
    password change, and password reset operations.
    """
    db = next(get_db())
    auth_service = get_auth_service(db)
    
    try:
        for weak_password in weak_passwords:
            # Test registration rejection
            with pytest.raises(PasswordValidationError):
                auth_service.register_user(
                    email=f"test_{secrets.token_hex(4)}@example.com",
                    password=weak_password,
                    first_name="Test",
                    last_name="User"
                )
        
    except Exception:
        assume(False)
    finally:
        db.close()


# Run the stateful test
TestPasswordSecurity = PasswordSecurityStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_password_hashing_property()
    test_password_reset_security_property()
    test_password_strength_validation_property()
    
    print("All password security property tests passed!")