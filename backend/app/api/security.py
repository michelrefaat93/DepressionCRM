"""
Security Infrastructure API endpoints.

Provides REST API for security operations including:
- Backup and recovery
- HIPAA compliance validation
- Security alerts
- Security status monitoring

Implements Requirements 6.2, 6.8, 6.9, 6.10
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import get_current_user, require_role
from app.models.user import User, UserRole
from app.services.security_infrastructure_service import (
    get_backup_service,
    get_hipaa_service,
    get_alert_service,
    get_security_infrastructure_service,
    BackupService,
    HIPAAComplianceService,
    SecurityAlertService,
    SecurityInfrastructureService,
    SecurityError
)

router = APIRouter(prefix="/api/security", tags=["security"])


# Request/Response Models
class CreateBackupRequest(BaseModel):
    """Request to create backup."""
    backup_name: Optional[str] = Field(None, description="Optional backup name")
    include_database: bool = Field(True, description="Include database backup")
    include_files: bool = Field(True, description="Include file system backup")


class RestoreBackupRequest(BaseModel):
    """Request to restore backup."""
    backup_name: str = Field(..., description="Backup name to restore")
    restore_database: bool = Field(True, description="Restore database")
    restore_files: bool = Field(True, description="Restore files")


class GenerateAlertRequest(BaseModel):
    """Request to generate security alert."""
    alert_type: str = Field(..., description="Alert type")
    severity: str = Field(..., description="Alert severity (low, medium, high, critical)")
    message: str = Field(..., description="Alert message")
    details: Optional[dict] = Field(None, description="Additional details")


@router.post("/backup/create")
async def create_backup(
    request: CreateBackupRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    backup_service: BackupService = Depends(get_backup_service)
):
    """
    Create encrypted backup of system data.
    
    Includes database and file system backups with compression.
    
    Requires admin role.
    """
    try:
        backup_info = backup_service.create_backup(
            backup_name=request.backup_name,
            include_database=request.include_database,
            include_files=request.include_files,
            db=db
        )
        
        return {
            'message': 'Backup created successfully',
            'backup': backup_info
        }
    except SecurityError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("/backup/restore")
async def restore_backup(
    request: RestoreBackupRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    backup_service: BackupService = Depends(get_backup_service)
):
    """
    Restore system from backup.
    
    Restores database and files from specified backup.
    
    Requires admin role.
    """
    try:
        restore_info = backup_service.restore_backup(
            backup_name=request.backup_name,
            restore_database=request.restore_database,
            restore_files=request.restore_files
        )
        
        return {
            'message': 'Backup restored successfully',
            'restore': restore_info
        }
    except SecurityError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.get("/backup/list")
async def list_backups(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    backup_service: BackupService = Depends(get_backup_service)
):
    """
    List all available backups.
    
    Returns list of backups with metadata.
    
    Requires admin role.
    """
    try:
        backups = backup_service.list_backups()
        return {
            'backups': backups,
            'count': len(backups)
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list backups: {str(e)}"
        )


@router.delete("/backup/{backup_name}")
async def delete_backup(
    backup_name: str,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    backup_service: BackupService = Depends(get_backup_service)
):
    """
    Delete a backup.
    
    Permanently removes backup archive.
    
    Requires admin role.
    """
    try:
        success = backup_service.delete_backup(backup_name)
        if success:
            return {'message': f'Backup {backup_name} deleted successfully'}
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Backup {backup_name} not found'
            )
    except SecurityError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/compliance/hipaa")
async def validate_hipaa_compliance(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    hipaa_service: HIPAAComplianceService = Depends(get_hipaa_service)
):
    """
    Validate HIPAA compliance.
    
    Checks encryption, access controls, audit logging, and backups.
    
    Requires admin role.
    """
    try:
        validation_results = hipaa_service.validate_compliance()
        return validation_results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to validate compliance: {str(e)}"
        )


@router.post("/alerts/generate")
async def generate_alert(
    request: GenerateAlertRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    alert_service: SecurityAlertService = Depends(get_alert_service)
):
    """
    Generate security alert.
    
    Creates alert for security events and suspicious activities.
    
    Requires admin role.
    """
    try:
        alert = alert_service.generate_alert(
            alert_type=request.alert_type,
            severity=request.severity,
            message=request.message,
            details=request.details
        )
        
        return {
            'message': 'Alert generated successfully',
            'alert': alert
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate alert: {str(e)}"
        )


@router.get("/status")
async def get_security_status(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    security_service: SecurityInfrastructureService = Depends(get_security_infrastructure_service)
):
    """
    Get comprehensive security status.
    
    Returns HIPAA compliance, backup status, and alert system status.
    
    Requires admin role.
    """
    try:
        status_info = security_service.get_security_status()
        return status_info
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get security status: {str(e)}"
        )
