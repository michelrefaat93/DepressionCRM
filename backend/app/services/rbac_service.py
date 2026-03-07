"""
Role-Based Access Control (RBAC) service for Depression Analysis CRM.

This service provides comprehensive role-based access control with
fine-grained permissions, resource-level access control, and
principle of least privilege enforcement.
"""

from typing import Dict, List, Set, Optional, Any, Tuple
from enum import Enum
from dataclasses import dataclass
from sqlalchemy.orm import Session
import structlog

from app.models.user import User, UserRole
from app.services.audit_service import get_audit_service
from app.core.security import security_manager

logger = structlog.get_logger()


class Permission(str, Enum):
    """System permissions for fine-grained access control."""
    
    # User management permissions
    CREATE_USER = "create_user"
    READ_USER = "read_user"
    UPDATE_USER = "update_user"
    DELETE_USER = "delete_user"
    MANAGE_ROLES = "manage_roles"
    
    # Patient management permissions
    CREATE_PATIENT = "create_patient"
    READ_PATIENT = "read_patient"
    UPDATE_PATIENT = "update_patient"
    DELETE_PATIENT = "delete_patient"
    READ_PATIENT_PHI = "read_patient_phi"
    EXPORT_PATIENT_DATA = "export_patient_data"
    
    # Analysis permissions
    CREATE_TEXT_ANALYSIS = "create_text_analysis"
    READ_TEXT_ANALYSIS = "read_text_analysis"
    UPDATE_TEXT_ANALYSIS = "update_text_analysis"
    DELETE_TEXT_ANALYSIS = "delete_text_analysis"
    
    CREATE_VOICE_ANALYSIS = "create_voice_analysis"
    READ_VOICE_ANALYSIS = "read_voice_analysis"
    UPDATE_VOICE_ANALYSIS = "update_voice_analysis"
    DELETE_VOICE_ANALYSIS = "delete_voice_analysis"
    
    # Report permissions
    CREATE_REPORT = "create_report"
    READ_REPORT = "read_report"
    UPDATE_REPORT = "update_report"
    DELETE_REPORT = "delete_report"
    EXPORT_REPORT = "export_report"
    
    # System administration permissions
    READ_SYSTEM_LOGS = "read_system_logs"
    READ_AUDIT_LOGS = "read_audit_logs"
    MANAGE_SYSTEM_CONFIG = "manage_system_config"
    BACKUP_SYSTEM = "backup_system"
    RESTORE_SYSTEM = "restore_system"
    
    # Model management permissions
    MANAGE_AI_MODELS = "manage_ai_models"
    DEPLOY_AI_MODELS = "deploy_ai_models"
    READ_MODEL_METRICS = "read_model_metrics"
    
    # Research permissions
    ANONYMIZE_DATA = "anonymize_data"
    EXPORT_RESEARCH_DATA = "export_research_data"
    READ_AGGREGATED_DATA = "read_aggregated_data"


class ResourceType(str, Enum):
    """System resource types for access control."""
    USER = "user"
    PATIENT = "patient"
    TEXT_ANALYSIS = "text_analysis"
    VOICE_ANALYSIS = "voice_analysis"
    REPORT = "report"
    SYSTEM = "system"
    AI_MODEL = "ai_model"
    RESEARCH_DATA = "research_data"


@dataclass
class AccessContext:
    """Context information for access control decisions."""
    user_id: str
    user_role: UserRole
    resource_type: ResourceType
    resource_id: Optional[str] = None
    resource_owner_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    additional_context: Optional[Dict[str, Any]] = None


class RBACService:
    """
    Role-Based Access Control service with fine-grained permissions.
    
    Implements principle of least privilege with comprehensive
    audit logging and resource-level access control.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.audit = get_audit_service(db)
        self.security = security_manager
        
        # Define role-permission mappings
        self._role_permissions = self._initialize_role_permissions()
        
        # Resource ownership rules
        self._ownership_rules = self._initialize_ownership_rules()
    
    def check_permission(
        self,
        user: User,
        permission: Permission,
        resource_type: ResourceType,
        resource_id: Optional[str] = None,
        resource_owner_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Check if user has permission for a specific action.
        
        Args:
            user: User requesting access
            permission: Permission being requested
            resource_type: Type of resource being accessed
            resource_id: Specific resource ID (optional)
            resource_owner_id: ID of resource owner (optional)
            ip_address: Client IP address
            user_agent: Client user agent
            additional_context: Additional context for decision
            
        Returns:
            bool: True if access is granted, False otherwise
        """
        try:
            # Create access context
            context = AccessContext(
                user_id=str(user.id),
                user_role=user.role,
                resource_type=resource_type,
                resource_id=resource_id,
                resource_owner_id=resource_owner_id,
                ip_address=ip_address,
                user_agent=user_agent,
                additional_context=additional_context
            )
            
            # Check if user is active
            if not user.is_active:
                self._log_access_denied(context, permission, "user_inactive")
                return False
            
            # Check role-based permissions
            role_permissions = self._role_permissions.get(user.role, set())
            if permission not in role_permissions:
                self._log_access_denied(context, permission, "insufficient_role_permissions")
                return False
            
            # Check resource ownership rules
            if not self._check_ownership_rules(context, permission):
                self._log_access_denied(context, permission, "ownership_violation")
                return False
            
            # Check additional business rules
            if not self._check_business_rules(context, permission):
                self._log_access_denied(context, permission, "business_rule_violation")
                return False
            
            # Log successful access
            self._log_access_granted(context, permission)
            return True
            
        except Exception as e:
            logger.error("Permission check failed", exc_info=e, user_id=str(user.id))
            self._log_access_denied(context, permission, "system_error")
            return False
    
    def get_user_permissions(self, user: User) -> Set[Permission]:
        """
        Get all permissions for a user based on their role.
        
        Args:
            user: User to get permissions for
            
        Returns:
            Set[Permission]: Set of permissions for the user
        """
        return self._role_permissions.get(user.role, set())
    
    def can_access_resource(
        self,
        user: User,
        resource_type: ResourceType,
        resource_id: str,
        action: str = "read",
        **kwargs
    ) -> bool:
        """
        Check if user can access a specific resource.
        
        Args:
            user: User requesting access
            resource_type: Type of resource
            resource_id: Specific resource ID
            action: Action being performed (read, write, delete)
            **kwargs: Additional context
            
        Returns:
            bool: True if access is granted, False otherwise
        """
        # Map action to permission
        permission_map = {
            "create": {
                ResourceType.USER: Permission.CREATE_USER,
                ResourceType.PATIENT: Permission.CREATE_PATIENT,
                ResourceType.TEXT_ANALYSIS: Permission.CREATE_TEXT_ANALYSIS,
                ResourceType.VOICE_ANALYSIS: Permission.CREATE_VOICE_ANALYSIS,
                ResourceType.REPORT: Permission.CREATE_REPORT,
            },
            "read": {
                ResourceType.USER: Permission.READ_USER,
                ResourceType.PATIENT: Permission.READ_PATIENT,
                ResourceType.TEXT_ANALYSIS: Permission.READ_TEXT_ANALYSIS,
                ResourceType.VOICE_ANALYSIS: Permission.READ_VOICE_ANALYSIS,
                ResourceType.REPORT: Permission.READ_REPORT,
            },
            "update": {
                ResourceType.USER: Permission.UPDATE_USER,
                ResourceType.PATIENT: Permission.UPDATE_PATIENT,
                ResourceType.TEXT_ANALYSIS: Permission.UPDATE_TEXT_ANALYSIS,
                ResourceType.VOICE_ANALYSIS: Permission.UPDATE_VOICE_ANALYSIS,
                ResourceType.REPORT: Permission.UPDATE_REPORT,
            },
            "delete": {
                ResourceType.USER: Permission.DELETE_USER,
                ResourceType.PATIENT: Permission.DELETE_PATIENT,
                ResourceType.TEXT_ANALYSIS: Permission.DELETE_TEXT_ANALYSIS,
                ResourceType.VOICE_ANALYSIS: Permission.DELETE_VOICE_ANALYSIS,
                ResourceType.REPORT: Permission.DELETE_REPORT,
            }
        }
        
        permission = permission_map.get(action, {}).get(resource_type)
        if not permission:
            return False
        
        return self.check_permission(
            user=user,
            permission=permission,
            resource_type=resource_type,
            resource_id=resource_id,
            **kwargs
        )
    
    def filter_accessible_resources(
        self,
        user: User,
        resource_type: ResourceType,
        resources: List[Dict[str, Any]],
        action: str = "read"
    ) -> List[Dict[str, Any]]:
        """
        Filter a list of resources to only include those the user can access.
        
        Args:
            user: User requesting access
            resource_type: Type of resources
            resources: List of resource dictionaries
            action: Action being performed
            
        Returns:
            List[Dict[str, Any]]: Filtered list of accessible resources
        """
        accessible_resources = []
        
        for resource in resources:
            resource_id = resource.get("id")
            resource_owner_id = resource.get("created_by") or resource.get("user_id")
            
            if self.can_access_resource(
                user=user,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id else None,
                action=action,
                resource_owner_id=str(resource_owner_id) if resource_owner_id else None
            ):
                accessible_resources.append(resource)
        
        return accessible_resources
    
    def require_permission(
        self,
        permission: Permission,
        resource_type: ResourceType,
        resource_id: Optional[str] = None,
        resource_owner_id: Optional[str] = None
    ):
        """
        Decorator factory for requiring specific permissions.
        
        Args:
            permission: Required permission
            resource_type: Resource type being accessed
            resource_id: Specific resource ID (optional)
            resource_owner_id: Resource owner ID (optional)
            
        Returns:
            Decorator function
        """
        def decorator(func):
            def wrapper(*args, **kwargs):
                # This would be implemented as a FastAPI dependency
                # For now, return the function as-is
                return func(*args, **kwargs)
            return wrapper
        return decorator
    
    # Private helper methods
    
    def _initialize_role_permissions(self) -> Dict[UserRole, Set[Permission]]:
        """Initialize role-permission mappings."""
        return {
            UserRole.ADMIN: {
                # User management
                Permission.CREATE_USER,
                Permission.READ_USER,
                Permission.UPDATE_USER,
                Permission.DELETE_USER,
                Permission.MANAGE_ROLES,
                
                # Patient management (full access)
                Permission.CREATE_PATIENT,
                Permission.READ_PATIENT,
                Permission.UPDATE_PATIENT,
                Permission.DELETE_PATIENT,
                Permission.READ_PATIENT_PHI,
                Permission.EXPORT_PATIENT_DATA,
                
                # Analysis (full access)
                Permission.CREATE_TEXT_ANALYSIS,
                Permission.READ_TEXT_ANALYSIS,
                Permission.UPDATE_TEXT_ANALYSIS,
                Permission.DELETE_TEXT_ANALYSIS,
                Permission.CREATE_VOICE_ANALYSIS,
                Permission.READ_VOICE_ANALYSIS,
                Permission.UPDATE_VOICE_ANALYSIS,
                Permission.DELETE_VOICE_ANALYSIS,
                
                # Reports (full access)
                Permission.CREATE_REPORT,
                Permission.READ_REPORT,
                Permission.UPDATE_REPORT,
                Permission.DELETE_REPORT,
                Permission.EXPORT_REPORT,
                
                # System administration
                Permission.READ_SYSTEM_LOGS,
                Permission.READ_AUDIT_LOGS,
                Permission.MANAGE_SYSTEM_CONFIG,
                Permission.BACKUP_SYSTEM,
                Permission.RESTORE_SYSTEM,
                
                # Model management
                Permission.MANAGE_AI_MODELS,
                Permission.DEPLOY_AI_MODELS,
                Permission.READ_MODEL_METRICS,
                
                # Research
                Permission.ANONYMIZE_DATA,
                Permission.EXPORT_RESEARCH_DATA,
                Permission.READ_AGGREGATED_DATA,
            },
            
            UserRole.DOCTOR: {
                # Limited user management
                Permission.READ_USER,
                
                # Patient management (clinical access)
                Permission.CREATE_PATIENT,
                Permission.READ_PATIENT,
                Permission.UPDATE_PATIENT,
                Permission.READ_PATIENT_PHI,
                
                # Analysis (clinical access)
                Permission.CREATE_TEXT_ANALYSIS,
                Permission.READ_TEXT_ANALYSIS,
                Permission.CREATE_VOICE_ANALYSIS,
                Permission.READ_VOICE_ANALYSIS,
                
                # Reports (clinical access)
                Permission.CREATE_REPORT,
                Permission.READ_REPORT,
                Permission.EXPORT_REPORT,
                
                # Limited model access
                Permission.READ_MODEL_METRICS,
            },
            
            UserRole.RESEARCHER: {
                # Very limited user access
                Permission.READ_USER,
                
                # Limited patient access (no PHI)
                Permission.READ_PATIENT,
                
                # Analysis (read-only)
                Permission.READ_TEXT_ANALYSIS,
                Permission.READ_VOICE_ANALYSIS,
                
                # Reports (research focus)
                Permission.CREATE_REPORT,
                Permission.READ_REPORT,
                Permission.EXPORT_REPORT,
                
                # Research-specific permissions
                Permission.ANONYMIZE_DATA,
                Permission.EXPORT_RESEARCH_DATA,
                Permission.READ_AGGREGATED_DATA,
                Permission.READ_MODEL_METRICS,
            }
        }
    
    def _initialize_ownership_rules(self) -> Dict[ResourceType, Dict[str, Any]]:
        """Initialize resource ownership rules."""
        return {
            ResourceType.PATIENT: {
                "owner_field": "created_by",
                "allow_creator_full_access": True,
                "allow_role_override": {UserRole.ADMIN: True, UserRole.DOCTOR: True}
            },
            ResourceType.TEXT_ANALYSIS: {
                "owner_field": "user_id",
                "allow_creator_full_access": True,
                "allow_role_override": {UserRole.ADMIN: True, UserRole.DOCTOR: True}
            },
            ResourceType.VOICE_ANALYSIS: {
                "owner_field": "user_id",
                "allow_creator_full_access": True,
                "allow_role_override": {UserRole.ADMIN: True, UserRole.DOCTOR: True}
            },
            ResourceType.REPORT: {
                "owner_field": "created_by",
                "allow_creator_full_access": True,
                "allow_role_override": {UserRole.ADMIN: True, UserRole.DOCTOR: True, UserRole.RESEARCHER: True}
            },
            ResourceType.USER: {
                "owner_field": "id",
                "allow_creator_full_access": False,  # Users can't manage themselves fully
                "allow_role_override": {UserRole.ADMIN: True}
            }
        }
    
    def _check_ownership_rules(self, context: AccessContext, permission: Permission) -> bool:
        """Check resource ownership rules."""
        # Get ownership rules for resource type
        ownership_rules = self._ownership_rules.get(context.resource_type)
        if not ownership_rules:
            return True  # No ownership rules, allow access
        
        # Check role override
        role_overrides = ownership_rules.get("allow_role_override", {})
        if context.user_role in role_overrides and role_overrides[context.user_role]:
            return True
        
        # Check if user owns the resource
        if context.resource_owner_id and context.resource_owner_id == context.user_id:
            if ownership_rules.get("allow_creator_full_access", False):
                return True
        
        # For read operations, be more permissive based on role
        if permission.value.startswith("read_"):
            if context.user_role == UserRole.DOCTOR:
                # Doctors can read patient data and analyses
                if context.resource_type in [ResourceType.PATIENT, ResourceType.TEXT_ANALYSIS, ResourceType.VOICE_ANALYSIS]:
                    return True
            elif context.user_role == UserRole.RESEARCHER:
                # Researchers can read anonymized data including patient data (but not PHI)
                if context.resource_type in [ResourceType.PATIENT, ResourceType.TEXT_ANALYSIS, ResourceType.VOICE_ANALYSIS, ResourceType.REPORT]:
                    return True
        
        return False
    
    def _check_business_rules(self, context: AccessContext, permission: Permission) -> bool:
        """Check additional business rules."""
        # PHI access rules
        if permission == Permission.READ_PATIENT_PHI:
            # Only doctors and admins can access PHI
            if context.user_role not in [UserRole.ADMIN, UserRole.DOCTOR]:
                return False
        
        # Export restrictions
        if permission in [Permission.EXPORT_PATIENT_DATA, Permission.EXPORT_RESEARCH_DATA]:
            # Additional logging for exports
            self.audit.log_event(
                action="data_export_requested",
                resource_type=context.resource_type.value,
                user_id=context.user_id,
                resource_id=context.resource_id,
                ip_address=context.ip_address,
                user_agent=context.user_agent,
                details={
                    "permission": permission.value,
                    "export_type": "patient_data" if permission == Permission.EXPORT_PATIENT_DATA else "research_data"
                },
                risk_level="high",
                phi_accessed=permission == Permission.EXPORT_PATIENT_DATA
            )
        
        # System administration rules
        if permission in [Permission.BACKUP_SYSTEM, Permission.RESTORE_SYSTEM, Permission.MANAGE_SYSTEM_CONFIG]:
            # Only admins can perform system operations
            if context.user_role != UserRole.ADMIN:
                return False
        
        return True
    
    def _log_access_granted(self, context: AccessContext, permission: Permission):
        """Log successful access grant."""
        # Handle resource_type being either enum or string
        resource_type_value = context.resource_type.value if hasattr(context.resource_type, 'value') else str(context.resource_type)
        user_role_value = context.user_role.value if hasattr(context.user_role, 'value') else str(context.user_role)
        permission_value = permission.value if hasattr(permission, 'value') else str(permission)
        
        # Determine risk level based on permission type
        risk_level = "low"
        if permission in [Permission.EXPORT_PATIENT_DATA, Permission.EXPORT_RESEARCH_DATA]:
            risk_level = "high"
        elif permission == Permission.READ_PATIENT_PHI:
            risk_level = "medium"
        elif permission_value.startswith("delete_") or permission_value.startswith("manage_"):
            risk_level = "medium"
        
        self.audit.log_event(
            action="access_granted",
            resource_type=resource_type_value,
            user_id=context.user_id,
            resource_id=context.resource_id,
            ip_address=context.ip_address,
            user_agent=context.user_agent,
            details={
                "permission": permission_value,
                "user_role": user_role_value,
                "resource_owner_id": context.resource_owner_id
            },
            risk_level=risk_level
        )
    
    def _log_access_denied(self, context: AccessContext, permission: Permission, reason: str):
        """Log access denial."""
        # Handle resource_type being either enum or string
        resource_type_value = context.resource_type.value if hasattr(context.resource_type, 'value') else str(context.resource_type)
        user_role_value = context.user_role.value if hasattr(context.user_role, 'value') else str(context.user_role)
        permission_value = permission.value if hasattr(permission, 'value') else str(permission)
        
        self.audit.log_event(
            action="access_denied",
            resource_type=resource_type_value,
            user_id=context.user_id,
            resource_id=context.resource_id,
            ip_address=context.ip_address,
            user_agent=context.user_agent,
            details={
                "permission": permission_value,
                "user_role": user_role_value,
                "denial_reason": reason,
                "resource_owner_id": context.resource_owner_id
            },
            risk_level="medium"
        )


def get_rbac_service(db: Session) -> RBACService:
    """Get RBAC service instance."""
    return RBACService(db)