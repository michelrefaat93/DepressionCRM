"""
Property tests for role-based access control security (Property 3).

Tests comprehensive RBAC including role-based permissions,
resource-level access control, and principle of least privilege.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import uuid
import secrets
from typing import Dict, List, Optional, Set, Tuple
from unittest.mock import Mock, MagicMock

from app.services.rbac_service import RBACService, Permission, ResourceType
from app.models.user import User, UserRole


# Test data generators
@st.composite
def user_with_role(draw, role: UserRole):
    """Generate mock user with specific role."""
    user = Mock(spec=User)
    user.id = uuid.uuid4()
    user.email = draw(st.emails())
    user.role = role
    user.is_active = True
    return user


@st.composite
def permission_request(draw):
    """Generate permission request data."""
    return {
        "permission": draw(st.sampled_from(Permission)),
        "resource_type": draw(st.sampled_from(ResourceType)),
        "resource_id": str(uuid.uuid4()),
        "resource_owner_id": draw(st.one_of(st.none(), st.uuids().map(str)))
    }


class RBACSecurityStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for RBAC security.
    
    Tests that role-based access control properly grants and denies
    access based on user roles, resource ownership, and permissions.
    """
    
    def __init__(self):
        super().__init__()
        # Mock database session
        self.db = Mock(spec=Session)
        self.rbac_service = RBACService(self.db)
        self.users: Dict[UserRole, List[Mock]] = {
            UserRole.ADMIN: [],
            UserRole.DOCTOR: [],
            UserRole.RESEARCHER: []
        }
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        pass
    
    @rule(role=st.sampled_from(UserRole))
    def create_user_with_role(self, role):
        """Create mock users with different roles."""
        user = Mock(spec=User)
        user.id = uuid.uuid4()
        user.email = f"test_{role.value}_{secrets.token_hex(4)}@example.com"
        user.role = role
        user.is_active = True
        
        self.users[role].append(user)
    
    @rule()
    def test_admin_permissions(self):
        """Test that admins have comprehensive permissions."""
        assume(len(self.users[UserRole.ADMIN]) > 0)
        
        admin = self.users[UserRole.ADMIN][0]
        
        # Test critical admin permissions
        admin_permissions = [
            Permission.CREATE_USER,
            Permission.DELETE_USER,
            Permission.MANAGE_ROLES,
            Permission.READ_SYSTEM_LOGS,
            Permission.MANAGE_SYSTEM_CONFIG,
            Permission.BACKUP_SYSTEM,
            Permission.MANAGE_AI_MODELS
        ]
        
        for permission in admin_permissions:
            has_permission = self.rbac_service.check_permission(
                user=admin,
                permission=permission,
                resource_type=ResourceType.SYSTEM
            )
            assert has_permission, f"Admin should have {permission.value}"
    
    @rule()
    def test_doctor_permissions(self):
        """Test that doctors have appropriate clinical permissions."""
        assume(len(self.users[UserRole.DOCTOR]) > 0)
        
        doctor = self.users[UserRole.DOCTOR][0]
        
        # Test doctor allowed permissions
        allowed_permissions = [
            Permission.CREATE_PATIENT,
            Permission.READ_PATIENT,
            Permission.UPDATE_PATIENT,
            Permission.READ_PATIENT_PHI,
            Permission.CREATE_TEXT_ANALYSIS,
            Permission.READ_TEXT_ANALYSIS,
            Permission.CREATE_VOICE_ANALYSIS,
            Permission.READ_VOICE_ANALYSIS,
            Permission.CREATE_REPORT,
            Permission.READ_REPORT
        ]
        
        for permission in allowed_permissions:
            resource_type = self._get_resource_type_for_permission(permission)
            has_permission = self.rbac_service.check_permission(
                user=doctor,
                permission=permission,
                resource_type=resource_type
            )
            assert has_permission, f"Doctor should have {permission.value}"
        
        # Test doctor denied permissions
        denied_permissions = [
            Permission.DELETE_USER,
            Permission.MANAGE_ROLES,
            Permission.READ_SYSTEM_LOGS,
            Permission.MANAGE_SYSTEM_CONFIG,
            Permission.BACKUP_SYSTEM,
            Permission.MANAGE_AI_MODELS
        ]
        
        for permission in denied_permissions:
            resource_type = self._get_resource_type_for_permission(permission)
            has_permission = self.rbac_service.check_permission(
                user=doctor,
                permission=permission,
                resource_type=resource_type
            )
            assert not has_permission, f"Doctor should NOT have {permission.value}"
    
    @rule()
    def test_researcher_permissions(self):
        """Test that researchers have limited read-only permissions."""
        assume(len(self.users[UserRole.RESEARCHER]) > 0)
        
        researcher = self.users[UserRole.RESEARCHER][0]
        
        # Test researcher allowed permissions
        allowed_permissions = [
            Permission.READ_PATIENT,  # No PHI
            Permission.READ_TEXT_ANALYSIS,
            Permission.READ_VOICE_ANALYSIS,
            Permission.CREATE_REPORT,
            Permission.READ_REPORT,
            Permission.ANONYMIZE_DATA,
            Permission.EXPORT_RESEARCH_DATA,
            Permission.READ_AGGREGATED_DATA
        ]
        
        for permission in allowed_permissions:
            resource_type = self._get_resource_type_for_permission(permission)
            has_permission = self.rbac_service.check_permission(
                user=researcher,
                permission=permission,
                resource_type=resource_type
            )
            assert has_permission, f"Researcher should have {permission.value}"
        
        # Test researcher denied permissions
        denied_permissions = [
            Permission.CREATE_PATIENT,
            Permission.UPDATE_PATIENT,
            Permission.DELETE_PATIENT,
            Permission.READ_PATIENT_PHI,  # Critical: no PHI access
            Permission.CREATE_TEXT_ANALYSIS,
            Permission.UPDATE_TEXT_ANALYSIS,
            Permission.DELETE_TEXT_ANALYSIS,
            Permission.CREATE_VOICE_ANALYSIS,
            Permission.UPDATE_VOICE_ANALYSIS,
            Permission.DELETE_VOICE_ANALYSIS,
            Permission.DELETE_USER,
            Permission.MANAGE_ROLES,
            Permission.READ_SYSTEM_LOGS,
            Permission.MANAGE_SYSTEM_CONFIG
        ]
        
        for permission in denied_permissions:
            resource_type = self._get_resource_type_for_permission(permission)
            has_permission = self.rbac_service.check_permission(
                user=researcher,
                permission=permission,
                resource_type=resource_type
            )
            assert not has_permission, f"Researcher should NOT have {permission.value}"
    
    @rule()
    def test_inactive_user_access_denial(self):
        """Test that inactive users are denied all access."""
        assume(len(self.users[UserRole.DOCTOR]) > 0)
        
        doctor = self.users[UserRole.DOCTOR][0]
        
        # Deactivate user
        doctor.is_active = False
        
        # Test that inactive user is denied access
        has_permission = self.rbac_service.check_permission(
            user=doctor,
            permission=Permission.READ_PATIENT,
            resource_type=ResourceType.PATIENT
        )
        assert not has_permission, "Inactive user should be denied all access"
        
        # Reactivate for other tests
        doctor.is_active = True
    
    @rule()
    def test_phi_access_restrictions(self):
        """Test PHI access is properly restricted."""
        for role in UserRole:
            if len(self.users[role]) > 0:
                user = self.users[role][0]
                
                has_phi_access = self.rbac_service.check_permission(
                    user=user,
                    permission=Permission.READ_PATIENT_PHI,
                    resource_type=ResourceType.PATIENT
                )
                
                if role in [UserRole.ADMIN, UserRole.DOCTOR]:
                    assert has_phi_access, f"{role.value} should have PHI access"
                else:
                    assert not has_phi_access, f"{role.value} should NOT have PHI access"
    
    @rule()
    def test_system_administration_restrictions(self):
        """Test system administration is restricted to admins."""
        system_permissions = [
            Permission.READ_SYSTEM_LOGS,
            Permission.MANAGE_SYSTEM_CONFIG,
            Permission.BACKUP_SYSTEM,
            Permission.RESTORE_SYSTEM
        ]
        
        for role in UserRole:
            if len(self.users[role]) > 0:
                user = self.users[role][0]
                
                for permission in system_permissions:
                    has_permission = self.rbac_service.check_permission(
                        user=user,
                        permission=permission,
                        resource_type=ResourceType.SYSTEM
                    )
                    
                    if role == UserRole.ADMIN:
                        assert has_permission, f"Admin should have {permission.value}"
                    else:
                        assert not has_permission, f"{role.value} should NOT have {permission.value}"
    
    def _get_resource_type_for_permission(self, permission: Permission) -> ResourceType:
        """Map permission to appropriate resource type."""
        permission_mapping = {
            # User permissions
            Permission.CREATE_USER: ResourceType.USER,
            Permission.READ_USER: ResourceType.USER,
            Permission.UPDATE_USER: ResourceType.USER,
            Permission.DELETE_USER: ResourceType.USER,
            Permission.MANAGE_ROLES: ResourceType.USER,
            
            # Patient permissions
            Permission.CREATE_PATIENT: ResourceType.PATIENT,
            Permission.READ_PATIENT: ResourceType.PATIENT,
            Permission.UPDATE_PATIENT: ResourceType.PATIENT,
            Permission.DELETE_PATIENT: ResourceType.PATIENT,
            Permission.READ_PATIENT_PHI: ResourceType.PATIENT,
            Permission.EXPORT_PATIENT_DATA: ResourceType.PATIENT,
            
            # Analysis permissions
            Permission.CREATE_TEXT_ANALYSIS: ResourceType.TEXT_ANALYSIS,
            Permission.READ_TEXT_ANALYSIS: ResourceType.TEXT_ANALYSIS,
            Permission.UPDATE_TEXT_ANALYSIS: ResourceType.TEXT_ANALYSIS,
            Permission.DELETE_TEXT_ANALYSIS: ResourceType.TEXT_ANALYSIS,
            Permission.CREATE_VOICE_ANALYSIS: ResourceType.VOICE_ANALYSIS,
            Permission.READ_VOICE_ANALYSIS: ResourceType.VOICE_ANALYSIS,
            Permission.UPDATE_VOICE_ANALYSIS: ResourceType.VOICE_ANALYSIS,
            Permission.DELETE_VOICE_ANALYSIS: ResourceType.VOICE_ANALYSIS,
            
            # Report permissions
            Permission.CREATE_REPORT: ResourceType.REPORT,
            Permission.READ_REPORT: ResourceType.REPORT,
            Permission.UPDATE_REPORT: ResourceType.REPORT,
            Permission.DELETE_REPORT: ResourceType.REPORT,
            Permission.EXPORT_REPORT: ResourceType.REPORT,
            
            # System permissions
            Permission.READ_SYSTEM_LOGS: ResourceType.SYSTEM,
            Permission.READ_AUDIT_LOGS: ResourceType.SYSTEM,
            Permission.MANAGE_SYSTEM_CONFIG: ResourceType.SYSTEM,
            Permission.BACKUP_SYSTEM: ResourceType.SYSTEM,
            Permission.RESTORE_SYSTEM: ResourceType.SYSTEM,
            
            # Model permissions
            Permission.MANAGE_AI_MODELS: ResourceType.AI_MODEL,
            Permission.DEPLOY_AI_MODELS: ResourceType.AI_MODEL,
            Permission.READ_MODEL_METRICS: ResourceType.AI_MODEL,
            
            # Research permissions
            Permission.ANONYMIZE_DATA: ResourceType.RESEARCH_DATA,
            Permission.EXPORT_RESEARCH_DATA: ResourceType.RESEARCH_DATA,
            Permission.READ_AGGREGATED_DATA: ResourceType.RESEARCH_DATA,
        }
        
        return permission_mapping.get(permission, ResourceType.SYSTEM)
    
    @invariant()
    def role_permission_consistency(self):
        """Verify role permissions are consistently applied."""
        for role, users in self.users.items():
            for user in users:
                if user.is_active:
                    # Get user permissions from RBAC service
                    user_permissions = self.rbac_service.get_user_permissions(user)
                    
                    # Verify role-specific permission patterns
                    if role == UserRole.ADMIN:
                        # Admins should have system permissions
                        assert Permission.MANAGE_SYSTEM_CONFIG in user_permissions
                        assert Permission.BACKUP_SYSTEM in user_permissions
                    elif role == UserRole.DOCTOR:
                        # Doctors should have clinical permissions but not system admin
                        assert Permission.READ_PATIENT_PHI in user_permissions
                        assert Permission.MANAGE_SYSTEM_CONFIG not in user_permissions
                    elif role == UserRole.RESEARCHER:
                        # Researchers should have research permissions but not PHI
                        assert Permission.EXPORT_RESEARCH_DATA in user_permissions
                        assert Permission.READ_PATIENT_PHI not in user_permissions
    
    @invariant()
    def principle_of_least_privilege(self):
        """Verify principle of least privilege is maintained."""
        # Check that no role has more permissions than necessary
        for role, users in self.users.items():
            for user in users:
                user_permissions = self.rbac_service.get_user_permissions(user)
                
                # Verify researchers don't have write permissions
                if role == UserRole.RESEARCHER:
                    write_permissions = [p for p in user_permissions if 
                                       p.value.startswith('create_') or 
                                       p.value.startswith('update_') or 
                                       p.value.startswith('delete_')]
                    # Researchers should only have create/update for reports
                    allowed_writes = {Permission.CREATE_REPORT, Permission.UPDATE_REPORT}
                    unauthorized_writes = set(write_permissions) - allowed_writes
                    assert len(unauthorized_writes) == 0, f"Researcher has unauthorized write permissions: {unauthorized_writes}"


# Property test for role-based permissions
@given(
    admin_role=st.just(UserRole.ADMIN),
    doctor_role=st.just(UserRole.DOCTOR),
    researcher_role=st.just(UserRole.RESEARCHER)
)
@settings(max_examples=2, deadline=3000)
def test_role_based_permissions_property(admin_role, doctor_role, researcher_role):
    """
    Property 3: Role-Based Access Control - Permission Assignment
    
    For any user role in the system, permissions should be granted
    according to the role definition and principle of least privilege.
    """
    # Mock database session
    db = Mock(spec=Session)
    rbac_service = RBACService(db)
    
    # Create mock users with different roles
    admin = Mock(spec=User)
    admin.id = uuid.uuid4()
    admin.role = admin_role
    admin.is_active = True
    
    doctor = Mock(spec=User)
    doctor.id = uuid.uuid4()
    doctor.role = doctor_role
    doctor.is_active = True
    
    researcher = Mock(spec=User)
    researcher.id = uuid.uuid4()
    researcher.role = researcher_role
    researcher.is_active = True
    
    # Test admin permissions (should have all)
    admin_permissions = rbac_service.get_user_permissions(admin)
    assert Permission.MANAGE_SYSTEM_CONFIG in admin_permissions
    assert Permission.BACKUP_SYSTEM in admin_permissions
    assert Permission.READ_PATIENT_PHI in admin_permissions
    assert Permission.MANAGE_ROLES in admin_permissions
    
    # Test doctor permissions (clinical but not system admin)
    doctor_permissions = rbac_service.get_user_permissions(doctor)
    assert Permission.READ_PATIENT_PHI in doctor_permissions
    assert Permission.CREATE_PATIENT in doctor_permissions
    assert Permission.CREATE_TEXT_ANALYSIS in doctor_permissions
    assert Permission.MANAGE_SYSTEM_CONFIG not in doctor_permissions
    assert Permission.BACKUP_SYSTEM not in doctor_permissions
    
    # Test researcher permissions (read-only research)
    researcher_permissions = rbac_service.get_user_permissions(researcher)
    assert Permission.EXPORT_RESEARCH_DATA in researcher_permissions
    assert Permission.READ_AGGREGATED_DATA in researcher_permissions
    assert Permission.READ_PATIENT_PHI not in researcher_permissions
    assert Permission.CREATE_PATIENT not in researcher_permissions
    assert Permission.MANAGE_SYSTEM_CONFIG not in researcher_permissions


@given(
    user_role=st.sampled_from(UserRole),
    permission_requests=st.lists(permission_request(), min_size=1, max_size=3)
)
@settings(max_examples=2, deadline=3000)
def test_access_control_consistency_property(user_role, permission_requests):
    """
    Property 3: Role-Based Access Control - Access Consistency
    
    For any user and permission request, access decisions should be
    consistent with the user's role and follow security policies.
    """
    # Mock database session
    db = Mock(spec=Session)
    rbac_service = RBACService(db)
    
    # Create mock user with specified role
    user = Mock(spec=User)
    user.id = uuid.uuid4()
    user.role = user_role
    user.is_active = True
    
    for request in permission_requests:
        # Check permission
        has_permission = rbac_service.check_permission(
            user=user,
            permission=request["permission"],
            resource_type=request["resource_type"],
            resource_id=request["resource_id"],
            resource_owner_id=request["resource_owner_id"]
        )
        
        # Verify consistency with role permissions
        user_permissions = rbac_service.get_user_permissions(user)
        expected_permission = request["permission"] in user_permissions
        
        # PHI access is special - only admins and doctors
        if request["permission"] == Permission.READ_PATIENT_PHI:
            expected_permission = user_role in [UserRole.ADMIN, UserRole.DOCTOR]
        
        # System permissions are admin-only
        if request["permission"] in [Permission.MANAGE_SYSTEM_CONFIG, Permission.BACKUP_SYSTEM]:
            expected_permission = user_role == UserRole.ADMIN
        
        # Verify access decision matches expectations for basic role permissions
        if expected_permission and user.is_active:
            assert has_permission, f"Active user should have expected permission {request['permission'].value}"
        elif not expected_permission:
            assert not has_permission, f"User should NOT have permission {request['permission'].value}"


@given(
    roles=st.lists(st.sampled_from(UserRole), min_size=2, max_size=3, unique=True)
)
@settings(max_examples=1, deadline=2000)
def test_role_hierarchy_property(roles):
    """
    Property 3: Role-Based Access Control - Role Hierarchy
    
    For any set of user roles, the permission hierarchy should be
    maintained (Admin > Doctor > Researcher in terms of permissions).
    """
    # Mock database session
    db = Mock(spec=Session)
    rbac_service = RBACService(db)
    
    users = {}
    
    # Create mock users for each role
    for role in roles:
        user = Mock(spec=User)
        user.id = uuid.uuid4()
        user.role = role
        user.is_active = True
        users[role] = user
    
    # Get permissions for each role
    role_permissions = {}
    for role, user in users.items():
        role_permissions[role] = rbac_service.get_user_permissions(user)
    
    # Verify hierarchy: Admin >= Doctor >= Researcher
    if UserRole.ADMIN in role_permissions and UserRole.DOCTOR in role_permissions:
        admin_perms = role_permissions[UserRole.ADMIN]
        doctor_perms = role_permissions[UserRole.DOCTOR]
        
        # Admin should have all doctor permissions plus more
        doctor_only_perms = doctor_perms - admin_perms
        assert len(doctor_only_perms) == 0, "Admin should have all doctor permissions"
    
    if UserRole.DOCTOR in role_permissions and UserRole.RESEARCHER in role_permissions:
        doctor_perms = role_permissions[UserRole.DOCTOR]
        researcher_perms = role_permissions[UserRole.RESEARCHER]
        
        # Doctor should have more permissions than researcher
        assert len(doctor_perms) >= len(researcher_perms), "Doctor should have at least as many permissions as researcher"
        
        # Researcher should not have PHI access that doctor has
        assert Permission.READ_PATIENT_PHI in doctor_perms
        assert Permission.READ_PATIENT_PHI not in researcher_perms


# Run the stateful test
TestRBACStateMachine = RBACSecurityStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_role_based_permissions_property()
    test_access_control_consistency_property()
    test_role_hierarchy_property()
    
    print("All RBAC security property tests passed!")