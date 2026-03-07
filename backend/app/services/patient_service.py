"""
Patient management service for Depression Analysis CRM.

This service provides comprehensive patient CRUD operations with
encryption, validation, and HIPAA compliance for clinical data management.
"""

import uuid
from datetime import datetime, date
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_, or_, desc, func
import structlog
from email_validator import validate_email, EmailNotValidError

from app.core.config import settings
from app.core.security import security_manager
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User
from app.services.audit_service import get_audit_service
from app.services.database_service import get_database_service

logger = structlog.get_logger()


class PatientValidationError(Exception):
    """Raised when patient data validation fails."""
    pass


class PatientNotFoundError(Exception):
    """Raised when patient is not found."""
    pass


class PatientAlreadyExistsError(Exception):
    """Raised when attempting to create a duplicate patient."""
    pass


class PatientService:
    """
    Comprehensive patient management service.
    
    Provides secure CRUD operations for patient data with encryption,
    validation, and comprehensive audit logging for HIPAA compliance.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.security = security_manager
        self.audit = get_audit_service(db)
        self.db_service = get_database_service(db, self.audit)
    
    def create_patient(
        self,
        patient_data: Dict[str, Any],
        created_by_user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Patient:
        """
        Create a new patient with comprehensive validation and encryption.
        
        Args:
            patient_data: Patient information dictionary
            created_by_user_id: ID of user creating the patient
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            Patient: Created patient object
            
        Raises:
            PatientValidationError: If patient data is invalid
            PatientAlreadyExistsError: If patient already exists
        """
        try:
            # Validate required fields
            self._validate_patient_data(patient_data)
            
            # Check if user exists and has permission
            creating_user = self.db_service.get_user_by_id(created_by_user_id)
            if not creating_user:
                raise PatientValidationError("Creating user not found")
            
            # Check for duplicate patient (by full name and date of birth)
            existing_patient = self._find_duplicate_patient(
                patient_data.get("full_name"),
                patient_data.get("date_of_birth")
            )
            if existing_patient:
                self.audit.log_patient_access(
                    action="patient_creation_failed",
                    patient_id=str(existing_patient.id),
                    user_id=created_by_user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={"reason": "duplicate_patient"}
                )
                raise PatientAlreadyExistsError("Patient with same name and date of birth already exists")
            
            # Generate unique patient ID
            patient_id = uuid.uuid4()
            
            # Encrypt sensitive fields
            encrypted_data = self._encrypt_patient_data(patient_data)
            
            # Create patient record
            patient = Patient(
                id=patient_id,
                full_name=encrypted_data["full_name"],
                date_of_birth=encrypted_data["date_of_birth"],
                age=patient_data["age"],
                marital_status=MaritalStatus(patient_data["marital_status"]),
                employment_status=EmploymentStatus(patient_data["employment_status"]),
                phone=encrypted_data.get("phone"),
                email=encrypted_data.get("email"),
                address=encrypted_data.get("address"),
                emergency_contact_name=encrypted_data.get("emergency_contact_name"),
                emergency_contact_phone=encrypted_data.get("emergency_contact_phone"),
                medical_history=encrypted_data.get("medical_history"),
                current_medications=encrypted_data.get("current_medications"),
                allergies=encrypted_data.get("allergies"),
                consent_research=self.security.encrypt_data(str(patient_data.get("consent_research", False))),
                consent_data_sharing=self.security.encrypt_data(str(patient_data.get("consent_data_sharing", False))),
                privacy_level=patient_data.get("privacy_level", "standard"),
                created_by=uuid.UUID(created_by_user_id) if isinstance(created_by_user_id, str) else created_by_user_id,
                is_deleted=self.security.encrypt_data("false")
            )
            
            # Save to database
            self.db.add(patient)
            self.db.commit()
            self.db.refresh(patient)
            
            # Log patient creation
            self.audit.log_patient_access(
                action="patient_created",
                patient_id=str(patient.id),
                user_id=created_by_user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={
                    "age": patient_data["age"],
                    "marital_status": patient_data["marital_status"],
                    "employment_status": patient_data["employment_status"],
                    "privacy_level": patient_data.get("privacy_level", "standard")
                }
            )
            
            logger.info(
                "Patient created successfully",
                patient_id=str(patient.id),
                created_by=created_by_user_id,
                age=patient_data["age"]
            )
            
            return patient
            
        except (PatientValidationError, PatientAlreadyExistsError):
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Patient creation failed", exc_info=e)
            raise PatientValidationError(f"Patient creation failed: {str(e)}")
    
    def get_patient_by_id(
        self,
        patient_id: str,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        decrypt_data: bool = True
    ) -> Optional[Patient]:
        """
        Retrieve patient by ID with access control and audit logging.
        
        Args:
            patient_id: Patient UUID
            user_id: ID of user requesting patient data
            ip_address: Client IP address
            user_agent: Client user agent
            decrypt_data: Whether to decrypt sensitive fields
            
        Returns:
            Optional[Patient]: Patient object if found and accessible
        """
        try:
            # Get patient from database - we'll check is_deleted after decryption
            patient = self.db.query(Patient).filter(
                Patient.id == (uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id)
            ).first()
            
            if not patient:
                self.audit.log_patient_access(
                    action="patient_access_failed",
                    patient_id=patient_id,
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={"reason": "patient_not_found"}
                )
                return None
            
            # Check if patient is deleted by decrypting the is_deleted field
            try:
                is_deleted_decrypted = self.security.decrypt_data(patient.is_deleted)
                if is_deleted_decrypted.lower() == "true":
                    self.audit.log_patient_access(
                        action="patient_access_failed",
                        patient_id=patient_id,
                        user_id=user_id,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        details={"reason": "patient_deleted"}
                    )
                    return None
            except Exception as e:
                logger.warning(f"Failed to decrypt is_deleted field for patient {patient_id}", exc_info=e)
                # If we can't decrypt, assume not deleted for safety
                pass
            
            # Check access permissions (implement based on your RBAC rules)
            if not self._check_patient_access_permission(patient, user_id):
                self.audit.log_patient_access(
                    action="patient_access_denied",
                    patient_id=patient_id,
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    details={"reason": "insufficient_permissions"}
                )
                return None
            
            # Log patient access
            self.audit.log_patient_access(
                action="patient_accessed",
                patient_id=patient_id,
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True
            )
            
            # Decrypt sensitive data if requested
            if decrypt_data:
                self._decrypt_patient_data(patient)
            
            return patient
            
        except Exception as e:
            logger.error("Patient retrieval failed", exc_info=e, patient_id=patient_id)
            return None
    
    def update_patient(
        self,
        patient_id: str,
        update_data: Dict[str, Any],
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Optional[Patient]:
        """
        Update patient information with validation and audit logging.
        
        Args:
            patient_id: Patient UUID
            update_data: Dictionary of fields to update
            user_id: ID of user updating patient
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            Optional[Patient]: Updated patient object
            
        Raises:
            PatientValidationError: If update data is invalid
            PatientNotFoundError: If patient doesn't exist
        """
        try:
            # Get existing patient
            patient = self.get_patient_by_id(
                patient_id, user_id, ip_address, user_agent, decrypt_data=False
            )
            if not patient:
                raise PatientNotFoundError("Patient not found or access denied")
            
            # Validate update data
            self._validate_patient_update_data(update_data)
            
            # Track changes for audit
            changes = {}
            
            # Update non-encrypted fields
            for field in ["age", "marital_status", "employment_status", "privacy_level"]:
                if field in update_data:
                    old_value = getattr(patient, field)
                    new_value = update_data[field]
                    
                    if field in ["marital_status", "employment_status"]:
                        if field == "marital_status":
                            new_value = MaritalStatus(new_value)
                        else:
                            new_value = EmploymentStatus(new_value)
                    
                    if old_value != new_value:
                        changes[field] = {"old": str(old_value), "new": str(new_value)}
                        setattr(patient, field, new_value)
            
            # Update encrypted fields
            encrypted_fields = [
                "full_name", "date_of_birth", "phone", "email", "address",
                "emergency_contact_name", "emergency_contact_phone",
                "medical_history", "current_medications", "allergies"
            ]
            
            for field in encrypted_fields:
                if field in update_data:
                    new_encrypted_value = self.security.encrypt_data(str(update_data[field]))
                    old_encrypted_value = getattr(patient, field)
                    
                    if old_encrypted_value != new_encrypted_value:
                        changes[field] = {"updated": True}  # Don't log actual values for security
                        setattr(patient, field, new_encrypted_value)
            
            # Update consent fields
            for field in ["consent_research", "consent_data_sharing"]:
                if field in update_data:
                    new_encrypted_value = self.security.encrypt_data(str(update_data[field]))
                    old_encrypted_value = getattr(patient, field)
                    
                    if old_encrypted_value != new_encrypted_value:
                        changes[field] = {"updated": True}
                        setattr(patient, field, new_encrypted_value)
            
            # Update timestamp
            patient.updated_at = datetime.utcnow()
            
            # Save changes
            if changes:
                self.db.commit()
                self.db.refresh(patient)
                
                # Log patient update
                self.audit.log_patient_access(
                    action="patient_updated",
                    patient_id=patient_id,
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    consent_verified=True,
                    details={
                        "fields_updated": list(changes.keys()),
                        "change_count": len(changes)
                    }
                )
                
                logger.info(
                    "Patient updated successfully",
                    patient_id=patient_id,
                    updated_by=user_id,
                    fields_updated=list(changes.keys())
                )
            
            return patient
            
        except (PatientValidationError, PatientNotFoundError):
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Patient update failed", exc_info=e, patient_id=patient_id)
            raise PatientValidationError(f"Patient update failed: {str(e)}")
    
    def delete_patient(
        self,
        patient_id: str,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        hard_delete: bool = False
    ) -> bool:
        """
        Delete patient (soft delete by default for GDPR compliance).
        
        Args:
            patient_id: Patient UUID
            user_id: ID of user deleting patient
            ip_address: Client IP address
            user_agent: Client user agent
            hard_delete: Whether to permanently delete (use with caution)
            
        Returns:
            bool: True if deletion was successful
            
        Raises:
            PatientNotFoundError: If patient doesn't exist
        """
        try:
            # Get existing patient
            patient = self.get_patient_by_id(
                patient_id, user_id, ip_address, user_agent, decrypt_data=False
            )
            if not patient:
                raise PatientNotFoundError("Patient not found or access denied")
            
            if hard_delete:
                # Permanent deletion (use with extreme caution)
                self.db.delete(patient)
                action = "patient_hard_deleted"
            else:
                # Soft delete for GDPR compliance
                patient.deleted_at = datetime.utcnow()
                patient.is_deleted = self.security.encrypt_data("true")
                action = "patient_soft_deleted"
            
            self.db.commit()
            
            # Log patient deletion
            self.audit.log_patient_access(
                action=action,
                patient_id=patient_id,
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "hard_delete": hard_delete,
                    "analysis_count": patient.analysis_count
                }
            )
            
            logger.info(
                "Patient deleted successfully",
                patient_id=patient_id,
                deleted_by=user_id,
                hard_delete=hard_delete
            )
            
            return True
            
        except PatientNotFoundError:
            raise
        except Exception as e:
            self.db.rollback()
            logger.error("Patient deletion failed", exc_info=e, patient_id=patient_id)
            return False
    
    def search_patients(
        self,
        user_id: str,
        search_criteria: Optional[Dict[str, Any]] = None,
        page: int = 1,
        page_size: int = 20,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        decrypt_data: bool = False  # Changed default to False
    ) -> Tuple[List[Patient], int]:
        """
        Search patients with filtering and pagination.
        
        Args:
            user_id: ID of user performing search
            search_criteria: Dictionary of search filters
            page: Page number (1-based)
            page_size: Number of results per page
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            Tuple[List[Patient], int]: (patients, total_count)
        """
        try:
            # Base query for all patients - we'll filter deleted ones in Python
            # Eagerly load relationships needed for analysis_count and latest_analysis_date
            query = self.db.query(Patient).options(
                joinedload(Patient.text_analyses),
                joinedload(Patient.voice_analyses)
            )
            
            # Apply search filters
            if search_criteria:
                # Age range filter
                if "min_age" in search_criteria:
                    query = query.filter(Patient.age >= search_criteria["min_age"])
                if "max_age" in search_criteria:
                    query = query.filter(Patient.age <= search_criteria["max_age"])
                
                # Marital status filter
                if "marital_status" in search_criteria:
                    query = query.filter(Patient.marital_status == MaritalStatus(search_criteria["marital_status"]))
                
                # Employment status filter
                if "employment_status" in search_criteria:
                    query = query.filter(Patient.employment_status == EmploymentStatus(search_criteria["employment_status"]))
                
                # Privacy level filter
                if "privacy_level" in search_criteria:
                    query = query.filter(Patient.privacy_level == search_criteria["privacy_level"])
                
                # Created by filter
                if "created_by" in search_criteria:
                    query = query.filter(Patient.created_by == (uuid.UUID(search_criteria["created_by"]) if isinstance(search_criteria["created_by"], str) else search_criteria["created_by"]))
                
                # Date range filters
                if "created_after" in search_criteria:
                    query = query.filter(Patient.created_at >= search_criteria["created_after"])
                if "created_before" in search_criteria:
                    query = query.filter(Patient.created_at <= search_criteria["created_before"])
            
            # Apply access control filters based on user role
            query = self._apply_patient_access_filters(query, user_id)
            
            # Apply pagination and ordering
            offset = (page - 1) * page_size
            all_patients = query.order_by(desc(Patient.created_at)).all()
            
            # Filter out deleted patients by decrypting is_deleted field
            active_patients = []
            for patient in all_patients:
                try:
                    is_deleted_decrypted = self.security.decrypt_data(patient.is_deleted)
                    if is_deleted_decrypted.lower() != "true":
                        active_patients.append(patient)
                except Exception as e:
                    logger.warning(f"Failed to decrypt is_deleted for patient {patient.id}", exc_info=e)
                    # If we can't decrypt, assume not deleted for safety
                    active_patients.append(patient)
            
            # Apply researcher filtering if needed
            user = self.db_service.get_user_by_id(user_id)
            if user and user.role.value == "researcher":
                # Filter patients with research consent
                researcher_patients = []
                for patient in active_patients:
                    try:
                        consent_decrypted = self.security.decrypt_data(patient.consent_research)
                        if consent_decrypted.lower() == "true":
                            researcher_patients.append(patient)
                    except Exception as e:
                        logger.warning(f"Failed to decrypt consent_research for patient {patient.id}", exc_info=e)
                        # If we can't decrypt, don't include for researcher
                        pass
                active_patients = researcher_patients
            
            # Get total count and apply pagination
            total_count = len(active_patients)
            patients = active_patients[offset:offset + page_size]
            
            # Decrypt patient data for display only if requested
            if decrypt_data:
                for patient in patients:
                    self._decrypt_patient_data(patient)
            
            # Log search operation
            self.audit.log_event(
                action="patients_searched",
                resource_type="patient",
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                details={
                    "search_criteria": search_criteria or {},
                    "results_count": len(patients),
                    "total_count": total_count,
                    "page": page,
                    "page_size": page_size
                },
                risk_level="low",
                phi_accessed=True
            )
            
            return patients, total_count
            
        except Exception as e:
            logger.error("Patient search failed", exc_info=e, user_id=user_id)
            return [], 0
    
    def get_patient_analysis_history(
        self,
        patient_id: str,
        user_id: str,
        limit: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get chronologically ordered analysis history for a patient.
        
        Args:
            patient_id: Patient UUID
            user_id: ID of user requesting history
            limit: Maximum number of analyses to return
            ip_address: Client IP address
            user_agent: Client user agent
            
        Returns:
            List[Dict[str, Any]]: Chronologically ordered analysis history
        """
        try:
            # Get patient with access control
            patient = self.get_patient_by_id(
                patient_id, user_id, ip_address, user_agent, decrypt_data=False
            )
            if not patient:
                return []
            
            # Get analysis history
            analysis_history = patient.get_analysis_history(limit)
            
            # Log history access
            self.audit.log_patient_access(
                action="patient_analysis_history_accessed",
                patient_id=patient_id,
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={
                    "analysis_count": len(analysis_history),
                    "limit": limit
                }
            )
            
            return analysis_history
            
        except Exception as e:
            logger.error("Analysis history retrieval failed", exc_info=e, patient_id=patient_id)
            return []
    
    # Private helper methods
    
    def _validate_patient_data(self, patient_data: Dict[str, Any]):
        """Validate patient data for creation."""
        required_fields = ["full_name", "date_of_birth", "age", "marital_status", "employment_status"]
        
        # Check required fields
        for field in required_fields:
            if field not in patient_data or not patient_data[field]:
                raise PatientValidationError(f"Required field '{field}' is missing or empty")
        
        # Validate age
        age = patient_data["age"]
        if not isinstance(age, int) or age < 0 or age > 150:
            raise PatientValidationError("Age must be a valid integer between 0 and 150")
        
        # Validate date of birth
        try:
            if isinstance(patient_data["date_of_birth"], str):
                datetime.strptime(patient_data["date_of_birth"], "%Y-%m-%d")
            elif isinstance(patient_data["date_of_birth"], date):
                pass  # Already a date object
            else:
                raise ValueError("Invalid date format")
        except ValueError:
            raise PatientValidationError("Date of birth must be in YYYY-MM-DD format")
        
        # Validate enums
        try:
            MaritalStatus(patient_data["marital_status"])
        except ValueError:
            valid_statuses = [status.value for status in MaritalStatus]
            raise PatientValidationError(f"Marital status must be one of: {valid_statuses}")
        
        try:
            EmploymentStatus(patient_data["employment_status"])
        except ValueError:
            valid_statuses = [status.value for status in EmploymentStatus]
            raise PatientValidationError(f"Employment status must be one of: {valid_statuses}")
        
        # Validate email if provided
        if "email" in patient_data and patient_data["email"]:
            try:
                # For testing, disable deliverability check
                check_deliverability = not (
                    hasattr(settings, 'TESTING') and settings.TESTING
                ) and not (
                    hasattr(settings, 'ENVIRONMENT') and settings.ENVIRONMENT == 'test'
                )
                validate_email(patient_data["email"], check_deliverability=check_deliverability)
            except EmailNotValidError:
                raise PatientValidationError("Invalid email format")
        
        # Validate privacy level
        if "privacy_level" in patient_data:
            valid_levels = ["standard", "high", "maximum"]
            if patient_data["privacy_level"] not in valid_levels:
                raise PatientValidationError(f"Privacy level must be one of: {valid_levels}")
    
    def _validate_patient_update_data(self, update_data: Dict[str, Any]):
        """Validate patient data for updates."""
        # Similar validation as creation but all fields are optional
        if "age" in update_data:
            age = update_data["age"]
            if not isinstance(age, int) or age < 0 or age > 150:
                raise PatientValidationError("Age must be a valid integer between 0 and 150")
        
        if "date_of_birth" in update_data:
            try:
                if isinstance(update_data["date_of_birth"], str):
                    datetime.strptime(update_data["date_of_birth"], "%Y-%m-%d")
                elif isinstance(update_data["date_of_birth"], date):
                    pass
                else:
                    raise ValueError("Invalid date format")
            except ValueError:
                raise PatientValidationError("Date of birth must be in YYYY-MM-DD format")
        
        if "marital_status" in update_data:
            try:
                MaritalStatus(update_data["marital_status"])
            except ValueError:
                valid_statuses = [status.value for status in MaritalStatus]
                raise PatientValidationError(f"Marital status must be one of: {valid_statuses}")
        
        if "employment_status" in update_data:
            try:
                EmploymentStatus(update_data["employment_status"])
            except ValueError:
                valid_statuses = [status.value for status in EmploymentStatus]
                raise PatientValidationError(f"Employment status must be one of: {valid_statuses}")
        
        if "email" in update_data and update_data["email"]:
            try:
                # For testing, disable deliverability check
                check_deliverability = not (
                    hasattr(settings, 'TESTING') and settings.TESTING
                ) and not (
                    hasattr(settings, 'ENVIRONMENT') and settings.ENVIRONMENT == 'test'
                )
                validate_email(update_data["email"], check_deliverability=check_deliverability)
            except EmailNotValidError:
                raise PatientValidationError("Invalid email format")
        
        if "privacy_level" in update_data:
            valid_levels = ["standard", "high", "maximum"]
            if update_data["privacy_level"] not in valid_levels:
                raise PatientValidationError(f"Privacy level must be one of: {valid_levels}")
    
    def _encrypt_patient_data(self, patient_data: Dict[str, Any]) -> Dict[str, str]:
        """Encrypt sensitive patient fields."""
        encrypted_data = {}
        
        # Fields that need encryption
        sensitive_fields = [
            "full_name", "date_of_birth", "phone", "email", "address",
            "emergency_contact_name", "emergency_contact_phone",
            "medical_history", "current_medications", "allergies"
        ]
        
        for field in sensitive_fields:
            if field in patient_data and patient_data[field] is not None:
                encrypted_data[field] = self.security.encrypt_data(str(patient_data[field]))
        
        return encrypted_data
    
    def _decrypt_patient_data(self, patient: Patient):
        """Decrypt sensitive patient fields in-place."""
        sensitive_fields = [
            "full_name", "date_of_birth", "phone", "email", "address",
            "emergency_contact_name", "emergency_contact_phone",
            "medical_history", "current_medications", "allergies"
        ]
        
        for field in sensitive_fields:
            encrypted_value = getattr(patient, field)
            if encrypted_value:
                try:
                    # Skip if already marked as decryption error
                    if encrypted_value == "[DECRYPTION_ERROR]":
                        continue
                    
                    # Handle different data types that might be in the database
                    if isinstance(encrypted_value, bool):
                        # Convert boolean to string
                        setattr(patient, field, str(encrypted_value))
                    elif isinstance(encrypted_value, (int, float)):
                        # Convert numbers to string
                        setattr(patient, field, str(encrypted_value))
                    elif encrypted_value in ["0", "1", "true", "false"]:
                        # Handle plain text boolean-like values
                        setattr(patient, field, encrypted_value)
                    else:
                        # Try to decrypt as normal encrypted data
                        decrypted_value = self.security.decrypt_data(encrypted_value)
                        setattr(patient, field, decrypted_value)
                except Exception as e:
                    logger.warning(f"Failed to decrypt field {field} with value {repr(encrypted_value)}", exc_info=e)
                    # Set to empty string instead of error message for better UX
                    setattr(patient, field, "")
        
        # Decrypt boolean fields (but NOT is_deleted as it's used for database queries)
        for field in ["consent_research", "consent_data_sharing"]:
            encrypted_value = getattr(patient, field)
            if encrypted_value:
                try:
                    # Handle different data types that might be in the database
                    if isinstance(encrypted_value, bool):
                        setattr(patient, field, encrypted_value)
                    elif encrypted_value in ["0", "false", "False"]:
                        setattr(patient, field, False)
                    elif encrypted_value in ["1", "true", "True"]:
                        setattr(patient, field, True)
                    else:
                        # Try to decrypt as normal encrypted data
                        decrypted_value = self.security.decrypt_data(encrypted_value)
                        setattr(patient, field, decrypted_value.lower() == "true")
                except Exception as e:
                    logger.warning(f"Failed to decrypt boolean field {field} with value {repr(encrypted_value)}", exc_info=e)
                    setattr(patient, field, False)
    
    def _find_duplicate_patient(self, full_name: str, date_of_birth: str) -> Optional[Patient]:
        """Find potential duplicate patient by name and DOB."""
        if not full_name or not date_of_birth:
            return None
        
        # Encrypt the search values
        encrypted_name = self.security.encrypt_data(full_name)
        encrypted_dob = self.security.encrypt_data(str(date_of_birth))
        
        # Search for existing patient - we'll check is_deleted after getting results
        candidates = self.db.query(Patient).filter(
            and_(
                Patient.full_name == encrypted_name,
                Patient.date_of_birth == encrypted_dob
            )
        ).all()
        
        # Filter out deleted patients
        for candidate in candidates:
            try:
                is_deleted_decrypted = self.security.decrypt_data(candidate.is_deleted)
                if is_deleted_decrypted.lower() != "true":
                    return candidate
            except Exception as e:
                logger.warning(f"Failed to decrypt is_deleted for patient {candidate.id}", exc_info=e)
                # If we can't decrypt, assume not deleted and return it
                return candidate
        
        return None
    
    def _check_patient_access_permission(self, patient: Patient, user_id: str) -> bool:
        """Check if user has permission to access patient data."""
        # Get user
        user = self.db_service.get_user_by_id(user_id)
        if not user:
            return False
        
        # Admin can access all patients
        if user.role.value == "admin":
            return True
        
        # Doctors can access patients they created or are assigned to
        if user.role.value == "doctor":
            try:
                # Convert user_id to UUID format that matches database
                if '-' in user_id and len(user_id) == 36:
                    user_uuid = uuid.UUID(user_id)
                elif len(user_id) == 32:
                    # Add hyphens to create proper UUID
                    formatted_uuid = f"{user_id[:8]}-{user_id[8:12]}-{user_id[12:16]}-{user_id[16:20]}-{user_id[20:]}"
                    user_uuid = uuid.UUID(formatted_uuid)
                else:
                    user_uuid = uuid.UUID(user_id)
                
                return patient.created_by == user_uuid
            except ValueError:
                logger.error(f"Invalid user_id format in access check: {user_id}")
                return False
        
        # Researchers can access patients with research consent
        if user.role.value == "researcher":
            try:
                consent = self.security.decrypt_data(patient.consent_research)
                return consent.lower() == "true"
            except:
                return False
        
        return False
    
    def _apply_patient_access_filters(self, query, user_id: str):
        """Apply access control filters to patient query based on user role."""
        user = self.db_service.get_user_by_id(user_id)
        if not user:
            # No user found, return empty query
            return query.filter(Patient.id == None)
        
        # Admin can see all patients
        if user.role.value == "admin":
            return query
        
        # Doctors can see patients they created
        if user.role.value == "doctor":
            # Convert user_id to UUID format that matches database
            try:
                # Handle both formats: with and without hyphens
                if '-' in user_id and len(user_id) == 36:
                    user_uuid = uuid.UUID(user_id)
                elif len(user_id) == 32:
                    # Add hyphens to create proper UUID
                    formatted_uuid = f"{user_id[:8]}-{user_id[8:12]}-{user_id[12:16]}-{user_id[16:20]}-{user_id[20:]}"
                    user_uuid = uuid.UUID(formatted_uuid)
                else:
                    user_uuid = uuid.UUID(user_id)
                
                return query.filter(Patient.created_by == user_uuid)
            except ValueError:
                logger.error(f"Invalid user_id format: {user_id}")
                return query.filter(Patient.id == None)
        
        # Researchers can see patients with research consent - we'll filter in Python since we can't query encrypted fields
        if user.role.value == "researcher":
            # We'll need to filter this in the search_patients method after decryption
            return query
        
        # Default: no access
        return query.filter(Patient.id == None)


def get_patient_service(db: Session) -> PatientService:
    """Get patient service instance."""
    return PatientService(db)