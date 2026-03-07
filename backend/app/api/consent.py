"""
Consent Management API endpoints.

Provides REST API for consent management including:
- Grant consent
- Revoke consent
- Check consent status
- Get all consent statuses

Implements Requirements 6.3 - Explicit Consent
"""

from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import get_current_user
from app.models.user import User
from app.services.consent_service import (
    get_consent_service,
    ConsentService,
    ConsentType,
    ConsentError
)

router = APIRouter(prefix="/api/consent", tags=["consent"])


# Request/Response Models
class ConsentGrantRequest(BaseModel):
    """Request to grant consent."""
    patient_id: str = Field(..., description="Patient UUID")
    consent_type: ConsentType = Field(..., description="Type of consent")
    purpose: str = Field(..., description="Purpose of consent")
    expiry_date: Optional[datetime] = Field(None, description="Optional expiry date")


class ConsentRevokeRequest(BaseModel):
    """Request to revoke consent."""
    patient_id: str = Field(..., description="Patient UUID")
    consent_type: ConsentType = Field(..., description="Type of consent")
    reason: str = Field(..., description="Reason for revocation")


class ConsentCheckRequest(BaseModel):
    """Request to check consent."""
    patient_id: str = Field(..., description="Patient UUID")
    consent_type: ConsentType = Field(..., description="Type of consent")


class ConsentStatusResponse(BaseModel):
    """Response with consent status."""
    patient_id: str
    consent_status: dict


class ConsentOperationResponse(BaseModel):
    """Response for consent operations."""
    success: bool
    message: str
    patient_id: str
    consent_type: str


@router.post("/grant", response_model=ConsentOperationResponse)
async def grant_consent(
    request: ConsentGrantRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    consent_service: ConsentService = Depends(get_consent_service)
):
    """
    Grant consent for a specific purpose.
    
    Requires authentication. Logs consent grant event for audit trail.
    """
    try:
        success = consent_service.grant_consent(
            patient_id=request.patient_id,
            consent_type=request.consent_type,
            granted_by_user_id=str(current_user.id),
            purpose=request.purpose,
            expiry_date=request.expiry_date,
            db=db
        )
        
        return ConsentOperationResponse(
            success=success,
            message=f"Consent granted for {request.consent_type.value}",
            patient_id=request.patient_id,
            consent_type=request.consent_type.value
        )
        
    except ConsentError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to grant consent: {str(e)}"
        )


@router.post("/revoke", response_model=ConsentOperationResponse)
async def revoke_consent(
    request: ConsentRevokeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    consent_service: ConsentService = Depends(get_consent_service)
):
    """
    Revoke previously granted consent.
    
    Requires authentication. Logs consent revocation event for audit trail.
    """
    try:
        success = consent_service.revoke_consent(
            patient_id=request.patient_id,
            consent_type=request.consent_type,
            revoked_by_user_id=str(current_user.id),
            reason=request.reason,
            db=db
        )
        
        return ConsentOperationResponse(
            success=success,
            message=f"Consent revoked for {request.consent_type.value}",
            patient_id=request.patient_id,
            consent_type=request.consent_type.value
        )
        
    except ConsentError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to revoke consent: {str(e)}"
        )


@router.post("/check", response_model=dict)
async def check_consent(
    request: ConsentCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    consent_service: ConsentService = Depends(get_consent_service)
):
    """
    Check if consent is granted for a specific purpose.
    
    Requires authentication.
    """
    try:
        has_consent = consent_service.check_consent(
            patient_id=request.patient_id,
            consent_type=request.consent_type,
            db=db
        )
        
        return {
            'patient_id': request.patient_id,
            'consent_type': request.consent_type.value,
            'has_consent': has_consent
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to check consent: {str(e)}"
        )


@router.get("/status/{patient_id}", response_model=ConsentStatusResponse)
async def get_consent_status(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    consent_service: ConsentService = Depends(get_consent_service)
):
    """
    Get all consent statuses for a patient.
    
    Requires authentication.
    """
    try:
        consent_status = consent_service.get_consent_status(
            patient_id=patient_id,
            db=db
        )
        
        return ConsentStatusResponse(
            patient_id=patient_id,
            consent_status=consent_status
        )
        
    except ConsentError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get consent status: {str(e)}"
        )
