"""
Unit tests for RBAC service without database dependencies.

Tests the core RBAC logic including permission checking,
role-based access control, and business rules.
"""

import os
import pytest
from unittest.mock import Mock, MagicMock
import uuid

# Set test environment variables before importing app modules
os.environ["DATABASE_URL"] = "sqlite:///./test_rbac.db"
os.environ["SECRET_KEY"] = "test_secret_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENCRYPTION_KEY"] = "test_encryption_key_must_be_at_least_32_characters_long_for_testing"

from app.models.user import UserRole
from app.services.rbac_service import RBACService, Permission, ResourceType, AccessContext


class MockUser:
    """Mock user for testing."""
    def __init__(self, user_id: str, role: UserRole, is_active: bool = True):
        self.id = user_id
        self.role = role
        self.is_active = is_active


@pytest.fixture
def mock_db():
    """Mock database session."""
    return Mock()


@pytest.fixture
def rbac_service(mock_db):
    """Create RBAC service with mocked dependencies."""
    service = RBACService(mock_db)
    # Mock the audit service
    service.audit = Mock()
    return service


@pytest.fixture
def admin_user():
    """Create admin user for testing."""
    return MockUser(str(uuid.uuid4()), UserRole.ADMIN)


@pytest.fixture
def doctor_user():
    """Create doctor user for testing."""
    return MockUser(str(uuid.uuid4()), UserRole.DOCTOR)


@pytest.fixture
def researcher_user():
    """Create researcher user for testing."""
    return MockUser(str(uuid.uuid4()), UserRole.RESEARCHER)


def test_admin_has_all_permissions(rbac_service, admin_user):
    """Test that admin users have all permissions."""
    # Test user management permissions
    assert rbac_service.check_permission(
        admin_user, Permission.CREATE_USER, ResourceType.USER
    )
    assert rbac_service.check_permission(
        admin_user, Permission.DELETE_USER, ResourceType.USER
    )
    
    # Test patient management permissions
    assert rbac_service.check_permission(
        admin_user, Permission.CREATE_PATIENT, ResourceType.PATIENT
    )
    assert rbac_service.check_permission(
        admin_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )
    
    # Test system administration permissions
    assert rbac_service.check_permission(
        admin_user, Permission.READ_AUDIT_LOGS, ResourceType.SYSTEM
    )
    assert rbac_service.check_permission(
        admin_user, Permission.MANAGE_SYSTEM_CONFIG, ResourceType.SYSTEM
    )


def test_doctor_has_clinical_permissions(rbac_service, doctor_user):
    """Test that doctor users have appropriate clinical permissions."""
    # Should have patient management permissions
    assert rbac_service.check_permission(
        doctor_user, Permission.CREATE_PATIENT, ResourceType.PATIENT
    )
    assert rbac_service.check_permission(
        doctor_user, Permission.READ_PATIENT, ResourceType.PATIENT
    )
    assert rbac_service.check_permission(
        doctor_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )
    
    # Should have analysis permissions
    assert rbac_service.check_permission(
        doctor_user, Permission.CREATE_TEXT_ANALYSIS, ResourceType.TEXT_ANALYSIS
    )
    assert rbac_service.check_permission(
        doctor_user, Permission.CREATE_VOICE_ANALYSIS, ResourceType.VOICE_ANALYSIS
    )
    
    # Should NOT have user management permissions
    assert not rbac_service.check_permission(
        doctor_user, Permission.CREATE_USER, ResourceType.USER
    )
    assert not rbac_service.check_permission(
        doctor_user, Permission.DELETE_USER, ResourceType.USER
    )
    
    # Should NOT have system administration permissions
    assert not rbac_service.check_permission(
        doctor_user, Permission.MANAGE_SYSTEM_CONFIG, ResourceType.SYSTEM
    )


def test_researcher_has_limited_permissions(rbac_service, researcher_user):
    """Test that researcher users have limited, research-focused permissions."""
    # Should have read-only patient access (no PHI)
    assert rbac_service.check_permission(
        researcher_user, Permission.READ_PATIENT, ResourceType.PATIENT
    )
    assert not rbac_service.check_permission(
        researcher_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )
    
    # Should have read-only analysis access
    assert rbac_service.check_permission(
        researcher_user, Permission.READ_TEXT_ANALYSIS, ResourceType.TEXT_ANALYSIS
    )
    assert rbac_service.check_permission(
        researcher_user, Permission.READ_VOICE_ANALYSIS, ResourceType.VOICE_ANALYSIS
    )
    
    # Should NOT have create/update permissions for patients
    assert not rbac_service.check_permission(
        researcher_user, Permission.CREATE_PATIENT, ResourceType.PATIENT
    )
    assert not rbac_service.check_permission(
        researcher_user, Permission.UPDATE_PATIENT, ResourceType.PATIENT
    )
    
    # Should have research-specific permissions
    assert rbac_service.check_permission(
        researcher_user, Permission.ANONYMIZE_DATA, ResourceType.RESEARCH_DATA
    )
    assert rbac_service.check_permission(
        researcher_user, Permission.EXPORT_RESEARCH_DATA, ResourceType.RESEARCH_DATA
    )


def test_inactive_user_denied_access(rbac_service):
    """Test that inactive users are denied access."""
    inactive_user = MockUser(str(uuid.uuid4()), UserRole.DOCTOR, is_active=False)
    
    # Should be denied access to everything
    assert not rbac_service.check_permission(
        inactive_user, Permission.READ_PATIENT, ResourceType.PATIENT
    )
    assert not rbac_service.check_permission(
        inactive_user, Permission.CREATE_TEXT_ANALYSIS, ResourceType.TEXT_ANALYSIS
    )


def test_resource_ownership_rules(rbac_service, doctor_user, researcher_user):
    """Test resource ownership rules."""
    doctor_id = str(doctor_user.id)
    researcher_id = str(researcher_user.id)
    
    # Doctor should be able to access their own patient
    assert rbac_service.check_permission(
        doctor_user,
        Permission.READ_PATIENT,
        ResourceType.PATIENT,
        resource_id="patient_123",
        resource_owner_id=doctor_id
    )
    
    # Researcher should NOT be able to access doctor's patient for updates
    assert not rbac_service.check_permission(
        researcher_user,
        Permission.UPDATE_PATIENT,
        ResourceType.PATIENT,
        resource_id="patient_123",
        resource_owner_id=doctor_id
    )
    
    # But researcher should be able to read patient data (without PHI)
    assert rbac_service.check_permission(
        researcher_user,
        Permission.READ_PATIENT,
        ResourceType.PATIENT,
        resource_id="patient_123",
        resource_owner_id=doctor_id
    )


def test_can_access_resource_method(rbac_service, doctor_user, researcher_user):
    """Test the can_access_resource convenience method."""
    doctor_id = str(doctor_user.id)
    
    # Doctor can read and write patient data
    assert rbac_service.can_access_resource(
        doctor_user, ResourceType.PATIENT, "patient_123", "read"
    )
    assert rbac_service.can_access_resource(
        doctor_user, ResourceType.PATIENT, "patient_123", "create"
    )
    
    # Researcher can only read patient data
    assert rbac_service.can_access_resource(
        researcher_user, ResourceType.PATIENT, "patient_123", "read"
    )
    assert not rbac_service.can_access_resource(
        researcher_user, ResourceType.PATIENT, "patient_123", "create"
    )


def test_filter_accessible_resources(rbac_service, doctor_user, researcher_user):
    """Test filtering resources based on access permissions."""
    # Sample resources
    resources = [
        {"id": "patient_1", "created_by": str(doctor_user.id), "name": "Patient 1"},
        {"id": "patient_2", "created_by": str(researcher_user.id), "name": "Patient 2"},
        {"id": "patient_3", "created_by": "other_user", "name": "Patient 3"},
    ]
    
    # Doctor should see all patients (role override)
    doctor_accessible = rbac_service.filter_accessible_resources(
        doctor_user, ResourceType.PATIENT, resources, "read"
    )
    assert len(doctor_accessible) == 3
    
    # Researcher should see all patients for reading (but not their PHI)
    researcher_accessible = rbac_service.filter_accessible_resources(
        researcher_user, ResourceType.PATIENT, resources, "read"
    )
    assert len(researcher_accessible) == 3
    
    # Researcher should not be able to update any patients
    researcher_updatable = rbac_service.filter_accessible_resources(
        researcher_user, ResourceType.PATIENT, resources, "update"
    )
    assert len(researcher_updatable) == 0


def test_get_user_permissions(rbac_service, admin_user, doctor_user, researcher_user):
    """Test getting all permissions for a user."""
    # Admin should have the most permissions
    admin_permissions = rbac_service.get_user_permissions(admin_user)
    assert Permission.MANAGE_SYSTEM_CONFIG in admin_permissions
    assert Permission.DELETE_USER in admin_permissions
    
    # Doctor should have clinical permissions
    doctor_permissions = rbac_service.get_user_permissions(doctor_user)
    assert Permission.CREATE_PATIENT in doctor_permissions
    assert Permission.READ_PATIENT_PHI in doctor_permissions
    assert Permission.MANAGE_SYSTEM_CONFIG not in doctor_permissions
    
    # Researcher should have limited permissions
    researcher_permissions = rbac_service.get_user_permissions(researcher_user)
    assert Permission.READ_PATIENT in researcher_permissions
    assert Permission.ANONYMIZE_DATA in researcher_permissions
    assert Permission.READ_PATIENT_PHI not in researcher_permissions
    assert Permission.CREATE_PATIENT not in researcher_permissions


def test_phi_access_restrictions(rbac_service, doctor_user, researcher_user):
    """Test PHI access restrictions."""
    # Doctor should have PHI access
    assert rbac_service.check_permission(
        doctor_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )
    
    # Researcher should NOT have PHI access
    assert not rbac_service.check_permission(
        researcher_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )


def test_export_permissions(rbac_service, admin_user, doctor_user, researcher_user):
    """Test data export permissions."""
    # Admin should be able to export patient data
    assert rbac_service.check_permission(
        admin_user, Permission.EXPORT_PATIENT_DATA, ResourceType.PATIENT
    )
    
    # Doctor should NOT be able to export patient data (clinical use only)
    assert not rbac_service.check_permission(
        doctor_user, Permission.EXPORT_PATIENT_DATA, ResourceType.PATIENT
    )
    
    # Researcher should be able to export research data (anonymized)
    assert rbac_service.check_permission(
        researcher_user, Permission.EXPORT_RESEARCH_DATA, ResourceType.RESEARCH_DATA
    )
    
    # Researcher should NOT be able to export patient data
    assert not rbac_service.check_permission(
        researcher_user, Permission.EXPORT_PATIENT_DATA, ResourceType.PATIENT
    )


def test_audit_logging_on_permission_check(rbac_service, doctor_user):
    """Test that permission checks are properly audited."""
    # Check a permission
    rbac_service.check_permission(
        doctor_user, Permission.READ_PATIENT, ResourceType.PATIENT
    )
    
    # Verify audit logging was called
    assert rbac_service.audit.log_event.called
    
    # Check that access granted was logged
    call_args = rbac_service.audit.log_event.call_args
    assert call_args[1]["action"] == "access_granted"


def test_audit_logging_on_permission_denial(rbac_service, researcher_user):
    """Test that permission denials are properly audited."""
    # Check a permission that should be denied
    rbac_service.check_permission(
        researcher_user, Permission.CREATE_USER, ResourceType.USER
    )
    
    # Verify audit logging was called
    assert rbac_service.audit.log_event.called
    
    # Check that access denied was logged
    call_args = rbac_service.audit.log_event.call_args
    assert call_args[1]["action"] == "access_denied"


def test_business_rules_phi_access(rbac_service, researcher_user):
    """Test business rules for PHI access."""
    # Researcher should be denied PHI access
    result = rbac_service.check_permission(
        researcher_user, Permission.READ_PATIENT_PHI, ResourceType.PATIENT
    )
    assert not result


def test_business_rules_export_logging(rbac_service, admin_user):
    """Test that exports are logged with high risk level."""
    # Admin exports patient data
    rbac_service.check_permission(
        admin_user, Permission.EXPORT_PATIENT_DATA, ResourceType.PATIENT
    )
    
    # Verify high-risk logging
    assert rbac_service.audit.log_event.called
    call_args = rbac_service.audit.log_event.call_args
    assert call_args[1]["risk_level"] == "high"


def test_system_administration_restrictions(rbac_service, doctor_user, researcher_user):
    """Test system administration restrictions."""
    # Only admins should have system administration permissions
    assert not rbac_service.check_permission(
        doctor_user, Permission.BACKUP_SYSTEM, ResourceType.SYSTEM
    )
    assert not rbac_service.check_permission(
        researcher_user, Permission.RESTORE_SYSTEM, ResourceType.SYSTEM
    )
    assert not rbac_service.check_permission(
        doctor_user, Permission.MANAGE_SYSTEM_CONFIG, ResourceType.SYSTEM
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])