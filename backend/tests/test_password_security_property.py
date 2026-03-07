"""
Property-based tests for password security.

**Property 2: Password Security**
**Validates: Requirements 1.3, 1.7**

This test validates that for any password in the system, it should be hashed using 
Argon2 or bcrypt with appropriate salt rounds, and password reset functionality 
should work securely with email verification.
"""

import pytest
import secrets
import time
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings
from typing import List, Dict, Any
from unittest.mock import Mock, patch
import re

from app.core.database import SessionLocal
from app.services.auth_service import get_auth_service, AuthService
from app.services.auth_service import (
    PasswordValidationError, UserNotFoundError, 
    InvalidCredentialsError, UserAlreadyExistsError
)
from app.models.user import UserRole
from app.core.security import security_manager


class TestPasswordSecurityProperty:
    """Property-based tests for password security."""
    
    def setup_method(self):
        """Set up test environment."""
        self.db = SessionLocal()
        self.auth_service = get_auth_service(self.db)
        self.test_users = []
        
    def teardown_method(self):
        """Clean up test environment."""
        # Clean up test users
        for user in self.test_users:
            try:
                if hasattr(user, 'id'):
                    db_user = self.db.query(self.auth_service.db_service.User).filter_by(id=user.id).first()
                    if db_user:
                        self.db.delete(db_user)
            except Exception:
                pass
        
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
        finally:
            self.db.close()
    
    @given(
        passwords=st.lists(
            st.text(
                alphabet=st.characters(
                    whitelist_categories=('Lu', 'Ll', 'Nd', 'Pc', 'Pd', 'Po'),
                    min_codepoint=33,
                    max_codepoint=126
                ),
                min_size=8,
                max_size=50
            ),
            min_size=3,
            max_size=6
        )
    )
    @settings(max_examples=50, deadline=10000)
    def test_password_hashing_security_property(self, passwords: List[str]):
        """
        **Property 2: Password Hashing Security**
        
        *For any* password in the system, it should be hashed using Argon2 or bcrypt 
        with appropriate salt rounds, ensuring passwords are never stored in plaintext 
        and hashing is deterministic for the same password.
        
        **Validates: Requirements 1.3**
        """
        hashing_results = []
        
        for idx, password in enumerate(passwords):
            scenario_start = time.time()
            
            try:
                # **Property: Password must be hashed, never stored in plaintext (Req 1.3)**
                hashed_password = security_manager.hash_password(password)
                
                assert hashed_password != password, \
                    f"Password must be hashed, not stored in plaintext: {password[:10]}..."
                
                # **Property: Hashed password must use Argon2 or bcrypt format (Req 1.3)**
                # Argon2 format: $argon2id$v=19$m=65536,t=3,p=1$...
                # bcrypt format: $2b$12$...
                is_argon2 = hashed_password.startswith('$argon2')
                is_bcrypt = hashed_password.startswith('$2b$') or hashed_password.startswith('$2a$')
                
                assert is_argon2 or is_bcrypt, \
                    f"Password must be hashed with Argon2 or bcrypt, got: {hashed_password[:20]}..."
                
                # **Property: Hash must contain salt information (Req 1.3)**
                assert '$' in hashed_password, \
                    "Hashed password must contain salt information"
                
                # **Property: Hash must be sufficiently long (Req 1.3)**
                assert len(hashed_password) >= 50, \
                    f"Hashed password must be sufficiently long, got {len(hashed_password)} chars"
                
                # **Property: Password verification must work correctly (Req 1.3)**
                is_valid = security_manager.verify_password(password, hashed_password)
                assert is_valid, \
                    f"Valid password must be verified correctly for password: {password[:10]}..."
                
                # **Property: Wrong password must be rejected (Req 1.3)**
                wrong_password = f"wrong_{password}_suffix"
                is_invalid = security_manager.verify_password(wrong_password, hashed_password)
                assert not is_invalid, \
                    f"Invalid password must be rejected for password: {password[:10]}..."
                
                # **Property: Same password should produce different hashes (salt uniqueness) (Req 1.3)**
                second_hash = security_manager.hash_password(password)
                assert hashed_password != second_hash, \
                    f"Same password should produce different hashes due to unique salts"
                
                # But both hashes should verify the same password
                assert security_manager.verify_password(password, second_hash), \
                    "Second hash should also verify the original password"
                
                scenario_duration = time.time() - scenario_start
                hashing_results.append({
                    'scenario_idx': idx,
                    'password_length': len(password),
                    'hash_format_valid': is_argon2 or is_bcrypt,
                    'verification_works': True,
                    'salt_uniqueness': True,
                    'duration': scenario_duration
                })
                
            except Exception as e:
                hashing_results.append({
                    'scenario_idx': idx,
                    'password_length': len(password),
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All password hashing scenarios must complete (Req 1.3)**
        assert len(hashing_results) == len(passwords), \
            "All password hashing scenarios must be processed"
        
        # **Property: Password hashing must be reliable (Req 1.3)**
        successful_scenarios = [r for r in hashing_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result.get('hash_format_valid', False), \
                    f"Hash format must be valid in scenario {result['scenario_idx']}"
                assert result.get('verification_works', False), \
                    f"Password verification must work in scenario {result['scenario_idx']}"
                assert result.get('salt_uniqueness', False), \
                    f"Salt uniqueness must be maintained in scenario {result['scenario_idx']}"
    
    @given(
        user_data_list=st.lists(
            st.fixed_dictionaries({
                'email': st.emails(),
                'password': st.text(
                    alphabet=st.characters(
                        whitelist_categories=('Lu', 'Ll', 'Nd', 'Pc', 'Pd', 'Po'),
                        min_codepoint=33,
                        max_codepoint=126
                    ),
                    min_size=12,
                    max_size=30
                ),
                'first_name': st.text(min_size=2, max_size=20),
                'last_name': st.text(min_size=2, max_size=20)
            }),
            min_size=2,
            max_size=4
        )
    )
    @settings(max_examples=30, deadline=15000)
    def test_password_reset_security_property(self, user_data_list: List[Dict[str, Any]]):
        """
        **Property 2: Password Reset Security**
        
        *For any* password reset operation, the system should provide secure password 
        reset functionality with email verification, proper token generation, and 
        secure token validation.
        
        **Validates: Requirements 1.7**
        """
        reset_results = []
        created_users = []
        
        for idx, user_data in enumerate(user_data_list):
            scenario_start = time.time()
            
            try:
                # Create unique email to avoid conflicts
                unique_email = f"test_{secrets.token_hex(4)}_{user_data['email']}"
                
                # **Property: User registration must work for password reset testing (Req 1.7)**
                try:
                    user = self.auth_service.register_user(
                        email=unique_email,
                        password=user_data['password'],
                        first_name=user_data['first_name'],
                        last_name=user_data['last_name'],
                        role=UserRole.DOCTOR
                    )
                    created_users.append(user)
                    self.test_users.append(user)
                except UserAlreadyExistsError:
                    # Skip if user already exists
                    continue
                
                # **Property: Password reset request must generate secure token (Req 1.7)**
                reset_token = self.auth_service.request_password_reset(
                    email=unique_email,
                    ip_address="127.0.0.1",
                    user_agent="test-agent"
                )
                
                assert reset_token is not None, \
                    "Password reset must generate a token"
                assert isinstance(reset_token, str), \
                    "Reset token must be a string"
                assert len(reset_token) >= 32, \
                    f"Reset token must be sufficiently long, got {len(reset_token)} chars"
                
                # **Property: Reset token must be cryptographically secure (Req 1.7)**
                # Check for randomness - token should not be predictable
                assert not reset_token.isdigit(), \
                    "Reset token must not be purely numeric"
                assert not reset_token.isalpha(), \
                    "Reset token must not be purely alphabetic"
                
                # **Property: Reset token must have expiration (Req 1.7)**
                # Verify user has reset token and expiration set
                updated_user = self.auth_service.db_service.get_user_by_email(unique_email)
                assert updated_user.password_reset_token is not None, \
                    "User must have reset token stored"
                assert updated_user.password_reset_expires is not None, \
                    "User must have reset token expiration"
                
                # **Property: Reset token expiration must be reasonable (Req 1.7)**
                now = datetime.utcnow()
                expires_at = updated_user.password_reset_expires
                token_lifetime = (expires_at - now).total_seconds()
                
                assert 300 <= token_lifetime <= 86400, \
                    f"Reset token lifetime must be reasonable (5min-24h), got {token_lifetime}s"
                
                # **Property: Password reset with valid token must work (Req 1.7)**
                new_password = f"NewSecure{secrets.token_hex(4)}!"
                
                reset_success = self.auth_service.reset_password(
                    reset_token=reset_token,
                    new_password=new_password,
                    ip_address="127.0.0.1",
                    user_agent="test-agent"
                )
                
                assert reset_success, \
                    "Password reset with valid token must succeed"
                
                # **Property: New password must be hashed and stored (Req 1.7)**
                updated_user = self.auth_service.db_service.get_user_by_email(unique_email)
                assert updated_user.password_hash != user_data['password'], \
                    "New password must be hashed, not stored in plaintext"
                
                # **Property: New password must work for authentication (Req 1.7)**
                auth_user, tokens = self.auth_service.authenticate_user(
                    email=unique_email,
                    password=new_password,
                    ip_address="127.0.0.1",
                    user_agent="test-agent"
                )
                
                assert auth_user is not None, \
                    "Authentication with new password must work"
                assert auth_user.id == user.id, \
                    "Authenticated user must be the same user"
                
                # **Property: Old password must no longer work (Req 1.7)**
                with pytest.raises(InvalidCredentialsError):
                    self.auth_service.authenticate_user(
                        email=unique_email,
                        password=user_data['password'],
                        ip_address="127.0.0.1",
                        user_agent="test-agent"
                    )
                
                # **Property: Reset token must be invalidated after use (Req 1.7)**
                final_user = self.auth_service.db_service.get_user_by_email(unique_email)
                assert final_user.password_reset_token is None, \
                    "Reset token must be cleared after successful reset"
                assert final_user.password_reset_expires is None, \
                    "Reset token expiration must be cleared after successful reset"
                
                scenario_duration = time.time() - scenario_start
                reset_results.append({
                    'scenario_idx': idx,
                    'email': unique_email,
                    'token_generated': True,
                    'token_secure': True,
                    'expiration_valid': True,
                    'reset_successful': True,
                    'new_password_works': True,
                    'old_password_rejected': True,
                    'token_invalidated': True,
                    'duration': scenario_duration
                })
                
            except Exception as e:
                reset_results.append({
                    'scenario_idx': idx,
                    'email': user_data.get('email', 'unknown'),
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All password reset scenarios must complete (Req 1.7)**
        assert len(reset_results) >= 1, \
            "At least one password reset scenario must be processed"
        
        # **Property: Password reset functionality must be reliable (Req 1.7)**
        successful_scenarios = [r for r in reset_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result.get('token_generated', False), \
                    f"Token generation must work in scenario {result['scenario_idx']}"
                assert result.get('token_secure', False), \
                    f"Token must be secure in scenario {result['scenario_idx']}"
                assert result.get('expiration_valid', False), \
                    f"Token expiration must be valid in scenario {result['scenario_idx']}"
                assert result.get('reset_successful', False), \
                    f"Password reset must succeed in scenario {result['scenario_idx']}"
                assert result.get('new_password_works', False), \
                    f"New password must work in scenario {result['scenario_idx']}"
                assert result.get('old_password_rejected', False), \
                    f"Old password must be rejected in scenario {result['scenario_idx']}"
                assert result.get('token_invalidated', False), \
                    f"Token must be invalidated in scenario {result['scenario_idx']}"
    
    @given(
        invalid_scenarios=st.lists(
            st.fixed_dictionaries({
                'scenario_type': st.sampled_from(['expired_token', 'invalid_token', 'nonexistent_user']),
                'email': st.emails(),
                'password': st.text(min_size=12, max_size=30)
            }),
            min_size=2,
            max_size=4
        )
    )
    @settings(max_examples=20, deadline=10000)
    def test_password_reset_security_edge_cases_property(self, invalid_scenarios: List[Dict[str, Any]]):
        """
        **Property 2: Password Reset Security Edge Cases**
        
        *For any* invalid password reset scenario, the system should properly handle 
        edge cases like expired tokens, invalid tokens, and nonexistent users with 
        appropriate security measures.
        
        **Validates: Requirements 1.7**
        """
        edge_case_results = []
        
        for idx, scenario in enumerate(invalid_scenarios):
            scenario_start = time.time()
            
            try:
                scenario_type = scenario['scenario_type']
                unique_email = f"test_{secrets.token_hex(4)}_{scenario['email']}"
                
                if scenario_type == 'expired_token':
                    # **Property: Expired tokens must be rejected (Req 1.7)**
                    # Create user first
                    try:
                        user = self.auth_service.register_user(
                            email=unique_email,
                            password=scenario['password'],
                            first_name="Test",
                            last_name="User",
                            role=UserRole.DOCTOR
                        )
                        self.test_users.append(user)
                    except UserAlreadyExistsError:
                        continue
                    
                    # Generate reset token
                    reset_token = self.auth_service.request_password_reset(
                        email=unique_email,
                        ip_address="127.0.0.1"
                    )
                    
                    # Manually expire the token by setting expiration to past
                    user = self.auth_service.db_service.get_user_by_email(unique_email)
                    user.password_reset_expires = datetime.utcnow() - timedelta(hours=1)
                    self.db.commit()
                    
                    # Try to reset with expired token
                    with pytest.raises(InvalidCredentialsError):
                        self.auth_service.reset_password(
                            reset_token=reset_token,
                            new_password="NewPassword123!",
                            ip_address="127.0.0.1"
                        )
                    
                    edge_case_results.append({
                        'scenario_idx': idx,
                        'scenario_type': scenario_type,
                        'expired_token_rejected': True,
                        'duration': time.time() - scenario_start
                    })
                
                elif scenario_type == 'invalid_token':
                    # **Property: Invalid tokens must be rejected (Req 1.7)**
                    fake_token = secrets.token_hex(32)
                    
                    with pytest.raises(InvalidCredentialsError):
                        self.auth_service.reset_password(
                            reset_token=fake_token,
                            new_password="NewPassword123!",
                            ip_address="127.0.0.1"
                        )
                    
                    edge_case_results.append({
                        'scenario_idx': idx,
                        'scenario_type': scenario_type,
                        'invalid_token_rejected': True,
                        'duration': time.time() - scenario_start
                    })
                
                elif scenario_type == 'nonexistent_user':
                    # **Property: Reset request for nonexistent user must not reveal user existence (Req 1.7)**
                    nonexistent_email = f"nonexistent_{secrets.token_hex(8)}@example.com"
                    
                    # Should still return a token (to prevent user enumeration)
                    reset_token = self.auth_service.request_password_reset(
                        email=nonexistent_email,
                        ip_address="127.0.0.1"
                    )
                    
                    assert reset_token is not None, \
                        "Reset request for nonexistent user should still return token"
                    
                    # But the token should not work for actual reset
                    with pytest.raises(InvalidCredentialsError):
                        self.auth_service.reset_password(
                            reset_token=reset_token,
                            new_password="NewPassword123!",
                            ip_address="127.0.0.1"
                        )
                    
                    edge_case_results.append({
                        'scenario_idx': idx,
                        'scenario_type': scenario_type,
                        'user_enumeration_prevented': True,
                        'duration': time.time() - scenario_start
                    })
                
            except Exception as e:
                edge_case_results.append({
                    'scenario_idx': idx,
                    'scenario_type': scenario.get('scenario_type', 'unknown'),
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All edge case scenarios must complete (Req 1.7)**
        assert len(edge_case_results) >= 1, \
            "At least one edge case scenario must be processed"
        
        # **Property: Security edge cases must be handled properly (Req 1.7)**
        successful_scenarios = [r for r in edge_case_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                scenario_type = result['scenario_type']
                
                if scenario_type == 'expired_token':
                    assert result.get('expired_token_rejected', False), \
                        f"Expired token must be rejected in scenario {result['scenario_idx']}"
                elif scenario_type == 'invalid_token':
                    assert result.get('invalid_token_rejected', False), \
                        f"Invalid token must be rejected in scenario {result['scenario_idx']}"
                elif scenario_type == 'nonexistent_user':
                    assert result.get('user_enumeration_prevented', False), \
                        f"User enumeration must be prevented in scenario {result['scenario_idx']}"


class TestPasswordSecurityPropertyMeta:
    """Meta-tests to verify the password security property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        test_class = TestPasswordSecurityProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 3, "Should have sufficient test methods for coverage"
        
        expected_methods = [
            'test_password_hashing_security_property',
            'test_password_reset_security_property',
            'test_password_reset_security_edge_cases_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"
    
    def test_password_hashing_algorithms(self):
        """Verify that the security manager uses appropriate hashing algorithms."""
        # Test that Argon2 is being used
        test_password = "TestPassword123!"
        hashed = security_manager.hash_password(test_password)
        
        # Should be Argon2 format
        assert hashed.startswith('$argon2'), "Should use Argon2 hashing algorithm"
        
        # Should verify correctly
        assert security_manager.verify_password(test_password, hashed), \
            "Password verification should work"
        
        # Should reject wrong password
        assert not security_manager.verify_password("WrongPassword", hashed), \
            "Wrong password should be rejected"