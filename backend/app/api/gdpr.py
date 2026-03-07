"""
GDPR Compliance API endpoints.

Provides REST API for GDPR operations including:
- Right to deletion
- Right to data portability (export)
- Right to rectification
- Data retention policies

Implements Requirements 6.4 - GDPR Compliance
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import get_current_user, require_role
from app.models.user import User, UserRole
from app.services.gdpr_service import (
    get_gdpr_service,
    GDPRService,
    GDPRError
)

router = APIRouter(prefix="/api/gdpr", tags=["gdpr"])


# Request/Response Models
class DeletePatientRequest(BaseModel):
    """Request to delete patient data."""
    patient_id: str = Field(..., description="Patient UUID")
    reason: str = Field(..., description="Reason for deletion")
    hard_delete: bool = Field(False, description="Permanent deletion if True")


class ExportPatientRequest(BaseModel):
    """Request to export patient data."""
    patient_id: str = Field(..., description="Patient UUID")
    include_analyses: bool = Field(True, description="Include analysis results")


class RectifyPatientRequest(BaseModel):
    """Request to rectify patient data."""
    patient_id: str = Field(..., description="Patient UUID")
    updates: Dict[str, Any] = Field(..., description="Fields to update")


class RetentionPolicyRequest(BaseModel):
    """Request to apply data retention policy."""
    retention_days: int = Field(2555, description="Days to retain data (default 7 years)")
    dry_run: bool = Field(True, description="Only report what would be deleted")


class DeletePatientResponse(BaseModel):
    """Response for patient deletion."""
    patient_id: str
    deletion_type: str
    deleted_at: str
    text_analyses_deleted: int
    voice_analyses_deleted: int
    total_records_affected: int


class RectifyPatientResponse(BaseModel):
    """Response for patient rectification."""
    patient_id: str
    updated_fields: list
    updated_at: str


@router.post("/delete", response_model=DeletePatientResponse)
async def delete_patient_data(
    request: DeletePatientRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    gdpr_service: GDPRService = Depends(get_gdpr_service)
):
    """
    Delete patient data (GDPR right to deletion).
    
    Soft delete by default, hard delete if specified.
    Cascades to all related analyses.
    
    Requires authentication. Admin role required for hard delete.
    """
    # Require admin role for hard delete
    if request.hard_delete and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required for permanent deletion"
        )
    
    try:
        result = gdpr_service.delete_patient_data(
            patient_id=request.patient_id,
            requested_by_user_id=str(current_user.id),
            reason=request.reason,
            hard_delete=request.hard_delete,
            db=db
        )
        
        return DeletePatientResponse(**result)
        
    except GDPRError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete patient data: {str(e)}"
        )


@router.post("/export")
async def export_patient_data(
    request: ExportPatientRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    gdpr_service: GDPRService = Depends(get_gdpr_service)
):
    """
    Export patient data (GDPR right to data portability).
    
    Returns complete patient data including analyses if requested.
    
    Requires authentication.
    """
    try:
        export_data = gdpr_service.export_patient_data(
            patient_id=request.patient_id,
            requested_by_user_id=str(current_user.id),
            include_analyses=request.include_analyses,
            db=db
        )
        
        return JSONResponse(content=export_data)
        
    except GDPRError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export patient data: {str(e)}"
        )


@router.post("/rectify", response_model=RectifyPatientResponse)
async def rectify_patient_data(
    request: RectifyPatientRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    gdpr_service: GDPRService = Depends(get_gdpr_service)
):
    """
    Update patient data (GDPR right to rectification).
    
    Allows updating patient information with proper audit logging.
    
    Requires authentication.
    """
    try:
        result = gdpr_service.rectify_patient_data(
            patient_id=request.patient_id,
            requested_by_user_id=str(current_user.id),
            updates=request.updates,
            db=db
        )
        
        return RectifyPatientResponse(**result)
        
    except GDPRError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to rectify patient data: {str(e)}"
        )


@router.post("/retention-policy")
async def apply_retention_policy(
    request: RetentionPolicyRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
    gdpr_service: GDPRService = Depends(get_gdpr_service)
):
    """
    Apply data retention policy.
    
    Deletes patient records older than retention period.
    Dry run by default to preview what would be deleted.
    
    Requires admin role.
    """
    try:
        result = gdpr_service.apply_data_retention_policy(
            retention_days=request.retention_days,
            dry_run=request.dry_run,
            db=db
        )
        
        return JSONResponse(content=result)
        
    except GDPRError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to apply retention policy: {str(e)}"
        )
