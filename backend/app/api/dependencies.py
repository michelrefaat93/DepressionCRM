"""
FastAPI dependencies for authentication and authorization.

This module provides reusable dependencies for API endpoints
including authentication, role-based access control, and
permission checking with comprehensive audit logging.
"""

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional, Callable, Any
from functools import wraps

from app.core.database import get_db
from app.models.user import User, UserRole
from app.services.auth_service import get_auth_service
from app.services.rbac_service import get_rbac_service, Permission, ResourceType

# Security scheme
security = HTTPBearer()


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
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    """Get current authenticated user from JWT token with session validation."""
    auth_service = get_auth_service(db)
    
    try:
        # Get client information
        ip_address, user_agent = get_client_info(request)
        device_fingerprint = request.headers.get("X-Device-Fingerprint")
        
        # Get user from token
        user = auth_service.get_current_user(credentials.credentials)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Validate session if session ID is present in token AND Redis is available
        from app.core.security import security_manager
        payload = security_manager.decode_access_token(credentials.credentials)
        if payload and payload.get("session_id"):
            from app.services.session_service import get_session_service
            session_service = get_session_service(db)
            
            # Only validate session if Redis is available
            if session_service.redis_available:
                is_valid, session_info = session_service.validate_session(
                    session_id=payload["session_id"],
                    ip_address=ip_address or "unknown",
                    user_agent=user_agent or "unknown",
                    device_fingerprint=device_fingerprint
                )
                
                if not is_valid:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Session invalid or expired",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
        
        return user
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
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


def require_role(required_role: UserRole):
    """
    Dependency factory for requiring specific user roles.
    
    Args:
        required_role: Required user role
        
    Returns:
        Dependency function
    """
    def role_dependency(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {required_role.value}"
            )
        return current_user
    
    return role_dependency


def require_roles(required_roles: list[UserRole]):
    """
    Dependency factory for requiring one of multiple user roles.
    
    Args:
        required_roles: List of acceptable user roles
        
    Returns:
        Dependency function
    """
    def roles_dependency(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role not in required_roles:
            role_names = [role.value for role in required_roles]
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {', '.join(role_names)}"
            )
        return current_user
    
    return roles_dependency


def require_permission(
    permission: Permission,
    resource_type: ResourceType,
    resource_id_param: Optional[str] = None,
    resource_owner_param: Optional[str] = None
):
    """
    Dependency factory for requiring specific permissions.
    
    Args:
        permission: Required permission
        resource_type: Resource type being accessed
        resource_id_param: Parameter name for resource ID (optional)
        resource_owner_param: Parameter name for resource owner ID (optional)
        
    Returns:
        Dependency function
    """
    def permission_dependency(
        request: Request,
        current_user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db)
    ) -> User:
        rbac_service = get_rbac_service(db)
        ip_address, user_agent = get_client_info(request)
        
        # Extract resource ID and owner ID from path parameters if specified
        resource_id = None
        resource_owner_id = None
        
        if resource_id_param:
            resource_id = request.path_params.get(resource_id_param)
        
        if resource_owner_param:
            resource_owner_id = request.path_params.get(resource_owner_param)
        
        # Check permission
        has_permission = rbac_service.check_permission(
            user=current_user,
            permission=permission,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_owner_id=resource_owner_id,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not has_permission:
            # Handle both Permission enum and string
            perm_value = permission.value if hasattr(permission, 'value') else str(permission)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required permission: {perm_value}"
            )
        
        return current_user
    
    return permission_dependency


def require_admin(current_user: User = Depends(get_current_active_user)) -> User:
    """Require admin role."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def require_doctor_or_admin(current_user: User = Depends(get_current_active_user)) -> User:
    """Require doctor or admin role."""
    if current_user.role not in [UserRole.DOCTOR, UserRole.ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Doctor or admin access required"
        )
    return current_user


# Alias for backwards compatibility
require_admin_or_doctor = require_doctor_or_admin


def require_any_authenticated_user(current_user: User = Depends(get_current_active_user)) -> User:
    """Require any authenticated user (all roles)."""
    return current_user


class PermissionChecker:
    """
    Permission checker class for more complex permission logic.
    
    Can be used as a dependency or in endpoint logic for
    dynamic permission checking.
    """
    
    def __init__(
        self,
        request: Request,
        current_user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db)
    ):
        self.request = request
        self.current_user = current_user
        self.db = db
        self.rbac_service = get_rbac_service(db)
        self.ip_address, self.user_agent = get_client_info(request)
    
    def check_permission(
        self,
        permission: Permission,
        resource_type: ResourceType,
        resource_id: Optional[str] = None,
        resource_owner_id: Optional[str] = None,
        raise_on_deny: bool = True
    ) -> bool:
        """
        Check if current user has permission.
        
        Args:
            permission: Required permission
            resource_type: Resource type being accessed
            resource_id: Specific resource ID (optional)
            resource_owner_id: Resource owner ID (optional)
            raise_on_deny: Whether to raise HTTPException on denial
            
        Returns:
            bool: True if permission granted
            
        Raises:
            HTTPException: If permission denied and raise_on_deny is True
        """
        has_permission = self.rbac_service.check_permission(
            user=self.current_user,
            permission=permission,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_owner_id=resource_owner_id,
            ip_address=self.ip_address,
            user_agent=self.user_agent
        )
        
        if not has_permission and raise_on_deny:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required permission: {permission.value}"
            )
        
        return has_permission
    
    def can_access_resource(
        self,
        resource_type: ResourceType,
        resource_id: str,
        action: str = "read",
        resource_owner_id: Optional[str] = None,
        raise_on_deny: bool = True
    ) -> bool:
        """
        Check if current user can access a specific resource.
        
        Args:
            resource_type: Type of resource
            resource_id: Specific resource ID
            action: Action being performed (read, write, delete)
            resource_owner_id: Resource owner ID (optional)
            raise_on_deny: Whether to raise HTTPException on denial
            
        Returns:
            bool: True if access granted
            
        Raises:
            HTTPException: If access denied and raise_on_deny is True
        """
        can_access = self.rbac_service.can_access_resource(
            user=self.current_user,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            resource_owner_id=resource_owner_id,
            ip_address=self.ip_address,
            user_agent=self.user_agent
        )
        
        if not can_access and raise_on_deny:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied to {resource_type.value} resource"
            )
        
        return can_access
    
    def filter_accessible_resources(
        self,
        resource_type: ResourceType,
        resources: list[dict[str, Any]],
        action: str = "read"
    ) -> list[dict[str, Any]]:
        """
        Filter resources to only include those the user can access.
        
        Args:
            resource_type: Type of resources
            resources: List of resource dictionaries
            action: Action being performed
            
        Returns:
            list[dict[str, Any]]: Filtered list of accessible resources
        """
        return self.rbac_service.filter_accessible_resources(
            user=self.current_user,
            resource_type=resource_type,
            resources=resources,
            action=action
        )


def get_permission_checker(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> PermissionChecker:
    """Get permission checker instance."""
    return PermissionChecker(request, current_user, db)


# Convenience dependencies for common permission patterns

def require_patient_read_access(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> User:
    """Require permission to read patient data."""
    rbac_service = get_rbac_service(db)
    ip_address, user_agent = get_client_info(request)
    
    has_permission = rbac_service.check_permission(
        user=current_user,
        permission=Permission.READ_PATIENT,
        resource_type=ResourceType.PATIENT,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Cannot read patient data."
        )
    
    return current_user


def require_patient_write_access(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> User:
    """Require permission to create/update patient data."""
    rbac_service = get_rbac_service(db)
    ip_address, user_agent = get_client_info(request)
    
    # Check both create and update permissions
    can_create = rbac_service.check_permission(
        user=current_user,
        permission=Permission.CREATE_PATIENT,
        resource_type=ResourceType.PATIENT,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    can_update = rbac_service.check_permission(
        user=current_user,
        permission=Permission.UPDATE_PATIENT,
        resource_type=ResourceType.PATIENT,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    if not (can_create or can_update):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Cannot create or update patient data."
        )
    
    return current_user


def require_analysis_access(
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
) -> User:
    """Require permission to perform analysis operations."""
    rbac_service = get_rbac_service(db)
    ip_address, user_agent = get_client_info(request)
    
    # Check if user can create either text or voice analysis
    can_text = rbac_service.check_permission(
        user=current_user,
        permission=Permission.CREATE_TEXT_ANALYSIS,
        resource_type=ResourceType.TEXT_ANALYSIS,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    can_voice = rbac_service.check_permission(
        user=current_user,
        permission=Permission.CREATE_VOICE_ANALYSIS,
        resource_type=ResourceType.VOICE_ANALYSIS,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    if not (can_text or can_voice):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Cannot perform analysis operations."
        )
    
    return current_user