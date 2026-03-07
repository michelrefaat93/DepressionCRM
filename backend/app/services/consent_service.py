"""
Consent Management Service for Depression Analysis CRM.

This service provides comprehensive consent management including
explicit consent acknowledgment, GDPR-compliant data handling,
and right to deletion functionality.

Implements Requirements 6.3, 6.4 - Consent and Privacy
"""

import uuid
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import structlog
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.models.patient import Patient
from app.models.user import User
from app.core.database import get_db, get_transaction
from app.core.security import security_manager

logger = structlog.get_logger()


class ConsentType(str, Enum):
    """Types of consent."""
    RESEARCH = "research"
    DATA_SHARING = "data_sharing"
    ANALYSIS = "analysis"
    STORAGE = "storage"
    EXPORT = "export"


class ConsentStatus(str, Enum):
    """Consent status options."""
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"
    PENDING = "pending"


class ConsentError(Exception):
    """Raised when consent operations fail."""
    pass


@dataclass
class ConsentRecord:
    """Record of a consent decision."""
    consent_type: ConsentType
    status: ConsentStatus
    granted_at: Optional[datetime]
    revoked_at: Optional[datetime]
    granted_by: Optional[str]
    purpose: str
    expiry_date: Optional[datetime]


class ConsentService:
    """
    Comprehensive consent management service.
    
    Provides explicit consent acknowledgment, GDPR-compliant data handling,
    and right to deletion functionality with comprehensive audit logging.
    """
    
    def __init__(self, security_service=None):
        self.security_service = security_service or security_manager
        logger.info("Consent service initialized")
    
    def grant_consent(
        self,
        patient_id: str,
        consent_type: ConsentType,
        granted_by_user_id: str,
        purpose: str,
        expiry_date: Optional[datetime] = None,
        db: Optional[Session] = None
    ) -> bool:
        """
        Grant consent for a specific purpose.
        
        Args:
            patient_id: Patient UUID
            consent_type: Type of consent being granted
            granted_by_user_id: User granting consent
            purpose: Purpose of the consent
            expiry_date: Optional expiry date for consent
            db: Database session (optional)
            
        Returns:
            bool: True if consent granted successfully
            
        Raises:
            ConsentError: If consent granting fails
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
                    raise ConsentError(f"Patient {patient_id} not found")
                
                # Update consent fields based on type
                current_time = datetime.utcnow()
                
                if consent_type == ConsentType.RESEARCH:
                    patient.consent_research = self.security_service.encrypt_data("true")
                elif consent_type == ConsentType.DATA_SHARING:
                    patient.consent_data_sharing = self.security_service.encrypt_data("true")
                elif consent_type == ConsentType.ANALYSIS:
                    patient.consent_analysis = self.security_service.encrypt_data("true")
                elif consent_type == ConsentType.STORAGE:
                    patient.consent_storage = self.security_service.encrypt_data("true")
                elif consent_type == ConsentType.EXPORT:
                    patient.consent_export = self.security_service.encrypt_data("true")
                
                # Log consent grant
                self._log_consent_event(
                    patient_id=patient_id,
                    consent_type=consent_type,
                    action="granted",
                    user_id=granted_by_user_id,
                    purpose=purpose,
                    db=db
                )
                
                tx.commit()
                
                logger.info(
                    "Consent granted",
                    patient_id=patient_id,
                    consent_type=consent_type.value,
                    granted_by=granted_by_user_id,
                    purpose=purpose
                )
                
                return True
                
        except Exception as e:
            logger.error("Failed to grant consent", exc_info=e)
            raise ConsentError(f"Failed to grant consent: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def revoke_consent(
        self,
        patient_id: str,
        consent_type: ConsentType,
        revoked_by_user_id: str,
        reason: str,
        db: Optional[Session] = None
    ) -> bool:
        """
        Revoke previously granted consent.
        
        Args:
            patient_id: Patient UUID
            consent_type: Type of consent being revoked
            revoked_by_user_id: User revoking consent
            reason: Reason for revocation
            db: Database session (optional)
            
        Returns:
            bool: True if consent revoked successfully
            
        Raises:
            ConsentError: If consent revocation fails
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
                    raise ConsentError(f"Patient {patient_id} not found")
                
                # Update consent fields based on type
                if consent_type == ConsentType.RESEARCH:
                    patient.consent_research = self.security_service.encrypt_data("false")
                elif consent_type == ConsentType.DATA_SHARING:
                    patient.consent_data_sharing = self.security_service.encrypt_data("false")
                elif consent_type == ConsentType.ANALYSIS:
                    patient.consent_analysis = self.security_service.encrypt_data("false")
                elif consent_type == ConsentType.STORAGE:
                    patient.consent_storage = self.security_service.encrypt_data("false")
                elif consent_type == ConsentType.EXPORT:
                    patient.consent_export = self.security_service.encrypt_data("false")
                
                # Log consent revocation
                self._log_consent_event(
                    patient_id=patient_id,
                    consent_type=consent_type,
                    action="revoked",
                    user_id=revoked_by_user_id,
                    purpose=reason,
                    db=db
                )
                
                tx.commit()
                
                logger.info(
                    "Consent revoked",
                    patient_id=patient_id,
                    consent_type=consent_type.value,
                    revoked_by=revoked_by_user_id,
                    reason=reason
                )
                
                return True
                
        except Exception as e:
            logger.error("Failed to revoke consent", exc_info=e)
            raise ConsentError(f"Failed to revoke consent: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def check_consent(
        self,
        patient_id: str,
        consent_type: ConsentType,
        db: Optional[Session] = None
    ) -> bool:
        """
        Check if consent is granted for a specific purpose.
        
        Args:
            patient_id: Patient UUID
            consent_type: Type of consent to check
            db: Database session (optional)
            
        Returns:
            bool: True if consent is granted
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Get patient
            patient_uuid = uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id
            patient = db.query(Patient).filter(Patient.id == patient_uuid).first()
            if not patient:
                return False
            
            # Check consent based on type
            if consent_type == ConsentType.RESEARCH:
                if patient.consent_research:
                    decrypted = self.security_service.decrypt_data(patient.consent_research)
                    return decrypted.lower() == "true"
            elif consent_type == ConsentType.DATA_SHARING:
                if patient.consent_data_sharing:
                    decrypted = self.security_service.decrypt_data(patient.consent_data_sharing)
                    return decrypted.lower() == "true"
            elif consent_type == ConsentType.ANALYSIS:
                if patient.consent_analysis:
                    decrypted = self.security_service.decrypt_data(patient.consent_analysis)
                    return decrypted.lower() == "true"
            elif consent_type == ConsentType.STORAGE:
                if patient.consent_storage:
                    decrypted = self.security_service.decrypt_data(patient.consent_storage)
                    return decrypted.lower() == "true"
            elif consent_type == ConsentType.EXPORT:
                if patient.consent_export:
                    decrypted = self.security_service.decrypt_data(patient.consent_export)
                    return decrypted.lower() == "true"
            
            return False
            
        except Exception as e:
            logger.error("Failed to check consent", patient_id=patient_id, exc_info=e)
            return False
        finally:
            if not use_external_db:
                db.close()
    
    def get_consent_status(
        self,
        patient_id: str,
        db: Optional[Session] = None
    ) -> Dict[str, bool]:
        """
        Get all consent statuses for a patient.
        
        Args:
            patient_id: Patient UUID
            db: Database session (optional)
            
        Returns:
            Dict[str, bool]: Dictionary of consent types and their status
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Get patient
            patient_uuid = uuid.UUID(patient_id) if isinstance(patient_id, str) else patient_id
            patient = db.query(Patient).filter(Patient.id == patient_uuid).first()
            if not patient:
                raise ConsentError(f"Patient {patient_id} not found")
            
            # Get all consent statuses
            consent_status = {}
            
            # Research consent
            if patient.consent_research:
                decrypted = self.security_service.decrypt_data(patient.consent_research)
                consent_status['research'] = decrypted.lower() == "true"
            else:
                consent_status['research'] = False
            
            # Data sharing consent
            if patient.consent_data_sharing:
                decrypted = self.security_service.decrypt_data(patient.consent_data_sharing)
                consent_status['data_sharing'] = decrypted.lower() == "true"
            else:
                consent_status['data_sharing'] = False
            
            # Analysis consent
            if patient.consent_analysis:
                decrypted = self.security_service.decrypt_data(patient.consent_analysis)
                consent_status['analysis'] = decrypted.lower() == "true"
            else:
                consent_status['analysis'] = False
            
            # Storage consent
            if patient.consent_storage:
                decrypted = self.security_service.decrypt_data(patient.consent_storage)
                consent_status['storage'] = decrypted.lower() == "true"
            else:
                consent_status['storage'] = False
            
            # Export consent
            if patient.consent_export:
                decrypted = self.security_service.decrypt_data(patient.consent_export)
                consent_status['export'] = decrypted.lower() == "true"
            else:
                consent_status['export'] = False
            
            return consent_status
            
        except Exception as e:
            logger.error("Failed to get consent status", patient_id=patient_id, exc_info=e)
            raise ConsentError(f"Failed to get consent status: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def require_consent_acknowledgment(
        self,
        patient_id: str,
        consent_type: ConsentType,
        user_id: str,
        operation: str,
        db: Optional[Session] = None
    ) -> bool:
        """
        Require explicit consent acknowledgment before operation.
        
        Args:
            patient_id: Patient UUID
            consent_type: Type of consent required
            user_id: User performing operation
            operation: Operation being performed
            db: Database session (optional)
            
        Returns:
            bool: True if consent is granted
            
        Raises:
            ConsentError: If consent is not granted
        """
        has_consent = self.check_consent(patient_id, consent_type, db)
        
        if not has_consent:
            logger.warning(
                "Operation blocked due to missing consent",
                patient_id=patient_id,
                consent_type=consent_type.value,
                user_id=user_id,
                operation=operation
            )
            raise ConsentError(
                f"Consent required: {consent_type.value} consent not granted for patient {patient_id}"
            )
        
        # Log consent acknowledgment
        self._log_consent_event(
            patient_id=patient_id,
            consent_type=consent_type,
            action="acknowledged",
            user_id=user_id,
            purpose=operation,
            db=db
        )
        
        return True
    
    def _log_consent_event(
        self,
        patient_id: str,
        consent_type: ConsentType,
        action: str,
        user_id: str,
        purpose: str,
        db: Session
    ) -> None:
        """Log consent event for audit trail."""
        try:
            from app.services.audit_service import get_audit_service
            audit_service = get_audit_service()
            
            audit_service.log_event(
                user_id=user_id,
                action=f"consent_{action}",
                resource_type="patient_consent",
                resource_id=patient_id,
                details={
                    'consent_type': consent_type.value,
                    'action': action,
                    'purpose': purpose
                },
                db=db
            )
        except Exception as e:
            logger.warning("Failed to log consent event", error=str(e))


# Global service instance
_consent_service: Optional[ConsentService] = None


def get_consent_service() -> ConsentService:
    """Get or create the global consent service instance."""
    global _consent_service
    
    if _consent_service is None:
        _consent_service = ConsentService()
    
    return _consent_service
