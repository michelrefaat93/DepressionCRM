"""
RBAC middleware for automatic permission checking and audit logging.

This middleware provides automatic role-based access control
enforcement and comprehensive audit logging for all API requests.
"""

import time
from typing import Callable, Optional, Dict, Any
from fastapi import Request, Response, HTTPException, status
from fastapi.security.utils import get_authorization_scheme_param
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.orm import Session
import structlog

from app.core.database import get_db
from app.services.auth_service import get_auth_service
from app.services.rbac_service import get_rbac_service, Permission, ResourceType
from app.services.audit_service import get_audit_service
from app.models.user import User

logger = structlog.get_logger()


class RBACMiddleware(BaseHTTPMiddleware):
    """
    Role-Based Access Control middleware.
    
    Automatically enforces permissions and logs all API requests
    with comprehensive audit information.
    """
    
    def __init__(self, app, excluded_paths: Optional[list[str]] = None):
        super().__init__(app)
        
        # Paths that don't require authentication
        self.excluded_paths = excluded_paths or [
            "/docs",
            "/redoc",
            "/openapi.json",
            "/health",
            "/api/v1/health",
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/request-password-reset",
            "/api/v1/auth/reset-password",
        ]
        
        # Path-permission mappings for automatic enforcement
        self.path_permissions = self._initialize_path_permissions()
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request with RBAC enforcement and audit logging."""
        start_time = time.time()
        
        # Extract client information
        ip_address = self._get_client_ip(request)
        user_agent = request.headers.get("User-Agent")
        
        # Always allow OPTIONS requests (CORS preflight)
        if request.method == "OPTIONS":
            response = await call_next(request)
            return response
        
        # Skip excluded paths
        if self._is_excluded_path(request.url.path):
            response = await call_next(request)
            return response
        
        try:
            # Get database session
            db = next(get_db())
            
            try:
                # Get current user from token
                user = await self._get_current_user(request, db)
                
                # Check permissions if configured for this path
                await self._check_path_permissions(request, user, db, ip_address, user_agent)
                
                # Add user to request state for use in endpoints
                request.state.current_user = user
                request.state.ip_address = ip_address
                request.state.user_agent = user_agent
                
                # Process request
                response = await call_next(request)
                
                # Log successful request
                await self._log_request(
                    request, response, user, db, 
                    ip_address, user_agent, start_time
                )
                
                return response
                
            finally:
                db.close()
                
        except HTTPException as e:
            # Log failed request
            try:
                db = next(get_db())
                try:
                    await self._log_failed_request(
                        request, e, db, ip_address, user_agent, start_time
                    )
                finally:
                    db.close()
            except Exception:
                pass  # Don't let logging errors affect the response
            
            # Create error response
            response = Response(
                content=f'{{"detail":"{e.detail}"}}',
                status_code=e.status_code,
                headers={"Content-Type": "application/json"}
            )
            return response
            
        except Exception as e:
            logger.error("RBAC middleware error", exc_info=e)
            
            # Log system error
            try:
                db = next(get_db())
                try:
                    await self._log_system_error(
                        request, e, db, ip_address, user_agent, start_time
                    )
                finally:
                    db.close()
            except Exception:
                pass
            
            # Return generic error
            response = Response(
                content='{"detail":"Internal server error"}',
                status_code=500,
                headers={"Content-Type": "application/json"}
            )
            return response
    
    async def _get_current_user(self, request: Request, db: Session) -> Optional[User]:
        """Extract and validate user from JWT token."""
        # Get authorization header
        authorization = request.headers.get("Authorization")
        if not authorization:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authorization header"
            )
        
        # Parse bearer token
        scheme, token = get_authorization_scheme_param(authorization)
        if scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication scheme"
            )
        
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing token"
            )
        
        # Validate token and get user
        auth_service = get_auth_service(db)
        user = auth_service.get_current_user(token)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Inactive user"
            )
        
        return user
    
    async def _check_path_permissions(
        self, 
        request: Request, 
        user: User, 
        db: Session,
        ip_address: Optional[str],
        user_agent: Optional[str]
    ):
        """Check permissions for the requested path."""
        path = request.url.path
        method = request.method.upper()
        
        # Get permission requirements for this path
        path_key = f"{method} {path}"
        permission_config = self.path_permissions.get(path_key)
        
        if not permission_config:
            # Check for pattern matches
            for pattern, config in self.path_permissions.items():
                if self._path_matches_pattern(path, method, pattern):
                    permission_config = config
                    break
        
        if not permission_config:
            return  # No specific permissions required
        
        # Extract resource information from path
        resource_id = self._extract_resource_id(request)
        resource_owner_id = self._extract_resource_owner_id(request)
        
        # Check permission
        rbac_service = get_rbac_service(db)
        has_permission = rbac_service.check_permission(
            user=user,
            permission=permission_config["permission"],
            resource_type=permission_config["resource_type"],
            resource_id=resource_id,
            resource_owner_id=resource_owner_id,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required permission: {permission_config['permission'].value}"
            )
    
    async def _log_request(
        self,
        request: Request,
        response: Response,
        user: Optional[User],
        db: Session,
        ip_address: Optional[str],
        user_agent: Optional[str],
        start_time: float
    ):
        """Log successful request."""
        try:
            audit_service = get_audit_service(db)
            response_time_ms = (time.time() - start_time) * 1000
            
            # Determine if PHI was accessed based on path
            phi_accessed = self._is_phi_access_path(request.url.path)
            
            audit_service.log_event(
                action="api_request",
                resource_type="api",
                user_id=str(user.id) if user else None,
                ip_address=ip_address,
                user_agent=user_agent,
                request_method=request.method,
                request_path=request.url.path,
                status_code=response.status_code,
                response_time_ms=response_time_ms,
                details={
                    "query_params": dict(request.query_params),
                    "path_params": dict(request.path_params)
                },
                risk_level=self._determine_risk_level(request, response),
                phi_accessed=phi_accessed,
                consent_verified=True  # Assume consent verified for authenticated requests
            )
            
        except Exception as e:
            logger.error("Request logging failed", exc_info=e)
    
    async def _log_failed_request(
        self,
        request: Request,
        error: HTTPException,
        db: Session,
        ip_address: Optional[str],
        user_agent: Optional[str],
        start_time: float
    ):
        """Log failed request."""
        try:
            audit_service = get_audit_service(db)
            response_time_ms = (time.time() - start_time) * 1000
            
            audit_service.log_event(
                action="api_request_failed",
                resource_type="api",
                ip_address=ip_address,
                user_agent=user_agent,
                request_method=request.method,
                request_path=request.url.path,
                status_code=error.status_code,
                response_time_ms=response_time_ms,
                details={
                    "error_detail": error.detail,
                    "query_params": dict(request.query_params),
                    "path_params": dict(request.path_params)
                },
                risk_level="medium" if error.status_code == 403 else "low"
            )
            
        except Exception as e:
            logger.error("Failed request logging failed", exc_info=e)
    
    async def _log_system_error(
        self,
        request: Request,
        error: Exception,
        db: Session,
        ip_address: Optional[str],
        user_agent: Optional[str],
        start_time: float
    ):
        """Log system error."""
        try:
            audit_service = get_audit_service(db)
            response_time_ms = (time.time() - start_time) * 1000
            
            audit_service.log_event(
                action="api_system_error",
                resource_type="api",
                ip_address=ip_address,
                user_agent=user_agent,
                request_method=request.method,
                request_path=request.url.path,
                status_code=500,
                response_time_ms=response_time_ms,
                details={
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "query_params": dict(request.query_params),
                    "path_params": dict(request.path_params)
                },
                risk_level="high"
            )
            
        except Exception as e:
            logger.error("System error logging failed", exc_info=e)
    
    def _get_client_ip(self, request: Request) -> Optional[str]:
        """Extract client IP address."""
        # Check for forwarded IP (from proxy)
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        # Check for real IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        # Fall back to client host
        return request.client.host if request.client else None
    
    def _is_excluded_path(self, path: str) -> bool:
        """Check if path is excluded from RBAC."""
        return any(path.startswith(excluded) for excluded in self.excluded_paths)
    
    def _path_matches_pattern(self, path: str, method: str, pattern: str) -> bool:
        """Check if path matches a pattern."""
        pattern_method, pattern_path = pattern.split(" ", 1)
        
        if pattern_method != method:
            return False
        
        # Simple pattern matching (could be enhanced with regex)
        if "{" in pattern_path:
            # Replace path parameters with wildcards for matching
            pattern_parts = pattern_path.split("/")
            path_parts = path.split("/")
            
            if len(pattern_parts) != len(path_parts):
                return False
            
            for pattern_part, path_part in zip(pattern_parts, path_parts):
                if pattern_part.startswith("{") and pattern_part.endswith("}"):
                    continue  # Wildcard match
                if pattern_part != path_part:
                    return False
            
            return True
        
        return path == pattern_path
    
    def _extract_resource_id(self, request: Request) -> Optional[str]:
        """Extract resource ID from request path parameters."""
        # Common parameter names for resource IDs
        id_params = ["id", "patient_id", "user_id", "analysis_id", "report_id"]
        
        for param in id_params:
            if param in request.path_params:
                return str(request.path_params[param])
        
        return None
    
    def _extract_resource_owner_id(self, request: Request) -> Optional[str]:
        """Extract resource owner ID from request."""
        # This would typically come from the database
        # For now, return None and let the RBAC service handle it
        return None
    
    def _is_phi_access_path(self, path: str) -> bool:
        """Check if path involves PHI access."""
        phi_paths = [
            "/api/v1/patients",
            "/api/v1/text-analysis",
            "/api/v1/voice-analysis"
        ]
        return any(path.startswith(phi_path) for phi_path in phi_paths)
    
    def _determine_risk_level(self, request: Request, response: Response) -> str:
        """Determine risk level for the request."""
        # High risk for data exports and modifications
        if request.method in ["POST", "PUT", "DELETE"]:
            return "medium"
        
        # High risk for PHI access
        if self._is_phi_access_path(request.url.path):
            return "medium"
        
        # High risk for failed requests
        if response.status_code >= 400:
            return "medium"
        
        return "low"
    
    def _initialize_path_permissions(self) -> Dict[str, Dict[str, Any]]:
        """Initialize path-permission mappings."""
        return {
            # User management
            "GET /api/v1/users": {
                "permission": Permission.READ_USER,
                "resource_type": ResourceType.USER
            },
            "POST /api/v1/users": {
                "permission": Permission.CREATE_USER,
                "resource_type": ResourceType.USER
            },
            "GET /api/v1/users/{user_id}": {
                "permission": Permission.READ_USER,
                "resource_type": ResourceType.USER
            },
            "PUT /api/v1/users/{user_id}": {
                "permission": Permission.UPDATE_USER,
                "resource_type": ResourceType.USER
            },
            "DELETE /api/v1/users/{user_id}": {
                "permission": Permission.DELETE_USER,
                "resource_type": ResourceType.USER
            },
            
            # Patient management
            "GET /api/v1/patients": {
                "permission": Permission.READ_PATIENT,
                "resource_type": ResourceType.PATIENT
            },
            "POST /api/v1/patients": {
                "permission": Permission.CREATE_PATIENT,
                "resource_type": ResourceType.PATIENT
            },
            "GET /api/v1/patients/{patient_id}": {
                "permission": Permission.READ_PATIENT,
                "resource_type": ResourceType.PATIENT
            },
            "PUT /api/v1/patients/{patient_id}": {
                "permission": Permission.UPDATE_PATIENT,
                "resource_type": ResourceType.PATIENT
            },
            "DELETE /api/v1/patients/{patient_id}": {
                "permission": Permission.DELETE_PATIENT,
                "resource_type": ResourceType.PATIENT
            },
            
            # Analysis endpoints
            "POST /api/v1/text-analysis": {
                "permission": Permission.CREATE_TEXT_ANALYSIS,
                "resource_type": ResourceType.TEXT_ANALYSIS
            },
            "GET /api/v1/text-analysis/{analysis_id}": {
                "permission": Permission.READ_TEXT_ANALYSIS,
                "resource_type": ResourceType.TEXT_ANALYSIS
            },
            "POST /api/v1/voice-analysis": {
                "permission": Permission.CREATE_VOICE_ANALYSIS,
                "resource_type": ResourceType.VOICE_ANALYSIS
            },
            "GET /api/v1/voice-analysis/{analysis_id}": {
                "permission": Permission.READ_VOICE_ANALYSIS,
                "resource_type": ResourceType.VOICE_ANALYSIS
            },
            
            # Report endpoints
            "GET /api/v1/reports": {
                "permission": Permission.READ_REPORT,
                "resource_type": ResourceType.REPORT
            },
            "POST /api/v1/reports": {
                "permission": Permission.CREATE_REPORT,
                "resource_type": ResourceType.REPORT
            },
            "GET /api/v1/reports/{report_id}": {
                "permission": Permission.READ_REPORT,
                "resource_type": ResourceType.REPORT
            },
            
            # System administration
            "GET /api/v1/admin/logs": {
                "permission": Permission.READ_SYSTEM_LOGS,
                "resource_type": ResourceType.SYSTEM
            },
            "GET /api/v1/admin/audit": {
                "permission": Permission.READ_AUDIT_LOGS,
                "resource_type": ResourceType.SYSTEM
            }
        }