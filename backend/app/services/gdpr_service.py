"""
GDPR Compliance Service for Depression Analysis CRM.

This service provides GDPR-compliant data handling including:
- Right to deletion (with cascading to analyses)
- Right to data portability (export patient data)
- Right to rectification (update patient data)
- Data retention policies

Implements Requirements 6.4 - GDPR Compliance
"""

import uuid
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from enum import Enum
import structlog
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models.patient import Patient
from app.models.analysis import TextAnalysis, VoiceAnalysis
from app.core.database import get_db, get_transaction
from app.core.security import security_manager

logger = structlog.get_logger()


class GDPRRequestType(str, Enum):
    """Types of GDPR requests."""
    RIGHT_TO_ACCESS = "right_to_access"
    RIGHT_TO_DELETION = "right_to_deletion"
    RIGHT_TO_RECTIFICATION = "right_to_rectification"
    RIGHT_TO_PORTABILITY = "right_to_portability"
    RIGHT_TO_RESTRICTION = "right_to_restriction"


class GDPRError(Exception):
    """Raised when GDPR operations fail."""
    pass


class GDPRService:
    """
    GDPR compliance service for patient data management.
    
    Provides comprehensive GDPR-compliant operations including
    right to deletion, data portability, and rectification.
    """
    
    def __init__(self, security_service=None):
        self.security_service = security_service or security_manager
        logger.info("GDPR service initialized")
    
    def delete_patient_data(
        self,
        patient_id: str,
        requested_by_user_id: str,
        reason: str,
        hard_delete: bool = False,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Delete patient data (soft or hard delete).
        
        Implements GDPR right to deletion with cascading to all analyses.
        
        Args:
            patient_id: Patient UUID
            requested_by_user_id: User requesting deletion
            reason: Reason for deletion
            hard_delete: If True, permanently delete; if False, soft delete
            db: Database session (optional)
            
        Returns:
            Dict with deletion summary
            
        Raises:
            GDPRError: If deletion fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            with get_transaction(db) as tx:
                # Get patient
                patient_uuid = uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id
                patient = db.query(Patient).filter(Patient.id == patient_uuid).first()
                if not patient:
                    raise GDPRError(f"Patient {patient_id} not found")
                
                # Count related data
                text_analyses_count = db.query(TextAnalysis).filter(
                    TextAnalysis.patient_id == patient_uuid
                ).count()
                voice_analyses_count = db.query(VoiceAnalysis).filter(
                    VoiceAnalysis.patient_id == patient_uuid
                ).count()
                
                if hard_delete:
                    # Permanently delete all related data
                    db.query(TextAnalysis).filter(
                        TextAnalysis.patient_id == patient_uuid
                    ).delete()
                    db.query(VoiceAnalysis).filter(
                        VoiceAnalysis.patient_id == patient_uuid
                    ).delete()
                    db.delete(patient)
                    deletion_type = "hard_delete"
                else:
                    # Soft delete - mark as deleted
                    patient.is_deleted = self.security_service.encrypt_data("true")
                    patient.deleted_at = datetime.utcnow()
                    deletion_type = "soft_delete"
                
                # Log GDPR deletion event
                self._log_gdpr_event(
                    patient_id=patient_id,
                    request_type=GDPRRequestType.RIGHT_TO_DELETION,
                    user_id=requested_by_user_id,
                    details={
                        'deletion_type': deletion_type,
                        'reason': reason,
                        'text_analyses_affected': text_analyses_count,
                        'voice_analyses_affected': voice_analyses_count
                    },
                    db=db
                )
                
                tx.commit()
                
                logger.info(
                    "Patient data deleted",
                    patient_id=patient_id,
                    deletion_type=deletion_type,
                    text_analyses=text_analyses_count,
                    voice_analyses=voice_analyses_count
                )
                
                return {
                    'patient_id': patient_id,
                    'deletion_type': deletion_type,
                    'deleted_at': datetime.utcnow().isoformat(),
                    'text_analyses_deleted': text_analyses_count,
                    'voice_analyses_deleted': voice_analyses_count,
                    'total_records_affected': 1 + text_analyses_count + voice_analyses_count
                }
                
        except Exception as e:
            logger.error("Failed to delete patient data", exc_info=e)
            raise GDPRError(f"Failed to delete patient data: {str(e)}")
        finally:
            if not use_external_db:
                db.close()

    def export_patient_data(
        self,
        patient_id: str,
        requested_by_user_id: str,
        include_analyses: bool = True,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Export all patient data (right to data portability).
        
        Args:
            patient_id: Patient UUID
            requested_by_user_id: User requesting export
            include_analyses: Include analysis results in export
            db: Database session (optional)
            
        Returns:
            Dict with complete patient data
            
        Raises:
            GDPRError: If export fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Get patient
            patient_uuid = uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id
            patient = db.query(Patient).filter(Patient.id == patient_uuid).first()
            if not patient:
                raise GDPRError(f"Patient {patient_id} not found")
            
            # Decrypt patient data
            export_data = {
                'patient_id': str(patient.id),
                'personal_information': {
                    'full_name': self.security_service.decrypt_data(patient.full_name),
                    'date_of_birth': self.security_service.decrypt_data(patient.date_of_birth),
                    'age': patient.age,
                    'marital_status': patient.marital_status.value,
                    'employment_status': patient.employment_status.value
                },
                'contact_information': {},
                'medical_information': {},
                'consent_status': {},
                'metadata': {
                    'created_at': patient.created_at.isoformat(),
                    'updated_at': patient.updated_at.isoformat()
                }
            }
            
            # Add optional contact information
            if patient.phone:
                export_data['contact_information']['phone'] = self.security_service.decrypt_data(patient.phone)
            if patient.email:
                export_data['contact_information']['email'] = self.security_service.decrypt_data(patient.email)
            if patient.address:
                export_data['contact_information']['address'] = self.security_service.decrypt_data(patient.address)
            
            # Add emergency contact
            if patient.emergency_contact_name:
                export_data['contact_information']['emergency_contact'] = {
                    'name': self.security_service.decrypt_data(patient.emergency_contact_name),
                    'phone': self.security_service.decrypt_data(patient.emergency_contact_phone) if patient.emergency_contact_phone else None
                }
            
            # Add medical information
            if patient.medical_history:
                export_data['medical_information']['medical_history'] = self.security_service.decrypt_data(patient.medical_history)
            if patient.current_medications:
                export_data['medical_information']['current_medications'] = self.security_service.decrypt_data(patient.current_medications)
            if patient.allergies:
                export_data['medical_information']['allergies'] = self.security_service.decrypt_data(patient.allergies)
            
            # Add consent status
            if patient.consent_research:
                export_data['consent_status']['research'] = self.security_service.decrypt_data(patient.consent_research)
            if patient.consent_data_sharing:
                export_data['consent_status']['data_sharing'] = self.security_service.decrypt_data(patient.consent_data_sharing)
            
            # Add analyses if requested
            if include_analyses:
                export_data['analyses'] = {
                    'text_analyses': [],
                    'voice_analyses': []
                }
                
                # Get text analyses
                text_analyses = db.query(TextAnalysis).filter(
                    TextAnalysis.patient_id == patient_uuid
                ).all()
                
                for analysis in text_analyses:
                    export_data['analyses']['text_analyses'].append({
                        'id': str(analysis.id),
                        'created_at': analysis.created_at.isoformat(),
                        'depression_score': analysis.depression_score,
                        'severity_level': analysis.severity_level,
                        'confidence_score': analysis.confidence_score,
                        'model_version': analysis.model_version
                    })
                
                # Get voice analyses
                voice_analyses = db.query(VoiceAnalysis).filter(
                    VoiceAnalysis.patient_id == patient_uuid
                ).all()
                
                for analysis in voice_analyses:
                    export_data['analyses']['voice_analyses'].append({
                        'id': str(analysis.id),
                        'created_at': analysis.created_at.isoformat(),
                        'depression_score': analysis.depression_score,
                        'severity_level': analysis.severity_level,
                        'confidence_score': analysis.confidence_score,
                        'model_version': analysis.model_version
                    })
            
            # Log GDPR export event
            self._log_gdpr_event(
                patient_id=patient_id,
                request_type=GDPRRequestType.RIGHT_TO_PORTABILITY,
                user_id=requested_by_user_id,
                details={
                    'include_analyses': include_analyses,
                    'export_timestamp': datetime.utcnow().isoformat()
                },
                db=db
            )
            
            logger.info(
                "Patient data exported",
                patient_id=patient_id,
                include_analyses=include_analyses
            )
            
            return export_data
            
        except Exception as e:
            logger.error("Failed to export patient data", exc_info=e)
            raise GDPRError(f"Failed to export patient data: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def rectify_patient_data(
        self,
        patient_id: str,
        requested_by_user_id: str,
        updates: Dict[str, Any],
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Update patient data (right to rectification).
        
        Args:
            patient_id: Patient UUID
            requested_by_user_id: User requesting rectification
            updates: Dictionary of fields to update
            db: Database session (optional)
            
        Returns:
            Dict with updated patient data
            
        Raises:
            GDPRError: If rectification fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            with get_transaction(db) as tx:
                # Get patient
                patient_uuid = uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id
                patient = db.query(Patient).filter(Patient.id == patient_uuid).first()
                if not patient:
                    raise GDPRError(f"Patient {patient_id} not found")
                
                # Track updated fields
                updated_fields = []
                
                # Update encrypted fields
                encrypted_fields = [
                    'full_name', 'date_of_birth', 'phone', 'email', 'address',
                    'emergency_contact_name', 'emergency_contact_phone',
                    'medical_history', 'current_medications', 'allergies'
                ]
                
                for field, value in updates.items():
                    if hasattr(patient, field):
                        if field in encrypted_fields and value is not None:
                            setattr(patient, field, self.security_service.encrypt_data(str(value)))
                        else:
                            setattr(patient, field, value)
                        updated_fields.append(field)
                
                # Log GDPR rectification event
                self._log_gdpr_event(
                    patient_id=patient_id,
                    request_type=GDPRRequestType.RIGHT_TO_RECTIFICATION,
                    user_id=requested_by_user_id,
                    details={
                        'updated_fields': updated_fields,
                        'update_timestamp': datetime.utcnow().isoformat()
                    },
                    db=db
                )
                
                tx.commit()
                
                logger.info(
                    "Patient data rectified",
                    patient_id=patient_id,
                    updated_fields=updated_fields
                )
                
                return {
                    'patient_id': patient_id,
                    'updated_fields': updated_fields,
                    'updated_at': datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error("Failed to rectify patient data", exc_info=e)
            raise GDPRError(f"Failed to rectify patient data: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def apply_data_retention_policy(
        self,
        retention_days: int = 2555,  # 7 years default
        dry_run: bool = True,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Apply data retention policy to delete old patient records.
        
        Args:
            retention_days: Number of days to retain data (default 7 years)
            dry_run: If True, only report what would be deleted
            db: Database session (optional)
            
        Returns:
            Dict with retention policy results
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            
            # Find patients older than retention period
            old_patients = db.query(Patient).filter(
                Patient.created_at < cutoff_date,
                Patient.is_deleted != self.security_service.encrypt_data("true")
            ).all()
            
            results = {
                'retention_days': retention_days,
                'cutoff_date': cutoff_date.isoformat(),
                'patients_affected': len(old_patients),
                'dry_run': dry_run,
                'deleted_patients': []
            }
            
            if not dry_run:
                with get_transaction(db) as tx:
                    for patient in old_patients:
                        # Soft delete old patients
                        patient.is_deleted = self.security_service.encrypt_data("true")
                        patient.deleted_at = datetime.utcnow()
                        results['deleted_patients'].append(str(patient.id))
                    
                    tx.commit()
            else:
                results['deleted_patients'] = [str(p.id) for p in old_patients]
            
            logger.info(
                "Data retention policy applied",
                retention_days=retention_days,
                patients_affected=len(old_patients),
                dry_run=dry_run
            )
            
            return results
            
        except Exception as e:
            logger.error("Failed to apply data retention policy", exc_info=e)
            raise GDPRError(f"Failed to apply data retention policy: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def _log_gdpr_event(
        self,
        patient_id: str,
        request_type: GDPRRequestType,
        user_id: str,
        details: Dict[str, Any],
        db: Session
    ) -> None:
        """Log GDPR event for audit trail."""
        try:
            from app.services.audit_service import get_audit_service
            audit_service = get_audit_service()
            
            audit_service.log_event(
                user_id=user_id,
                action=f"gdpr_{request_type.value}",
                resource_type="patient_data",
                resource_id=patient_id,
                details=details,
                db=db
            )
        except Exception as e:
            logger.warning("Failed to log GDPR event", error=str(e))


# Global service instance
_gdpr_service: Optional[GDPRService] = None


def get_gdpr_service() -> GDPRService:
    """Get or create the global GDPR service instance."""
    global _gdpr_service
    
    if _gdpr_service is None:
        _gdpr_service = GDPRService()
    
    return _gdpr_service
