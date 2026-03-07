"""
Patient management API endpoints.

This module provides RESTful API endpoints for patient CRUD operations
with comprehensive validation, security, and HIPAA compliance.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field, validator
import uuid

from app.core.database import get_db
from app.api.dependencies import get_current_user, require_permission
from app.models.user import User
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.services.patient_service import (
    get_patient_service, PatientService, PatientValidationError,
    PatientNotFoundError, PatientAlreadyExistsError
)
from app.services.rbac_service import Permission, ResourceType

router = APIRouter(prefix="/patients", tags=["patients"])


# Pydantic models for request/response

class PatientCreateRequest(BaseModel):
    """Request model for patient creation."""
    full_name: str = Field(..., min_length=1, max_length=200, description="Patient's full name")
    date_of_birth: str = Field(..., description="Date of birth in YYYY-MM-DD format")
    age: int = Field(..., ge=0, le=150, description="Patient's age")
    marital_status: str = Field(..., description="Marital status")
    employment_status: str = Field(..., description="Employment status")
    phone: Optional[str] = Field(None, max_length=20, description="Phone number")
    email: Optional[str] = Field(None, max_length=255, description="Email address")
    address: Optional[str] = Field(None, max_length=500, description="Home address")
    emergency_contact_name: Optional[str] = Field(None, max_length=200, description="Emergency contact name")
    emergency_contact_phone: Optional[str] = Field(None, max_length=20, description="Emergency contact phone")
    medical_history: Optional[str] = Field(None, max_length=2000, description="Medical history")
    current_medications: Optional[str] = Field(None, max_length=1000, description="Current medications")
    allergies: Optional[str] = Field(None, max_length=1000, description="Known allergies")
    consent_research: bool = Field(False, description="Consent for research participation")
    consent_data_sharing: bool = Field(False, description="Consent for data sharing")
    privacy_level: str = Field("standard", description="Privacy level (standard, high, maximum)")
    
    @validator("marital_status")
    def validate_marital_status(cls, v):
        valid_statuses = [status.value for status in MaritalStatus]
        if v not in valid_statuses:
            raise ValueError(f"Marital status must be one of: {valid_statuses}")
        return v
    
    @validator("employment_status")
    def validate_employment_status(cls, v):
        valid_statuses = [status.value for status in EmploymentStatus]
        if v not in valid_statuses:
            raise ValueError(f"Employment status must be one of: {valid_statuses}")
        return v
    
    @validator("privacy_level")
    def validate_privacy_level(cls, v):
        valid_levels = ["standard", "high", "maximum"]
        if v not in valid_levels:
            raise ValueError(f"Privacy level must be one of: {valid_levels}")
        return v
    
    @validator("date_of_birth")
    def validate_date_of_birth(cls, v):
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return v
        except ValueError:
            raise ValueError("Date of birth must be in YYYY-MM-DD format")


class PatientUpdateRequest(BaseModel):
    """Request model for patient updates."""
    full_name: Optional[str] = Field(None, min_length=1, max_length=200)
    date_of_birth: Optional[str] = Field(None, description="Date of birth in YYYY-MM-DD format")
    age: Optional[int] = Field(None, ge=0, le=150)
    marital_status: Optional[str] = None
    employment_status: Optional[str] = None
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    address: Optional[str] = Field(None, max_length=500)
    emergency_contact_name: Optional[str] = Field(None, max_length=200)
    emergency_contact_phone: Optional[str] = Field(None, max_length=20)
    medical_history: Optional[str] = Field(None, max_length=2000)
    current_medications: Optional[str] = Field(None, max_length=1000)
    allergies: Optional[str] = Field(None, max_length=1000)
    consent_research: Optional[bool] = None
    consent_data_sharing: Optional[bool] = None
    privacy_level: Optional[str] = None
    
    @validator("marital_status")
    def validate_marital_status(cls, v):
        if v is not None:
            valid_statuses = [status.value for status in MaritalStatus]
            if v not in valid_statuses:
                raise ValueError(f"Marital status must be one of: {valid_statuses}")
        return v
    
    @validator("employment_status")
    def validate_employment_status(cls, v):
        if v is not None:
            valid_statuses = [status.value for status in EmploymentStatus]
            if v not in valid_statuses:
                raise ValueError(f"Employment status must be one of: {valid_statuses}")
        return v
    
    @validator("privacy_level")
    def validate_privacy_level(cls, v):
        if v is not None:
            valid_levels = ["standard", "high", "maximum"]
            if v not in valid_levels:
                raise ValueError(f"Privacy level must be one of: {valid_levels}")
        return v
    
    @validator("date_of_birth")
    def validate_date_of_birth(cls, v):
        if v is not None:
            try:
                datetime.strptime(v, "%Y-%m-%d")
                return v
            except ValueError:
                raise ValueError("Date of birth must be in YYYY-MM-DD format")
        return v


class PatientResponse(BaseModel):
    """Response model for patient data."""
    id: str
    full_name: str
    date_of_birth: str
    age: int
    marital_status: str
    employment_status: str
    phone: Optional[str]
    email: Optional[str]
    address: Optional[str]
    emergency_contact_name: Optional[str]
    emergency_contact_phone: Optional[str]
    medical_history: Optional[str]
    current_medications: Optional[str]
    allergies: Optional[str]
    consent_research: bool
    consent_data_sharing: bool
    privacy_level: str
    created_at: datetime
    updated_at: datetime
    analysis_count: int
    latest_analysis_date: Optional[datetime]
    
    class Config:
        from_attributes = True
        
    @classmethod
    def from_patient(cls, patient: Patient) -> "PatientResponse":
        """Create response from patient model with proper decryption."""
        from app.core.security import security_manager
        
        # Helper function to decrypt field value
        def decrypt_field(field_value):
            """Decrypt a field if it's encrypted."""
            if not field_value:
                return field_value
            
            # If it's already a plain string (not encrypted), return it
            if isinstance(field_value, str):
                # Check if it looks like encrypted data (Fernet tokens start with 'gAAAAA' in base64)
                if field_value.startswith('Z0FBQUFB') or field_value.startswith('gAAAAA'):
                    # It's encrypted, decrypt it
                    try:
                        return security_manager.decrypt_data(field_value)
                    except Exception as e:
                        # If decryption fails, return empty string
                        return ""
                else:
                    # It's already decrypted or plain text
                    return field_value
            return field_value
        
        # Handle consent fields
        def decrypt_bool_field(field_value):
            """Decrypt a boolean field."""
            if isinstance(field_value, bool):
                return field_value
            if not field_value:
                return False
            try:
                decrypted = security_manager.decrypt_data(field_value)
                return decrypted.lower() == 'true'
            except:
                return False
        
        # Try to get analysis data, but default to 0/None if not available
        try:
            analysis_count = patient.analysis_count
        except:
            analysis_count = 0
        
        try:
            latest_analysis_date = patient.latest_analysis_date
        except:
            latest_analysis_date = None
        
        return cls(
            id=str(patient.id),
            full_name=decrypt_field(patient.full_name),
            date_of_birth=decrypt_field(patient.date_of_birth),
            age=patient.age,
            marital_status=patient.marital_status.value,
            employment_status=patient.employment_status.value,
            phone=decrypt_field(patient.phone),
            email=decrypt_field(patient.email),
            address=decrypt_field(patient.address),
            emergency_contact_name=decrypt_field(patient.emergency_contact_name),
            emergency_contact_phone=decrypt_field(patient.emergency_contact_phone),
            medical_history=decrypt_field(patient.medical_history),
            current_medications=decrypt_field(patient.current_medications),
            allergies=decrypt_field(patient.allergies),
            consent_research=decrypt_bool_field(patient.consent_research),
            consent_data_sharing=decrypt_bool_field(patient.consent_data_sharing),
            privacy_level=patient.privacy_level,
            created_at=patient.created_at,
            updated_at=patient.updated_at,
            analysis_count=analysis_count,
            latest_analysis_date=latest_analysis_date
        )


class PatientSearchRequest(BaseModel):
    """Request model for patient search."""
    min_age: Optional[int] = Field(None, ge=0, le=150)
    max_age: Optional[int] = Field(None, ge=0, le=150)
    marital_status: Optional[str] = None
    employment_status: Optional[str] = None
    privacy_level: Optional[str] = None
    created_by: Optional[str] = None
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None
    
    @validator("marital_status")
    def validate_marital_status(cls, v):
        if v is not None:
            valid_statuses = [status.value for status in MaritalStatus]
            if v not in valid_statuses:
                raise ValueError(f"Marital status must be one of: {valid_statuses}")
        return v
    
    @validator("employment_status")
    def validate_employment_status(cls, v):
        if v is not None:
            valid_statuses = [status.value for status in EmploymentStatus]
            if v not in valid_statuses:
                raise ValueError(f"Employment status must be one of: {valid_statuses}")
        return v


class PatientListResponse(BaseModel):
    """Response model for patient list."""
    patients: List[PatientResponse]
    total_count: int
    page: int
    page_size: int
    total_pages: int


class AnalysisHistoryResponse(BaseModel):
    """Response model for analysis history."""
    id: str
    type: str
    created_at: datetime
    depression_score: Optional[float]
    severity_level: Optional[str]
    model_version: Optional[str]


# API Endpoints

@router.post("/", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    patient_data: PatientCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.CREATE_PATIENT, ResourceType.PATIENT))
):
    """
    Create a new patient.
    
    Requires 'patients:create' permission.
    """
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Create patient
        patient = patient_service.create_patient(
            patient_data=patient_data.dict(),
            created_by_user_id=str(current_user.id),
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        return PatientResponse.from_patient(patient)
        
    except PatientAlreadyExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except PatientValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create patient"
        )


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.READ_PATIENT, ResourceType.PATIENT))
):
    """
    Get patient by ID.
    
    Requires 'patients:read' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(patient_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID format"
        )
    
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Get patient
        patient = patient_service.get_patient_by_id(
            patient_id=patient_id,
            user_id=str(current_user.id),
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found or access denied"
            )
        
        return PatientResponse.from_patient(patient)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve patient"
        )


@router.put("/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: str,
    update_data: PatientUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.UPDATE_PATIENT, ResourceType.PATIENT))
):
    """
    Update patient information.
    
    Requires 'patients:update' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(patient_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID format"
        )
    
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Filter out None values
        update_dict = {k: v for k, v in update_data.dict().items() if v is not None}
        
        if not update_dict:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )
        
        # Update patient
        patient = patient_service.update_patient(
            patient_id=patient_id,
            update_data=update_dict,
            user_id=str(current_user.id),
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found or access denied"
            )
        
        return PatientResponse.from_patient(patient)
        
    except PatientNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found or access denied"
        )
    except PatientValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update patient"
        )


@router.delete("/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_patient(
    patient_id: str,
    request: Request,
    hard_delete: bool = Query(False, description="Permanently delete patient (use with caution)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.DELETE_PATIENT, ResourceType.PATIENT))
):
    """
    Delete patient (soft delete by default).
    
    Requires 'patients:delete' permission.
    Use hard_delete=true for permanent deletion (admin only).
    """
    try:
        # Validate UUID format
        uuid.UUID(patient_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID format"
        )
    
    # Hard delete requires admin role
    if hard_delete and current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hard delete requires admin privileges"
        )
    
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Delete patient
        success = patient_service.delete_patient(
            patient_id=patient_id,
            user_id=str(current_user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            hard_delete=hard_delete
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found or access denied"
            )
        
    except PatientNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found or access denied"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete patient"
        )


@router.get("/", response_model=PatientListResponse)
async def search_patients(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=1000, description="Number of results per page"),
    min_age: Optional[int] = Query(None, ge=0, le=150, description="Minimum age filter"),
    max_age: Optional[int] = Query(None, ge=0, le=150, description="Maximum age filter"),
    marital_status: Optional[str] = Query(None, description="Marital status filter"),
    employment_status: Optional[str] = Query(None, description="Employment status filter"),
    privacy_level: Optional[str] = Query(None, description="Privacy level filter"),
    created_by: Optional[str] = Query(None, description="Created by user ID filter"),
    created_after: Optional[datetime] = Query(None, description="Created after date filter"),
    created_before: Optional[datetime] = Query(None, description="Created before date filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.READ_PATIENT, ResourceType.PATIENT))
):
    """
    Search patients with filtering and pagination.
    
    Requires 'patients:read' permission.
    """
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Build search criteria
        search_criteria = {}
        if min_age is not None:
            search_criteria["min_age"] = min_age
        if max_age is not None:
            search_criteria["max_age"] = max_age
        if marital_status:
            search_criteria["marital_status"] = marital_status
        if employment_status:
            search_criteria["employment_status"] = employment_status
        if privacy_level:
            search_criteria["privacy_level"] = privacy_level
        if created_by:
            search_criteria["created_by"] = created_by
        if created_after:
            search_criteria["created_after"] = created_after
        if created_before:
            search_criteria["created_before"] = created_before
        
        # Search patients - don't decrypt in service, we'll do it in API
        patients, total_count = patient_service.search_patients(
            user_id=str(current_user.id),
            search_criteria=search_criteria if search_criteria else None,
            page=page,
            page_size=page_size,
            ip_address=ip_address,
            user_agent=user_agent,
            decrypt_data=False  # Don't decrypt in service
        )
        
        # Convert to response models (this will handle decryption)
        patient_responses = [PatientResponse.from_patient(patient) for patient in patients]
        
        # Calculate total pages
        total_pages = (total_count + page_size - 1) // page_size
        
        return PatientListResponse(
            patients=patient_responses,
            total_count=total_count,
            page=page,
            page_size=page_size,
            total_pages=total_pages
        )
        
    except Exception as e:
        logger.error("search_patients_error", error=str(e), error_type=type(e).__name__)
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search patients: {str(e)}"
        )


@router.get("/{patient_id}/analysis-history", response_model=List[AnalysisHistoryResponse])
async def get_patient_analysis_history(
    patient_id: str,
    request: Request,
    limit: Optional[int] = Query(None, ge=1, le=100, description="Maximum number of analyses to return"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_permission(Permission.READ_PATIENT, ResourceType.PATIENT))
):
    """
    Get chronologically ordered analysis history for a patient.
    
    Requires 'patients:read' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(patient_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid patient ID format"
        )
    
    try:
        patient_service = get_patient_service(db)
        
        # Get client information
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
        
        # Get analysis history
        analysis_history = patient_service.get_patient_analysis_history(
            patient_id=patient_id,
            user_id=str(current_user.id),
            limit=limit,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        # Convert to response models
        return [
            AnalysisHistoryResponse(
                id=str(analysis["id"]),
                type=analysis["type"],
                created_at=analysis["created_at"],
                depression_score=analysis.get("depression_score"),
                severity_level=analysis.get("severity_level"),
                model_version=analysis.get("model_version")
            )
            for analysis in analysis_history
        ]
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve analysis history"
        )