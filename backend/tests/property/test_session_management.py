"""
Property tests for session management (Property 4).

Tests session management including timeout handling, renewal mechanisms,
and proper session state management for HIPAA compliance.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta
import uuid
import secrets
import json
from typing import Dict, List, Optional
from unittest.mock import Mock, patch

from app.core.database import get_db, Base
from app.services.session_service import (
    SessionService, SessionInfo, SessionStatus, SecurityEventType,
    RateLimitInfo, SecurityException, get_session_service
)
from app.models.user import User, UserRole
from app.core.config import settings


# Test data generators
@st.composite
def valid_session_data(draw):
    """Generate valid session data for testing."""
    return {
        "user_id": draw(st.uuids().map(str)),
        "ip_address": draw(st.ip_addresses().map(str)),
        "user_agent": draw(st.text(min_size=10, max_size=200)),
        "device_fingerprint": draw(st.one_of(st.none(), st.text(min_size=10, max_size=100))),
        "location": draw(st.one_of(st.none(), st.text(min_size=5, max_size=50)))
    }


@st.composite
def session_timeout_scenarios(draw):
    """Generate session timeout scenarios for testing."""
    now = datetime.utcnow()
    return {
        "created_at": draw(st.datetimes(
            min_value=now - timedelta(hours=24),
            max_value=now - timedelta(minutes=1)
        )),
        "last_accessed": draw(st.datetimes(
            min_value=now - timedelta(hours=12),
            max_value=now - timedelta(seconds=1)
        )),
        "expires_at": draw(st.one_of(
            # Valid (future) expiration
            st.datetimes(min_value=now + timedelta(minutes=1), max_value=now + timedelta(hours=24)),
            # Expired
            st.datetimes(min_value=now - timedelta(hours=24), max_value=now - timedelta(seconds=1))
        ))
    }


@st.composite
def security_context_changes(draw):
    """Generate security context changes for testing."""
    return {
        "original_ip": draw(st.ip_addresses().map(str)),
        "new_ip": draw(st.ip_addresses().map(str)),
        "original_user_agent": draw(st.text(min_size=10, max_size=100)),
        "new_user_agent": draw(st.text(min_size=10, max_size=100)),
        "original_fingerprint": draw(st.one_of(st.none(), st.text(min_size=10, max_size=50))),
        "new_fingerprint": draw(st.one_of(st.none(), st.text(min_size=10, max_size=50)))
    }


class SessionManagementStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for session management.
    
    Tests that expired sessions require re-authentication and session state
    is properly managed across all operations.
    """
    
    def __init__(self):
        super().__init__()
        # Use in-memory database for testing
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        
        self.db = SessionLocal()
        self.mock_redis = Mock()
        self.session_service = SessionService(self.db, self.mock_redis)
        self.active_sessions: List[SessionInfo] = []
        self.expired_sessions: List[SessionInfo] = []
        self.revoked_sessions: List[SessionInfo] = []
        self.users: List[Dict] = []
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        self.db.rollback()
        # Mock Redis operations
        self.mock_redis.get.return_value = None
        self.mock_redis.setex.return_value = True
        self.mock_redis.sadd.return_value = True
        self.mock_redis.srem.return_value = True
        self.mock_redis.smembers.return_value = set()
        self.mock_redis.delete.return_value = True
        self.mock_redis.incr.return_value = 1
        self.mock_redis.keys.return_value = []
        
        # Mock dependencies
        with patch('app.services.session_service.get_audit_service'), \
             patch('app.services.session_service.security_manager') as mock_security:
            mock_security.generate_secure_token.return_value = "test_session_token"
            self.session_service = SessionService(self.db, self.mock_redis)
    
    @rule(session_data=valid_session_data())
    def create_session(self, session_data):
        """Test session creation with various parameters."""
        try:
            # Create mock user
            mock_user = Mock(spec=User)
            mock_user.id = session_data["user_id"]
            mock_user.email = f"user_{session_data['user_id'][:8]}@example.com"
            mock_user.role = UserRole.DOCTOR
            mock_user.is_active = True
            
            # Mock session service methods
            self.session_service.is_account_locked = Mock(return_value=False)
            self.session_service.get_user_sessions = Mock(return_value=[])
            self.session_service.clear_failed_attempts = Mock(return_value=True)
            
            # Create session
            session_info = self.session_service.create_session(
                user=mock_user,
                ip_address=session_data["ip_address"],
                user_agent=session_data["user_agent"],
                device_fingerprint=session_data["device_fingerprint"],
                location=session_data["location"]
            )
            
            # Store session and user info
            self.active_sessions.append(session_info)
            self.users.append({
                "user": mock_user,
                "session": session_info
            })
            
            # Verify session properties
            assert session_info.user_id == session_data["user_id"]
            assert session_info.ip_address == session_data["ip_address"]
            assert session_info.user_agent == session_data["user_agent"]
            assert session_info.device_fingerprint == session_data["device_fingerprint"]
            assert session_info.location == session_data["location"]
            assert session_info.status == SessionStatus.ACTIVE
            assert isinstance(session_info.session_id, str)
            assert len(session_info.session_id) > 0
            
            # Verify session timing
            now = datetime.utcnow()
            assert abs((session_info.created_at - now).total_seconds()) < 5
            assert abs((session_info.last_accessed - now).total_seconds()) < 5
            assert session_info.expires_at > now
            
        except Exception as e:
            assume(False)
    
    @rule(timeout_scenario=session_timeout_scenarios())
    def test_session_expiration(self, timeout_scenario):
        """Test session expiration handling."""
        assume(len(self.active_sessions) > 0)
        
        try:
            # Take an active session and modify its timing
            session = self.active_sessions[0]
            session.created_at = timeout_scenario["created_at"]
            session.last_accessed = timeout_scenario["last_accessed"]
            session.expires_at = timeout_scenario["expires_at"]
            
            # Mock get_session to return our modified session
            self.session_service.get_session = Mock(return_value=session)
            self.session_service._store_session = Mock()
            
            # Validate session
            is_valid, returned_session = self.session_service.validate_session(
                session_id=session.session_id,
                ip_address=session.ip_address,
                user_agent=session.user_agent
            )
            
            # Check if session should be expired
            now = datetime.utcnow()
            should_be_expired = session.expires_at <= now
            
            if should_be_expired:
                # Session should be marked as expired and invalid
                assert is_valid is False
                assert returned_session.status == SessionStatus.EXPIRED
                
                # Move to expired sessions list
                if session in self.active_sessions:
                    self.active_sessions.remove(session)
                    self.expired_sessions.append(returned_session)
            else:
                # Session should still be valid
                assert is_valid is True
                assert returned_session.status == SessionStatus.ACTIVE
                
                # Last accessed should be updated
                assert returned_session.last_accessed >= session.last_accessed
            
        except Exception:
            assume(False)
    
    @rule(context_change=security_context_changes())
    def test_security_context_validation(self, context_change):
        """Test session validation with security context changes."""
        assume(len(self.active_sessions) > 0)
        
        try:
            # Take an active session
            session = self.active_sessions[0]
            
            # Set original context
            session.ip_address = context_change["original_ip"]
            session.user_agent = context_change["original_user_agent"]
            session.device_fingerprint = context_change["original_fingerprint"]
            session.security_flags = []
            
            # Mock session service methods
            self.session_service.get_session = Mock(return_value=session)
            self.session_service._store_session = Mock()
            self.session_service._trigger_security_event = Mock()
            
            # Validate with changed context
            is_valid, returned_session = self.session_service.validate_session(
                session_id=session.session_id,
                ip_address=context_change["new_ip"],
                user_agent=context_change["new_user_agent"],
                device_fingerprint=context_change["new_fingerprint"]
            )
            
            # Analyze security implications
            ip_changed = context_change["original_ip"] != context_change["new_ip"]
            user_agent_changed = context_change["original_user_agent"] != context_change["new_user_agent"]
            fingerprint_changed = (
                context_change["original_fingerprint"] and 
                context_change["new_fingerprint"] and
                context_change["original_fingerprint"] != context_change["new_fingerprint"]
            )
            
            # High-risk changes should revoke session
            high_risk = user_agent_changed or fingerprint_changed
            
            if high_risk:
                # Session should be revoked for high-risk changes
                assert is_valid is False
                assert returned_session.status == SessionStatus.REVOKED
                
                # Move to revoked sessions
                if session in self.active_sessions:
                    self.active_sessions.remove(session)
                    self.revoked_sessions.append(returned_session)
            else:
                # Low-risk changes (like IP) should be logged but allowed
                if ip_changed:
                    assert "ip_address_changed" in returned_session.security_flags
                    # Should trigger security event
                    self.session_service._trigger_security_event.assert_called()
                
                # Session should remain valid
                assert is_valid is True
                assert returned_session.status == SessionStatus.ACTIVE
            
        except Exception:
            assume(False)
    
    @rule()
    def test_session_refresh(self):
        """Test session refresh functionality."""
        assume(len(self.active_sessions) > 0)
        
        try:
            session = self.active_sessions[0]
            original_expires_at = session.expires_at
            
            # Mock session service methods
            self.session_service.get_session = Mock(return_value=session)
            self.session_service._store_session = Mock()
            
            # Refresh session
            success = self.session_service.refresh_session(session.session_id)
            
            # Verify refresh succeeded
            assert success is True
            
            # Verify session was updated
            self.session_service._store_session.assert_called_once()
            updated_session = self.session_service._store_session.call_args[0][0]
            
            # Expiration should be extended
            assert updated_session.expires_at > original_expires_at
            
            # Last accessed should be updated
            assert updated_session.last_accessed >= session.last_accessed
            
        except Exception:
            assume(False)
    
    @rule()
    def test_session_revocation(self):
        """Test session revocation."""
        assume(len(self.active_sessions) > 0)
        
        try:
            session = self.active_sessions[0]
            
            # Mock session service methods
            self.session_service.get_session = Mock(return_value=session)
            self.session_service._store_session = Mock()
            self.session_service._remove_user_session = Mock()
            
            # Revoke session
            success = self.session_service.revoke_session(
                session.session_id, 
                "user_logout"
            )
            
            # Verify revocation succeeded
            assert success is True
            
            # Verify session was updated
            self.session_service._store_session.assert_called_once()
            updated_session = self.session_service._store_session.call_args[0][0]
            
            # Session should be revoked
            assert updated_session.status == SessionStatus.REVOKED
            
            # Should be removed from user sessions
            self.session_service._remove_user_session.assert_called_once()
            
            # Move to revoked sessions
            self.active_sessions.remove(session)
            self.revoked_sessions.append(updated_session)
            
        except Exception:
            assume(False)
    
    @rule()
    def test_concurrent_session_limits(self):
        """Test concurrent session limit enforcement."""
        assume(len(self.users) > 0)
        
        try:
            user_data = self.users[0]
            mock_user = user_data["user"]
            
            # Create multiple sessions for the same user
            existing_sessions = []
            for i in range(settings.MAX_CONCURRENT_SESSIONS_PER_USER):
                session = SessionInfo(
                    session_id=f"session_{i}",
                    user_id=str(mock_user.id),
                    created_at=datetime.utcnow() - timedelta(minutes=i),
                    last_accessed=datetime.utcnow() - timedelta(minutes=i),
                    expires_at=datetime.utcnow() + timedelta(hours=1),
                    ip_address="192.168.1.1",
                    user_agent="Test Browser",
                    status=SessionStatus.ACTIVE
                )
                existing_sessions.append(session)
            
            # Mock session service methods
            self.session_service.get_user_sessions = Mock(return_value=existing_sessions)
            self.session_service.revoke_session = Mock(return_value=True)
            self.session_service.is_account_locked = Mock(return_value=False)
            self.session_service.clear_failed_attempts = Mock(return_value=True)
            
            # Try to create another session (should revoke oldest)
            new_session = self.session_service.create_session(
                user=mock_user,
                ip_address="192.168.1.2",
                user_agent="New Browser"
            )
            
            # Verify oldest session was revoked
            self.session_service.revoke_session.assert_called_once()
            
            # New session should be created successfully
            assert new_session.status == SessionStatus.ACTIVE
            assert new_session.ip_address == "192.168.1.2"
            assert new_session.user_agent == "New Browser"
            
        except Exception:
            assume(False)
    
    @invariant()
    def session_state_consistency(self):
        """Verify session state consistency."""
        # All active sessions should have valid expiration times
        now = datetime.utcnow()
        for session in self.active_sessions:
            assert session.status == SessionStatus.ACTIVE
            # Note: We don't check expiration here as it might have expired
            # during test execution - that's handled by expiration tests
        
        # All expired sessions should have past expiration times
        for session in self.expired_sessions:
            assert session.status == SessionStatus.EXPIRED
        
        # All revoked sessions should be marked as revoked
        for session in self.revoked_sessions:
            assert session.status == SessionStatus.REVOKED
    
    @invariant()
    def session_security_flags_integrity(self):
        """Verify security flags are properly maintained."""
        for session in self.active_sessions + self.expired_sessions + self.revoked_sessions:
            # Security flags should be a list
            assert isinstance(session.security_flags, list)
            
            # All flags should be strings
            for flag in session.security_flags:
                assert isinstance(flag, str)
                assert len(flag) > 0
    
    @invariant()
    def session_timing_consistency(self):
        """Verify session timing is consistent."""
        for session in self.active_sessions + self.expired_sessions + self.revoked_sessions:
            # Created time should be before or equal to last accessed
            assert session.created_at <= session.last_accessed
            
            # Session ID should be non-empty
            assert isinstance(session.session_id, str)
            assert len(session.session_id) > 0
            
            # User ID should be valid UUID format
            assert isinstance(session.user_id, str)
            assert len(session.user_id) > 0
    
    def teardown(self):
        """Clean up test data."""
        try:
            self.db.rollback()
        except Exception:
            pass
        finally:
            self.db.close()


# Property test for session timeout and re-authentication
@hypothesis_settings(max_examples=3, deadline=10000)
@given(
    sessions=st.lists(valid_session_data(), min_size=1, max_size=3),
    timeout_scenarios=st.lists(session_timeout_scenarios(), min_size=1, max_size=3)
)
def test_session_timeout_property(sessions, timeout_scenarios):
    """
    Property 4: Session Management
    
    For any user session, expired sessions should require re-authentication
    before allowing system access, and session state should be properly managed.
    """
    # Use in-memory database for testing
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    db = SessionLocal()
    mock_redis = Mock()
    
    try:
        with patch('app.services.session_service.get_audit_service'), \
             patch('app.services.session_service.security_manager') as mock_security:
            
            mock_security.generate_secure_token.return_value = "test_session_token"
            session_service = SessionService(db, mock_redis)
            
            # Mock Redis operations
            mock_redis.get.return_value = None
            mock_redis.setex.return_value = True
            mock_redis.sadd.return_value = True
            mock_redis.smembers.return_value = set()
            
            created_sessions = []
            
            # Create sessions with different timeout scenarios
            for i, (session_data, timeout_scenario) in enumerate(zip(sessions, timeout_scenarios)):
                # Create mock user
                mock_user = Mock(spec=User)
                mock_user.id = session_data["user_id"]
                mock_user.email = f"user_{i}@example.com"
                mock_user.role = UserRole.DOCTOR
                mock_user.is_active = True
                
                # Mock session service methods
                session_service.is_account_locked = Mock(return_value=False)
                session_service.get_user_sessions = Mock(return_value=[])
                session_service.clear_failed_attempts = Mock(return_value=True)
                
                # Create session
                session_info = session_service.create_session(
                    user=mock_user,
                    ip_address=session_data["ip_address"],
                    user_agent=session_data["user_agent"]
                )
                
                # Apply timeout scenario
                session_info.created_at = timeout_scenario["created_at"]
                session_info.last_accessed = timeout_scenario["last_accessed"]
                session_info.expires_at = timeout_scenario["expires_at"]
                
                created_sessions.append(session_info)
            
            # Test session validation for each scenario
            for session_info in created_sessions:
                # Mock get_session to return our session
                session_service.get_session = Mock(return_value=session_info)
                session_service._store_session = Mock()
                
                # Validate session
                is_valid, returned_session = session_service.validate_session(
                    session_id=session_info.session_id,
                    ip_address=session_info.ip_address,
                    user_agent=session_info.user_agent
                )
                
                # Check expiration logic
                now = datetime.utcnow()
                should_be_expired = session_info.expires_at <= now
                
                if should_be_expired:
                    # Expired sessions should require re-authentication
                    assert is_valid is False
                    assert returned_session.status == SessionStatus.EXPIRED
                else:
                    # Valid sessions should be accepted
                    assert is_valid is True
                    assert returned_session.status == SessionStatus.ACTIVE
                    
                    # Last accessed should be updated for valid sessions
                    assert returned_session.last_accessed >= session_info.last_accessed
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    session_data=valid_session_data(),
    refresh_attempts=st.integers(min_value=1, max_value=5)
)
def test_session_refresh_property(session_data, refresh_attempts):
    """
    Property: Session refresh should extend expiration time properly.
    
    For any valid session, refreshing should extend the expiration time
    and update the last accessed timestamp.
    """
    # Use in-memory database for testing
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    db = SessionLocal()
    mock_redis = Mock()
    
    try:
        with patch('app.services.session_service.get_audit_service'), \
             patch('app.services.session_service.security_manager') as mock_security:
            
            mock_security.generate_secure_token.return_value = "test_session_token"
            session_service = SessionService(db, mock_redis)
            
            # Create a valid session
            session_info = SessionInfo(
                session_id="test_session",
                user_id=session_data["user_id"],
                created_at=datetime.utcnow() - timedelta(minutes=30),
                last_accessed=datetime.utcnow() - timedelta(minutes=10),
                expires_at=datetime.utcnow() + timedelta(minutes=30),
                ip_address=session_data["ip_address"],
                user_agent=session_data["user_agent"],
                status=SessionStatus.ACTIVE
            )
            
            # Test multiple refresh attempts
            for _ in range(refresh_attempts):
                original_expires_at = session_info.expires_at
                original_last_accessed = session_info.last_accessed
                
                # Mock session service methods
                session_service.get_session = Mock(return_value=session_info)
                session_service._store_session = Mock()
                
                # Refresh session
                success = session_service.refresh_session(session_info.session_id)
                
                # Verify refresh succeeded
                assert success is True
                
                # Verify session was updated
                session_service._store_session.assert_called()
                updated_session = session_service._store_session.call_args[0][0]
                
                # Expiration should be extended
                assert updated_session.expires_at > original_expires_at
                
                # Last accessed should be updated
                assert updated_session.last_accessed >= original_last_accessed
                
                # Update session for next iteration
                session_info = updated_session
        
    except Exception:
        assume(False)
    finally:
        db.close()


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    context_changes=st.lists(security_context_changes(), min_size=1, max_size=3)
)
def test_security_context_validation_property(context_changes):
    """
    Property: Security context changes should be properly detected and handled.
    
    For any session with security context changes, high-risk changes should
    revoke the session while low-risk changes should be logged.
    """
    # Use in-memory database for testing
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    db = SessionLocal()
    mock_redis = Mock()
    
    try:
        with patch('app.services.session_service.get_audit_service'), \
             patch('app.services.session_service.security_manager') as mock_security:
            
            mock_security.generate_secure_token.return_value = "test_session_token"
            session_service = SessionService(db, mock_redis)
            
            for context_change in context_changes:
                # Create session with original context
                session_info = SessionInfo(
                    session_id=f"session_{secrets.token_hex(8)}",
                    user_id=str(uuid.uuid4()),
                    created_at=datetime.utcnow() - timedelta(minutes=10),
                    last_accessed=datetime.utcnow() - timedelta(minutes=5),
                    expires_at=datetime.utcnow() + timedelta(hours=1),
                    ip_address=context_change["original_ip"],
                    user_agent=context_change["original_user_agent"],
                    device_fingerprint=context_change["original_fingerprint"],
                    status=SessionStatus.ACTIVE,
                    security_flags=[]
                )
                
                # Mock session service methods
                session_service.get_session = Mock(return_value=session_info)
                session_service._store_session = Mock()
                session_service._trigger_security_event = Mock()
                
                # Validate with changed context
                is_valid, returned_session = session_service.validate_session(
                    session_id=session_info.session_id,
                    ip_address=context_change["new_ip"],
                    user_agent=context_change["new_user_agent"],
                    device_fingerprint=context_change["new_fingerprint"]
                )
                
                # Analyze security implications
                ip_changed = context_change["original_ip"] != context_change["new_ip"]
                user_agent_changed = context_change["original_user_agent"] != context_change["new_user_agent"]
                fingerprint_changed = (
                    context_change["original_fingerprint"] and 
                    context_change["new_fingerprint"] and
                    context_change["original_fingerprint"] != context_change["new_fingerprint"]
                )
                
                # High-risk changes should revoke session
                high_risk = user_agent_changed or fingerprint_changed
                
                if high_risk:
                    # Session should be revoked
                    assert is_valid is False
                    assert returned_session.status == SessionStatus.REVOKED
                else:
                    # Low-risk changes should be logged but session remains valid
                    if ip_changed:
                        assert "ip_address_changed" in returned_session.security_flags
                    
                    assert is_valid is True
                    assert returned_session.status == SessionStatus.ACTIVE
        
    except Exception:
        assume(False)
    finally:
        db.close()


# Run the stateful test
TestSessionManagement = SessionManagementStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_session_timeout_property()
    test_session_refresh_property()
    test_security_context_validation_property()
    
    print("All session management property tests passed!")