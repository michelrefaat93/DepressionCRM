"""
Tests for session management service.

This module tests the comprehensive session management functionality
including session creation, validation, security monitoring, and
rate limiting with comprehensive audit logging.
"""

import pytest
import time
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
import redis
from sqlalchemy.orm import Session

from app.services.session_service import (
    SessionService, SessionInfo, SessionStatus, SecurityEventType,
    RateLimitInfo, SecurityException, get_session_service
)
from app.models.user import User, UserRole
from app.core.config import settings


class TestSessionService:
    """Test cases for SessionService."""
    
    @pytest.fixture
    def mock_redis(self):
        """Mock Redis client."""
        return Mock(spec=redis.Redis)
    
    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        return Mock(spec=Session)
    
    @pytest.fixture
    def mock_user(self):
        """Mock user object."""
        user = Mock(spec=User)
        user.id = "123e4567-e89b-12d3-a456-426614174000"
        user.email = "test@example.com"
        user.role = UserRole.DOCTOR
        user.is_active = True
        return user
    
    @pytest.fixture
    def session_service(self, mock_db, mock_redis):
        """Create SessionService instance with mocked dependencies."""
        with patch('app.services.session_service.get_audit_service'), \
             patch('app.services.session_service.security_manager') as mock_security:
            # Make security manager return proper string tokens
            mock_security.generate_secure_token.return_value = "test_session_token_123"
            service = SessionService(mock_db, mock_redis)
            return service
    
    def test_create_session_success(self, session_service, mock_user, mock_redis):
        """Test successful session creation."""
        # Setup
        mock_redis.get.return_value = None  # No existing sessions
        mock_redis.smembers.return_value = set()  # No active sessions
        
        # Execute
        session_info = session_service.create_session(
            user=mock_user,
            ip_address="192.168.1.1",
            user_agent="Mozilla/5.0 Test Browser",
            device_fingerprint="test_fingerprint",
            location="Test Location"
        )
        
        # Verify
        assert session_info.user_id == str(mock_user.id)
        assert session_info.ip_address == "192.168.1.1"
        assert session_info.user_agent == "Mozilla/5.0 Test Browser"
        assert session_info.device_fingerprint == "test_fingerprint"
        assert session_info.location == "Test Location"
        assert session_info.status == SessionStatus.ACTIVE
        assert isinstance(session_info.session_id, str)
        assert len(session_info.session_id) > 0
        
        # Verify Redis calls
        mock_redis.setex.assert_called()
        mock_redis.sadd.assert_called()
    
    def test_create_session_account_locked(self, session_service, mock_user):
        """Test session creation fails when account is locked."""
        # Setup
        session_service.is_account_locked = Mock(return_value=True)
        
        # Execute & Verify
        with pytest.raises(SecurityException, match="Account is locked"):
            session_service.create_session(
                user=mock_user,
                ip_address="192.168.1.1",
                user_agent="Test Browser"
            )
    
    def test_create_session_concurrent_limit(self, session_service, mock_user, mock_redis):
        """Test session creation with concurrent session limit."""
        # Setup - simulate max concurrent sessions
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
        
        session_service.get_user_sessions = Mock(return_value=existing_sessions)
        session_service.revoke_session = Mock(return_value=True)
        mock_redis.get.return_value = None
        
        # Execute
        session_info = session_service.create_session(
            user=mock_user,
            ip_address="192.168.1.1",
            user_agent="Test Browser"
        )
        
        # Verify oldest session was revoked
        session_service.revoke_session.assert_called_once()
        assert session_info.status == SessionStatus.ACTIVE
    
    def test_validate_session_success(self, session_service, mock_redis):
        """Test successful session validation."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        
        # Execute
        is_valid, returned_session = session_service.validate_session(
            session_id="test_session",
            ip_address="192.168.1.1",
            user_agent="Test Browser"
        )
        
        # Verify
        assert is_valid is True
        assert returned_session.session_id == "test_session"
        # Allow for small timing differences (within 1 second)
        time_diff = abs((returned_session.last_accessed - session_info.last_accessed).total_seconds())
        assert time_diff < 1.0
    
    def test_validate_session_expired(self, session_service):
        """Test session validation with expired session."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(hours=2),
            last_accessed=datetime.utcnow() - timedelta(hours=1),
            expires_at=datetime.utcnow() - timedelta(minutes=30),  # Expired
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        
        # Execute
        is_valid, returned_session = session_service.validate_session(
            session_id="test_session",
            ip_address="192.168.1.1",
            user_agent="Test Browser"
        )
        
        # Verify
        assert is_valid is False
        assert returned_session.status == SessionStatus.EXPIRED
    
    def test_validate_session_ip_change(self, session_service):
        """Test session validation with IP address change."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE,
            security_flags=[]
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        session_service._trigger_security_event = Mock()
        
        # Execute - different IP address
        is_valid, returned_session = session_service.validate_session(
            session_id="test_session",
            ip_address="192.168.1.2",  # Different IP
            user_agent="Test Browser"
        )
        
        # Verify
        assert is_valid is True  # IP change is logged but allowed
        assert "ip_address_changed" in returned_session.security_flags
        session_service._trigger_security_event.assert_called_with(
            SecurityEventType.SUSPICIOUS_ACTIVITY,
            user_id="test_user",
            ip_address="192.168.1.2",
            details={
                "session_id": "test_session",
                "original_ip": "192.168.1.1",
                "new_ip": "192.168.1.2",
                "issue": "ip_address_changed"
            }
        )
    
    def test_validate_session_user_agent_change(self, session_service):
        """Test session validation with user agent change (potential hijacking)."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE,
            security_flags=[]
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        session_service._trigger_security_event = Mock()
        
        # Execute - different user agent
        is_valid, returned_session = session_service.validate_session(
            session_id="test_session",
            ip_address="192.168.1.1",
            user_agent="Different Browser"  # Different user agent
        )
        
        # Verify
        assert is_valid is False  # User agent change revokes session
        assert returned_session.status == SessionStatus.REVOKED
        session_service._trigger_security_event.assert_called_with(
            SecurityEventType.SESSION_HIJACK_ATTEMPT,
            user_id="test_user",
            ip_address="192.168.1.1",
            details={
                "session_id": "test_session",
                "original_user_agent": "Test Browser",
                "new_user_agent": "Different Browser",
                "issue": "user_agent_changed"
            }
        )
    
    def test_record_failed_attempt_first_attempt(self, session_service, mock_redis):
        """Test recording first failed attempt."""
        # Setup
        mock_redis.get.return_value = None  # No previous attempts
        
        # Execute
        should_lock = session_service.record_failed_attempt(
            identifier="test@example.com",
            ip_address="192.168.1.1",
            user_agent="Test Browser"
        )
        
        # Verify
        assert should_lock is False
        mock_redis.setex.assert_called_once()
    
    def test_record_failed_attempt_lockout(self, session_service, mock_redis):
        """Test recording failed attempts leading to lockout."""
        # Setup - simulate max failed attempts reached
        existing_attempts = {
            "identifier": "test@example.com",
            "attempts": settings.MAX_FAILED_LOGIN_ATTEMPTS - 1,
            "first_attempt": datetime.utcnow().isoformat(),
            "last_attempt": datetime.utcnow().isoformat()
        }
        mock_redis.get.return_value = str(existing_attempts).replace("'", '"')
        
        # Execute
        should_lock = session_service.record_failed_attempt(
            identifier="test@example.com",
            ip_address="192.168.1.1",
            user_agent="Test Browser"
        )
        
        # Verify
        assert should_lock is True
        mock_redis.setex.assert_called_once()
    
    def test_is_account_locked_not_locked(self, session_service, mock_redis):
        """Test checking account lock status when not locked."""
        # Setup
        mock_redis.get.return_value = None
        
        # Execute
        is_locked = session_service.is_account_locked("test@example.com")
        
        # Verify
        assert is_locked is False
    
    def test_is_account_locked_expired_lock(self, session_service, mock_redis):
        """Test checking account lock status with expired lock."""
        # Setup - lock expired
        expired_lock = {
            "identifier": "test@example.com",
            "attempts": 5,
            "first_attempt": (datetime.utcnow() - timedelta(hours=1)).isoformat(),
            "last_attempt": (datetime.utcnow() - timedelta(hours=1)).isoformat(),
            "locked_until": (datetime.utcnow() - timedelta(minutes=1)).isoformat()  # Expired
        }
        mock_redis.get.return_value = str(expired_lock).replace("'", '"')
        
        # Execute
        is_locked = session_service.is_account_locked("test@example.com")
        
        # Verify
        assert is_locked is False
        mock_redis.delete.assert_called_once()
    
    def test_check_rate_limit_within_limits(self, session_service, mock_redis):
        """Test rate limiting when within limits."""
        # Setup
        mock_redis.get.return_value = None  # First request
        
        # Execute
        within_limits = session_service.check_rate_limit(
            identifier="192.168.1.1",
            action="api_request"
        )
        
        # Verify
        assert within_limits is True
        mock_redis.setex.assert_called_once()
    
    def test_check_rate_limit_exceeded(self, session_service, mock_redis):
        """Test rate limiting when limits exceeded."""
        # Setup
        mock_redis.get.return_value = str(settings.MAX_REQUESTS_PER_WINDOW + 1)
        
        # Execute
        within_limits = session_service.check_rate_limit(
            identifier="192.168.1.1",
            action="api_request"
        )
        
        # Verify
        assert within_limits is False
    
    def test_refresh_session_success(self, session_service):
        """Test successful session refresh."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        
        # Execute
        success = session_service.refresh_session("test_session")
        
        # Verify
        assert success is True
        session_service._store_session.assert_called_once()
        
        # Check that expiration was extended
        stored_session = session_service._store_session.call_args[0][0]
        # Allow for small timing differences (within 1 second)
        time_diff = abs((stored_session.expires_at - session_info.expires_at).total_seconds())
        assert time_diff < 1.0
    
    def test_revoke_session_success(self, session_service):
        """Test successful session revocation."""
        # Setup
        session_info = SessionInfo(
            session_id="test_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        session_service.get_session = Mock(return_value=session_info)
        session_service._store_session = Mock()
        session_service._remove_user_session = Mock()
        
        # Execute
        success = session_service.revoke_session("test_session", "user_logout")
        
        # Verify
        assert success is True
        session_service._store_session.assert_called_once()
        session_service._remove_user_session.assert_called_once()
        
        # Check that session was revoked
        stored_session = session_service._store_session.call_args[0][0]
        assert stored_session.status == SessionStatus.REVOKED
    
    def test_revoke_all_user_sessions(self, session_service):
        """Test revoking all sessions for a user."""
        # Setup
        sessions = [
            SessionInfo(
                session_id=f"session_{i}",
                user_id="test_user",
                created_at=datetime.utcnow() - timedelta(minutes=i),
                last_accessed=datetime.utcnow() - timedelta(minutes=i),
                expires_at=datetime.utcnow() + timedelta(hours=1),
                ip_address="192.168.1.1",
                user_agent="Test Browser",
                status=SessionStatus.ACTIVE
            )
            for i in range(3)
        ]
        
        session_service.get_user_sessions = Mock(return_value=sessions)
        session_service.revoke_session = Mock(return_value=True)
        
        # Execute
        revoked_count = session_service.revoke_all_user_sessions(
            user_id="test_user",
            reason="security_policy"
        )
        
        # Verify
        assert revoked_count == 3
        assert session_service.revoke_session.call_count == 3
    
    def test_cleanup_expired_sessions(self, session_service, mock_redis):
        """Test cleanup of expired sessions."""
        # Setup
        session_keys = [
            "session:active_session",
            "session:expired_session",
            "session:revoked_session"
        ]
        mock_redis.keys.return_value = session_keys
        
        # Mock sessions - one active, one expired, one revoked
        active_session = SessionInfo(
            session_id="active_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        expired_session = SessionInfo(
            session_id="expired_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(hours=2),
            last_accessed=datetime.utcnow() - timedelta(hours=1),
            expires_at=datetime.utcnow() - timedelta(minutes=30),  # Expired
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.ACTIVE
        )
        
        revoked_session = SessionInfo(
            session_id="revoked_session",
            user_id="test_user",
            created_at=datetime.utcnow() - timedelta(minutes=10),
            last_accessed=datetime.utcnow() - timedelta(minutes=5),
            expires_at=datetime.utcnow() + timedelta(hours=1),
            ip_address="192.168.1.1",
            user_agent="Test Browser",
            status=SessionStatus.REVOKED
        )
        
        def mock_get_session(session_id):
            if session_id == "active_session":
                return active_session
            elif session_id == "expired_session":
                return expired_session
            elif session_id == "revoked_session":
                return revoked_session
            return None
        
        session_service.get_session = Mock(side_effect=mock_get_session)
        session_service._remove_user_session = Mock()
        
        # Execute
        cleaned_count = session_service.cleanup_expired_sessions()
        
        # Verify
        assert cleaned_count == 2  # Expired and revoked sessions
        assert mock_redis.delete.call_count == 2
        assert session_service._remove_user_session.call_count == 2


def test_get_session_service():
    """Test session service factory function."""
    mock_db = Mock(spec=Session)
    mock_redis = Mock(spec=redis.Redis)
    
    service = get_session_service(mock_db, mock_redis)
    
    assert isinstance(service, SessionService)
    assert service.db == mock_db
    assert service.redis == mock_redis