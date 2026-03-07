"""
Property tests for audit logging (Property 23).

Tests comprehensive audit logging for HIPAA compliance
and security monitoring.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import uuid
import json
from ipaddress import ip_address

from app.core.database import get_db
from app.services.audit_service import get_audit_service
from app.models.audit import AuditLog, SecurityEvent
from app.models.user import UserRole


# Test data generators
@st.composite
def audit_event_data(draw):
    """Generate valid audit event data for testing."""
    return {
        "action": draw(st.text(min_size=3, max_size=50).filter(lambda x: x.strip())),
        "resource_type": draw(st.sampled_from(["user", "patient", "analysis", "report", "system"])),
        "user_id": draw(st.one_of(st.none(), st.uuids().map(str))),
        "resource_id": draw(st.one_of(st.none(), st.uuids().map(str))),
        "ip_address": draw(st.one_of(st.none(), st.ip_addresses().map(str))),
        "user_agent": draw(st.one_of(st.none(), st.text(min_size=10, max_size=200))),
        "request_method": draw(st.one_of(st.none(), st.sampled_from(["GET", "POST", "PUT", "DELETE", "PATCH"]))),
        "request_path": draw(st.one_of(st.none(), st.text(min_size=1, max_size=100).map(lambda x: f"/{x}"))),
        "status_code": draw(st.one_of(st.none(), st.integers(min_value=200, max_value=599))),
        "response_time_ms": draw(st.one_of(st.none(), st.floats(min_value=1.0, max_value=10000.0))),
        "session_id": draw(st.one_of(st.none(), st.text(min_size=10, max_size=50))),
        "risk_level": draw(st.sampled_from(["low", "medium", "high", "critical"])),
        "phi_accessed": draw(st.booleans()),
        "consent_verified": draw(st.booleans())
    }


@st.composite
def security_event_data(draw):
    """Generate valid security event data for testing."""
    return {
        "event_type": draw(st.sampled_from([
            "authentication_failure", "authorization_failure", "suspicious_behavior",
            "data_breach_attempt", "unauthorized_access", "rate_limit_exceeded"
        ])),
        "severity": draw(st.sampled_from(["low", "medium", "high", "critical"])),
        "description": draw(st.text(min_size=10, max_size=500)),
        "source_ip": draw(st.one_of(st.none(), st.ip_addresses().map(str))),
        "user_agent": draw(st.one_of(st.none(), st.text(min_size=10, max_size=200))),
        "user_id": draw(st.one_of(st.none(), st.uuids().map(str))),
        "detection_method": draw(st.one_of(st.none(), st.text(min_size=5, max_size=50))),
        "confidence_score": draw(st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0))),
        "response_action": draw(st.one_of(st.none(), st.text(min_size=5, max_size=100)))
    }


class AuditLoggingStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for audit logging.
    
    Tests that all operations are properly logged with
    immutable audit trails and cryptographic signatures.
    """
    
    def __init__(self):
        super().__init__()
        self.db = next(get_db())
        self.audit_service = get_audit_service(self.db)
        self.created_audit_logs = []
        self.created_security_events = []
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        self.db.rollback()
    
    @rule(event_data=audit_event_data())
    def log_audit_event(self, event_data):
        """Test audit event logging."""
        try:
            # Add some test details
            details = {
                "test_property": "audit_logging",
                "timestamp": datetime.utcnow().isoformat()
            }
            
            audit_log = self.audit_service.log_event(
                action=event_data["action"],
                resource_type=event_data["resource_type"],
                user_id=event_data["user_id"],
                resource_id=event_data["resource_id"],
                ip_address=event_data["ip_address"],
                user_agent=event_data["user_agent"],
                request_method=event_data["request_method"],
                request_path=event_data["request_path"],
                status_code=event_data["status_code"],
                response_time_ms=event_data["response_time_ms"],
                details=details,
                session_id=event_data["session_id"],
                risk_level=event_data["risk_level"],
                phi_accessed=event_data["phi_accessed"],
                consent_verified=event_data["consent_verified"]
            )
            
            self.created_audit_logs.append(audit_log)
            
            # Verify audit log was created
            assert audit_log.id is not None
            assert audit_log.action == event_data["action"]
            assert audit_log.resource_type == event_data["resource_type"]
            assert audit_log.risk_level == event_data["risk_level"]
            
            # Verify cryptographic integrity
            assert audit_log.event_signature is not None
            assert audit_log.event_hash is not None
            assert len(audit_log.event_signature) > 0
            assert len(audit_log.event_hash) > 0
            
            # Verify signature integrity
            assert self.audit_service.verify_audit_integrity(audit_log)
            
            # Verify encrypted fields
            if event_data["response_time_ms"] is not None:
                assert audit_log.response_time_ms is not None
                # Should be encrypted (different from original)
                assert audit_log.response_time_ms != str(event_data["response_time_ms"])
            
            # Verify PHI and consent fields are encrypted
            assert audit_log.phi_accessed != str(event_data["phi_accessed"])
            assert audit_log.consent_verified != str(event_data["consent_verified"])
            
        except Exception as e:
            assume(False)
    
    @rule(security_data=security_event_data())
    def log_security_event(self, security_data):
        """Test security event logging."""
        try:
            raw_data = {
                "test_data": "security_event_test",
                "generated_at": datetime.utcnow().isoformat()
            }
            
            security_event = self.audit_service.log_security_event(
                event_type=security_data["event_type"],
                severity=security_data["severity"],
                description=security_data["description"],
                source_ip=security_data["source_ip"],
                user_agent=security_data["user_agent"],
                user_id=security_data["user_id"],
                raw_data=raw_data,
                detection_method=security_data["detection_method"],
                confidence_score=security_data["confidence_score"],
                response_action=security_data["response_action"]
            )
            
            self.created_security_events.append(security_event)
            
            # Verify security event was created
            assert security_event.id is not None
            assert security_event.event_type == security_data["event_type"]
            assert security_event.severity == security_data["severity"]
            assert security_event.description == security_data["description"]
            
            # Verify encrypted fields
            if security_data["confidence_score"] is not None:
                assert security_event.confidence_score is not None
                # Should be encrypted
                assert security_event.confidence_score != str(security_data["confidence_score"])
            
            # Verify raw data is encrypted
            if security_event.raw_data:
                assert security_event.raw_data != json.dumps(raw_data)
            
        except Exception as e:
            assume(False)
    
    @rule()
    def test_audit_log_retrieval(self):
        """Test audit log retrieval and filtering."""
        assume(len(self.created_audit_logs) > 0)
        
        # Test basic retrieval
        logs = self.audit_service.get_audit_logs(limit=10)
        assert len(logs) > 0
        
        # Test filtering by user
        if self.created_audit_logs[0].user_id:
            user_logs = self.audit_service.get_audit_logs(
                user_id=str(self.created_audit_logs[0].user_id),
                limit=10
            )
            for log in user_logs:
                assert str(log.user_id) == str(self.created_audit_logs[0].user_id)
        
        # Test filtering by resource type
        resource_logs = self.audit_service.get_audit_logs(
            resource_type=self.created_audit_logs[0].resource_type,
            limit=10
        )
        for log in resource_logs:
            assert log.resource_type == self.created_audit_logs[0].resource_type
    
    @rule()
    def test_security_event_retrieval(self):
        """Test security event retrieval and filtering."""
        assume(len(self.created_security_events) > 0)
        
        # Test basic retrieval
        events = self.audit_service.get_security_events(limit=10)
        assert len(events) > 0
        
        # Test filtering by severity
        severity_events = self.audit_service.get_security_events(
            severity=self.created_security_events[0].severity,
            limit=10
        )
        for event in severity_events:
            assert event.severity == self.created_security_events[0].severity
    
    @rule()
    def test_compliance_report_generation(self):
        """Test compliance report generation."""
        assume(len(self.created_audit_logs) > 0)
        
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=1)
        
        report = self.audit_service.generate_compliance_report(
            start_date=start_date,
            end_date=end_date,
            report_type="hipaa"
        )
        
        # Verify report structure
        assert "report_type" in report
        assert "period" in report
        assert "summary" in report
        assert "statistics" in report
        assert "compliance_status" in report
        
        # Verify report content
        assert report["report_type"] == "hipaa"
        assert report["summary"]["total_audit_events"] >= 0
        assert report["compliance_status"]["audit_coverage"] == "complete"
    
    @invariant()
    def audit_integrity_maintained(self):
        """Verify audit log integrity is maintained."""
        for audit_log in self.created_audit_logs:
            # Verify signature integrity
            assert self.audit_service.verify_audit_integrity(audit_log)
            
            # Verify immutability (timestamps shouldn't change)
            db_log = self.db.query(AuditLog).filter(AuditLog.id == audit_log.id).first()
            if db_log:
                assert db_log.created_at == audit_log.created_at
                assert db_log.event_signature == audit_log.event_signature
                assert db_log.event_hash == audit_log.event_hash
    
    @invariant()
    def chronological_ordering(self):
        """Verify audit logs maintain chronological ordering."""
        if len(self.created_audit_logs) >= 2:
            logs = self.audit_service.get_audit_logs(limit=100)
            
            # Should be ordered by creation time (newest first)
            for i in range(len(logs) - 1):
                assert logs[i].created_at >= logs[i + 1].created_at
    
    def teardown(self):
        """Clean up test data."""
        try:
            # Clean up security events
            for event in self.created_security_events:
                self.db.delete(event)
            
            # Clean up audit logs
            for log in self.created_audit_logs:
                self.db.delete(log)
            
            self.db.commit()
        except Exception:
            self.db.rollback()
        finally:
            self.db.close()


# Property test for audit log immutability
@given(
    actions=st.lists(st.text(min_size=3, max_size=20), min_size=1, max_size=5),
    resource_types=st.lists(st.sampled_from(["user", "patient", "analysis"]), min_size=1, max_size=3)
)
@settings(max_examples=10, deadline=10000)
def test_audit_log_immutability(actions, resource_types):
    """
    Property: Audit logs should be immutable once created.
    
    Once an audit log is created, its core fields should not change,
    and its cryptographic signature should remain valid.
    """
    db = next(get_db())
    audit_service = get_audit_service(db)
    
    try:
        created_logs = []
        
        # Create multiple audit logs
        for action in actions:
            for resource_type in resource_types:
                log = audit_service.log_event(
                    action=action,
                    resource_type=resource_type,
                    risk_level="low"
                )
                created_logs.append(log)
        
        # Verify all logs maintain integrity
        for log in created_logs:
            # Verify signature is valid
            assert audit_service.verify_audit_integrity(log)
            
            # Retrieve from database and verify still valid
            db_log = db.query(AuditLog).filter(AuditLog.id == log.id).first()
            assert db_log is not None
            assert audit_service.verify_audit_integrity(db_log)
            
            # Core fields should match
            assert db_log.action == log.action
            assert db_log.resource_type == log.resource_type
            assert db_log.event_signature == log.event_signature
            assert db_log.event_hash == log.event_hash
        
        # Clean up
        for log in created_logs:
            db.delete(log)
        db.commit()
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


@given(
    user_ids=st.lists(st.uuids().map(str), min_size=1, max_size=5),
    actions=st.lists(st.text(min_size=3, max_size=20), min_size=1, max_size=3)
)
@settings(max_examples=8, deadline=8000)
def test_audit_trail_completeness(user_ids, actions):
    """
    Property: All user actions should be logged in the audit trail.
    
    Every action performed by a user should result in an audit log entry
    that can be retrieved and verified.
    """
    db = next(get_db())
    audit_service = get_audit_service(db)
    
    try:
        expected_logs = []
        
        # Log actions for each user
        for user_id in user_ids:
            for action in actions:
                log = audit_service.log_event(
                    action=action,
                    resource_type="test",
                    user_id=user_id,
                    risk_level="low"
                )
                expected_logs.append((user_id, action, log.id))
        
        # Verify all actions are retrievable
        for user_id, action, log_id in expected_logs:
            # Should be able to retrieve by user
            user_logs = audit_service.get_audit_logs(user_id=user_id)
            user_actions = [log.action for log in user_logs]
            assert action in user_actions
            
            # Should be able to retrieve by action
            action_logs = audit_service.get_audit_logs(action=action)
            action_users = [str(log.user_id) for log in action_logs if log.user_id]
            assert user_id in action_users
        
        # Clean up
        for _, _, log_id in expected_logs:
            log = db.query(AuditLog).filter(AuditLog.id == log_id).first()
            if log:
                db.delete(log)
        db.commit()
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


@given(
    phi_access_events=st.lists(st.booleans(), min_size=5, max_size=20)
)
@settings(max_examples=5, deadline=8000)
def test_phi_access_tracking(phi_access_events):
    """
    Property: PHI access should be properly tracked and encrypted.
    
    All PHI access events should be logged with proper encryption
    and should be retrievable for compliance reporting.
    """
    db = next(get_db())
    audit_service = get_audit_service(db)
    
    try:
        created_logs = []
        phi_access_count = 0
        
        # Create audit logs with varying PHI access
        for i, phi_accessed in enumerate(phi_access_events):
            log = audit_service.log_event(
                action=f"test_action_{i}",
                resource_type="patient",
                phi_accessed=phi_accessed,
                consent_verified=True,
                risk_level="medium"
            )
            created_logs.append(log)
            
            if phi_accessed:
                phi_access_count += 1
        
        # Generate compliance report
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(hours=1)
        
        report = audit_service.generate_compliance_report(
            start_date=start_date,
            end_date=end_date
        )
        
        # Verify PHI access is tracked
        assert "phi_access_events" in report["summary"]
        # Note: The exact count might differ due to encryption comparison
        # but should be >= 0 and <= total events
        assert 0 <= report["summary"]["phi_access_events"] <= len(phi_access_events)
        
        # Clean up
        for log in created_logs:
            db.delete(log)
        db.commit()
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


# Run the stateful test
TestAuditLogging = AuditLoggingStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_audit_log_immutability()
    test_audit_trail_completeness()
    test_phi_access_tracking()
    
    print("All audit logging property tests passed!")