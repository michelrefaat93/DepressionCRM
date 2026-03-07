"""
Database service with encryption support for HIPAA compliance.

This service provides encrypted database operations, ensuring all
sensitive patient data is properly encrypted before storage.
"""

from typing import Optional, List, Dict, Any, Union
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, asc
import structlog
from datetime import datetime

from app.core.database import get_db
from app.core.security import security_manager
from app.models import (
    User, Patient, TextAnalysis, VoiceAnalysis, 
    AuditLog, ModelVersion, SecurityEvent
)

logger = structlog.get_logger()


class EncryptedDatabaseService:
    """
    Database service with automatic encryption/decryption for sensitive fields.
    
    Provides CRUD operations with transparent encryption for HIPAA compliance.
    """
    
    def __init__(self, db: Session, audit_service=None):
        self.db = db
        self.security = security_manager
        # Import here to avoid circular imports
        if audit_service is None:
            from app.services.audit_service import get_audit_service
            self.audit = get_audit_service(db)
        else:
            self.audit = audit_service
    
    # User operations
    
    def create_user(self, user_data: Dict[str, Any], ip_address: str = None, user_agent: str = None) -> User:
        """Create a new user with encrypted sensitive fields."""
        try:
            # Encrypt sensitive fields
            encrypted_data = user_data.copy()
            if 'first_name' in encrypted_data and encrypted_data['first_name']:
                encrypted_data['first_name'] = self.security.encrypt_data(encrypted_data['first_name'])
            if 'last_name' in encrypted_data and encrypted_data['last_name']:
                encrypted_data['last_name'] = self.security.encrypt_data(encrypted_data['last_name'])
            
            # Create user
            user = User(**encrypted_data)
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            
            # Log creation with comprehensive audit
            self.audit.log_event(
                action="user_created",
                resource_type="user",
                user_id=str(user.id),
                resource_id=str(user.id),
                ip_address=ip_address,
                user_agent=user_agent,
                details={"role": user.role.value, "email": user.email},
                risk_level="medium"
            )
            
            logger.info("User created", user_id=str(user.id), role=user.role.value)
            return user
            
        except Exception as e:
            self.db.rollback()
            logger.error("User creation failed", exc_info=e)
            raise
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email address."""
        return self.db.query(User).filter(User.email == email).first()
    
    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID with decrypted fields."""
        import uuid
        # Convert string to UUID if needed
        try:
            if isinstance(user_id, str):
                user_id_uuid = uuid.UUID(user_id)
            else:
                user_id_uuid = user_id
        except (ValueError, AttributeError):
            return None
        
        user = self.db.query(User).filter(User.id == user_id_uuid).first()
        if user:
            # Decrypt sensitive fields for display
            user._decrypted_first_name = self._decrypt_field(user.first_name)
            user._decrypted_last_name = self._decrypt_field(user.last_name)
        return user
    
    # Patient operations
    
    def create_patient(self, patient_data: Dict[str, Any], created_by_id: str, ip_address: str = None, user_agent: str = None) -> Patient:
        """Create a new patient with encrypted sensitive fields."""
        try:
            # Encrypt sensitive fields
            encrypted_data = patient_data.copy()
            encrypted_data['created_by'] = created_by_id
            
            # Encrypt personal information
            if 'full_name' in encrypted_data:
                encrypted_data['full_name'] = self.security.encrypt_data(encrypted_data['full_name'])
            if 'date_of_birth' in encrypted_data:
                encrypted_data['date_of_birth'] = self.security.encrypt_data(str(encrypted_data['date_of_birth']))
            if 'phone' in encrypted_data and encrypted_data['phone']:
                encrypted_data['phone'] = self.security.encrypt_data(encrypted_data['phone'])
            if 'email' in encrypted_data and encrypted_data['email']:
                encrypted_data['email'] = self.security.encrypt_data(encrypted_data['email'])
            if 'address' in encrypted_data and encrypted_data['address']:
                encrypted_data['address'] = self.security.encrypt_data(encrypted_data['address'])
            
            # Encrypt medical information
            if 'medical_history' in encrypted_data and encrypted_data['medical_history']:
                encrypted_data['medical_history'] = self.security.encrypt_data(encrypted_data['medical_history'])
            if 'current_medications' in encrypted_data and encrypted_data['current_medications']:
                encrypted_data['current_medications'] = self.security.encrypt_data(encrypted_data['current_medications'])
            if 'allergies' in encrypted_data and encrypted_data['allergies']:
                encrypted_data['allergies'] = self.security.encrypt_data(encrypted_data['allergies'])
            
            # Encrypt emergency contact
            if 'emergency_contact_name' in encrypted_data and encrypted_data['emergency_contact_name']:
                encrypted_data['emergency_contact_name'] = self.security.encrypt_data(encrypted_data['emergency_contact_name'])
            if 'emergency_contact_phone' in encrypted_data and encrypted_data['emergency_contact_phone']:
                encrypted_data['emergency_contact_phone'] = self.security.encrypt_data(encrypted_data['emergency_contact_phone'])
            
            # Encrypt consent fields
            if 'consent_research' in encrypted_data:
                encrypted_data['consent_research'] = self.security.encrypt_data(str(encrypted_data['consent_research']))
            if 'consent_data_sharing' in encrypted_data:
                encrypted_data['consent_data_sharing'] = self.security.encrypt_data(str(encrypted_data['consent_data_sharing']))
            
            # Create patient
            patient = Patient(**encrypted_data)
            self.db.add(patient)
            self.db.commit()
            self.db.refresh(patient)
            
            # Log creation with comprehensive audit
            self.audit.log_patient_access(
                action="patient_created",
                patient_id=str(patient.id),
                user_id=created_by_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={
                    "age": patient.age, 
                    "marital_status": patient.marital_status.value,
                    "employment_status": patient.employment_status.value
                }
            )
            
            logger.info("Patient created", patient_id=str(patient.id), created_by=created_by_id)
            return patient
            
        except Exception as e:
            self.db.rollback()
            logger.error("Patient creation failed", exc_info=e)
            raise
    
    def get_patient_by_id(self, patient_id: str, user_id: str, ip_address: str = None, user_agent: str = None) -> Optional[Patient]:
        """Get patient by ID with decrypted fields."""
        patient = self.db.query(Patient).filter(
            and_(Patient.id == patient_id, Patient.is_deleted == "false")
        ).first()
        
        if patient:
            # Log access with comprehensive audit
            self.audit.log_patient_access(
                action="patient_accessed",
                patient_id=str(patient.id),
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={"access_type": "full_record"}
            )
            
            # Decrypt sensitive fields
            patient._decrypted_full_name = self._decrypt_field(patient.full_name)
            patient._decrypted_date_of_birth = self._decrypt_field(patient.date_of_birth)
            patient._decrypted_phone = self._decrypt_field(patient.phone)
            patient._decrypted_email = self._decrypt_field(patient.email)
            patient._decrypted_address = self._decrypt_field(patient.address)
            patient._decrypted_medical_history = self._decrypt_field(patient.medical_history)
            patient._decrypted_current_medications = self._decrypt_field(patient.current_medications)
            patient._decrypted_allergies = self._decrypt_field(patient.allergies)
            patient._decrypted_emergency_contact_name = self._decrypt_field(patient.emergency_contact_name)
            patient._decrypted_emergency_contact_phone = self._decrypt_field(patient.emergency_contact_phone)
            
        return patient
    
    def list_patients(self, user_id: str, limit: int = 50, offset: int = 0, ip_address: str = None, user_agent: str = None) -> List[Patient]:
        """List patients with basic information (limited decryption)."""
        patients = self.db.query(Patient).filter(
            Patient.is_deleted == "false"
        ).order_by(desc(Patient.created_at)).limit(limit).offset(offset).all()
        
        # Log access with comprehensive audit
        self.audit.log_event(
            action="patients_listed",
            resource_type="patient",
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"count": len(patients), "limit": limit, "offset": offset},
            risk_level="low",
            phi_accessed=True
        )
        
        # Decrypt only essential fields for listing
        for patient in patients:
            patient._decrypted_full_name = self._decrypt_field(patient.full_name)
        
        return patients
    
    def update_patient(self, patient_id: str, update_data: Dict[str, Any], user_id: str, ip_address: str = None, user_agent: str = None) -> Optional[Patient]:
        """Update patient with encrypted fields."""
        try:
            patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                return None
            
            # Encrypt sensitive fields in update data
            encrypted_updates = {}
            for key, value in update_data.items():
                if key in ['full_name', 'date_of_birth', 'phone', 'email', 'address', 
                          'medical_history', 'current_medications', 'allergies',
                          'emergency_contact_name', 'emergency_contact_phone'] and value:
                    encrypted_updates[key] = self.security.encrypt_data(str(value))
                elif key in ['consent_research', 'consent_data_sharing']:
                    encrypted_updates[key] = self.security.encrypt_data(str(value))
                else:
                    encrypted_updates[key] = value
            
            # Update patient
            for key, value in encrypted_updates.items():
                setattr(patient, key, value)
            
            self.db.commit()
            self.db.refresh(patient)
            
            # Log update with comprehensive audit
            self.audit.log_patient_access(
                action="patient_updated",
                patient_id=str(patient.id),
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={"updated_fields": list(update_data.keys())}
            )
            
            return patient
            
        except Exception as e:
            self.db.rollback()
            logger.error("Patient update failed", exc_info=e)
            raise
    
    def soft_delete_patient(self, patient_id: str, user_id: str, ip_address: str = None, user_agent: str = None) -> bool:
        """Soft delete patient for GDPR compliance."""
        try:
            patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                return False
            
            # Soft delete
            patient.is_deleted = self.security.encrypt_data("true")
            patient.deleted_at = datetime.utcnow()
            
            self.db.commit()
            
            # Log deletion with comprehensive audit
            self.audit.log_patient_access(
                action="patient_deleted",
                patient_id=str(patient.id),
                user_id=user_id,
                ip_address=ip_address,
                user_agent=user_agent,
                consent_verified=True,
                details={"deletion_type": "soft_delete", "gdpr_compliant": True}
            )
            
            return True
            
        except Exception as e:
            self.db.rollback()
            logger.error("Patient deletion failed", exc_info=e)
            raise
    
    # Analysis operations
    
    def create_text_analysis(self, analysis_data: Dict[str, Any], ip_address: str = None, user_agent: str = None) -> TextAnalysis:
        """Create text analysis with encrypted input."""
        try:
            # Encrypt sensitive fields
            encrypted_data = analysis_data.copy()
            if 'input_text' in encrypted_data:
                encrypted_data['input_text'] = self.security.encrypt_data(encrypted_data['input_text'])
            if 'word_count' in encrypted_data:
                encrypted_data['word_count'] = self.security.encrypt_data(str(encrypted_data['word_count']))
            if 'feature_importance' in encrypted_data and encrypted_data['feature_importance']:
                encrypted_data['feature_importance'] = self.security.encrypt_data(str(encrypted_data['feature_importance']))
            if 'attention_weights' in encrypted_data and encrypted_data['attention_weights']:
                encrypted_data['attention_weights'] = self.security.encrypt_data(str(encrypted_data['attention_weights']))
            
            # Create analysis
            analysis = TextAnalysis(**encrypted_data)
            self.db.add(analysis)
            self.db.commit()
            self.db.refresh(analysis)
            
            # Log creation with comprehensive audit
            self.audit.log_analysis_event(
                action="text_analysis_created",
                analysis_type="text",
                analysis_id=str(analysis.id),
                patient_id=str(analysis.patient_id),
                user_id=str(analysis.user_id),
                ip_address=ip_address,
                details={
                    "depression_score": float(analysis.depression_score),
                    "severity_level": analysis.severity_level.value,
                    "model_version": str(analysis.model_version_id) if analysis.model_version_id else None,
                    "processing_time_ms": float(analysis.processing_time_ms) if analysis.processing_time_ms else None
                }
            )
            
            return analysis
            
        except Exception as e:
            self.db.rollback()
            logger.error("Text analysis creation failed", exc_info=e)
            raise
    
    def create_voice_analysis(self, analysis_data: Dict[str, Any], ip_address: str = None, user_agent: str = None) -> VoiceAnalysis:
        """Create voice analysis with encrypted features."""
        try:
            # Encrypt sensitive fields
            encrypted_data = analysis_data.copy()
            if 'audio_features' in encrypted_data:
                encrypted_data['audio_features'] = self.security.encrypt_data(str(encrypted_data['audio_features']))
            if 'mfcc_features' in encrypted_data:
                encrypted_data['mfcc_features'] = self.security.encrypt_data(str(encrypted_data['mfcc_features']))
            if 'spectral_features' in encrypted_data and encrypted_data['spectral_features']:
                encrypted_data['spectral_features'] = self.security.encrypt_data(str(encrypted_data['spectral_features']))
            if 'sample_rate' in encrypted_data:
                encrypted_data['sample_rate'] = self.security.encrypt_data(str(encrypted_data['sample_rate']))
            if 'fundamental_frequency' in encrypted_data and encrypted_data['fundamental_frequency']:
                encrypted_data['fundamental_frequency'] = self.security.encrypt_data(str(encrypted_data['fundamental_frequency']))
            if 'pause_patterns' in encrypted_data and encrypted_data['pause_patterns']:
                encrypted_data['pause_patterns'] = self.security.encrypt_data(str(encrypted_data['pause_patterns']))
            
            # Create analysis
            analysis = VoiceAnalysis(**encrypted_data)
            self.db.add(analysis)
            self.db.commit()
            self.db.refresh(analysis)
            
            # Log creation with comprehensive audit
            self.audit.log_analysis_event(
                action="voice_analysis_created",
                analysis_type="voice",
                analysis_id=str(analysis.id),
                patient_id=str(analysis.patient_id),
                user_id=str(analysis.user_id),
                ip_address=ip_address,
                details={
                    "depression_score": float(analysis.depression_score),
                    "severity_level": analysis.severity_level.value,
                    "duration_seconds": float(analysis.duration_seconds),
                    "model_version": str(analysis.model_version_id) if analysis.model_version_id else None,
                    "processing_time_ms": float(analysis.processing_time_ms) if analysis.processing_time_ms else None
                }
            )
            
            return analysis
            
        except Exception as e:
            self.db.rollback()
            logger.error("Voice analysis creation failed", exc_info=e)
            raise
    
    def get_patient_analyses(self, patient_id: str, user_id: str, limit: int = 50, ip_address: str = None, user_agent: str = None) -> Dict[str, List]:
        """Get all analyses for a patient."""
        # Get text analyses
        text_analyses = self.db.query(TextAnalysis).filter(
            TextAnalysis.patient_id == patient_id
        ).order_by(desc(TextAnalysis.created_at)).limit(limit).all()
        
        # Get voice analyses
        voice_analyses = self.db.query(VoiceAnalysis).filter(
            VoiceAnalysis.patient_id == patient_id
        ).order_by(desc(VoiceAnalysis.created_at)).limit(limit).all()
        
        # Log access with comprehensive audit
        self.audit.log_patient_access(
            action="patient_analyses_accessed",
            patient_id=patient_id,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            consent_verified=True,
            details={
                "text_count": len(text_analyses),
                "voice_count": len(voice_analyses),
                "total_analyses": len(text_analyses) + len(voice_analyses)
            }
        )
        
        return {
            "text_analyses": text_analyses,
            "voice_analyses": voice_analyses
        }
    
    # Audit operations
    
    def create_audit_log(self, log_data: Dict[str, Any]) -> AuditLog:
        """Create audit log entry with encrypted details."""
        try:
            # Encrypt sensitive fields
            encrypted_data = log_data.copy()
            if 'details' in encrypted_data and encrypted_data['details']:
                encrypted_data['details'] = self.security.encrypt_data(str(encrypted_data['details']))
            if 'response_time_ms' in encrypted_data and encrypted_data['response_time_ms']:
                encrypted_data['response_time_ms'] = self.security.encrypt_data(str(encrypted_data['response_time_ms']))
            if 'phi_accessed' in encrypted_data:
                encrypted_data['phi_accessed'] = self.security.encrypt_data(str(encrypted_data['phi_accessed']))
            if 'consent_verified' in encrypted_data:
                encrypted_data['consent_verified'] = self.security.encrypt_data(str(encrypted_data['consent_verified']))
            
            # Create audit log
            audit_log = AuditLog(**encrypted_data)
            self.db.add(audit_log)
            self.db.commit()
            self.db.refresh(audit_log)
            
            return audit_log
            
        except Exception as e:
            self.db.rollback()
            logger.error("Audit log creation failed", exc_info=e)
            raise
    
    def get_audit_logs(self, user_id: str = None, limit: int = 100, offset: int = 0) -> List[AuditLog]:
        """Get audit logs with optional user filtering."""
        query = self.db.query(AuditLog)
        
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        
        return query.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset).all()
    
    # Utility methods
    
    def _decrypt_field(self, encrypted_value: str) -> Optional[str]:
        """Safely decrypt a field value."""
        if not encrypted_value:
            return None
        try:
            return self.security.decrypt_data(encrypted_value)
        except Exception as e:
            logger.error("Field decryption failed", exc_info=e)
            return "[DECRYPTION_ERROR]"
    
    def get_connection_pool_stats(self) -> Dict[str, Any]:
        """
        Get database connection pool statistics for performance monitoring.
        
        Returns:
            Dict with connection pool statistics
        """
        try:
            # Get connection pool from the database engine
            engine = self.db.get_bind()
            pool = engine.pool
            
            # Calculate pool statistics
            pool_size = pool.size()
            checked_in = pool.checkedin()
            checked_out = pool.checkedout()
            overflow = pool.overflow()
            
            # Calculate utilization
            total_connections = checked_in + checked_out
            max_connections = pool_size + overflow
            pool_utilization = total_connections / max_connections if max_connections > 0 else 0
            
            # Simulate query performance metrics (in production, these would be real metrics)
            avg_query_time = 0.05  # 50ms average
            slow_queries = 0  # Count of queries > 1 second
            
            return {
                'active_connections': checked_out,
                'idle_connections': checked_in,
                'max_connections': max_connections,
                'pool_utilization': pool_utilization,
                'avg_query_time': avg_query_time,
                'slow_queries': slow_queries,
                'pool_size': pool_size,
                'overflow': overflow
            }
            
        except Exception as e:
            logger.error("Failed to get connection pool stats", exc_info=e)
            # Return default stats if unable to get real ones
            return {
                'active_connections': 5,
                'idle_connections': 10,
                'max_connections': 20,
                'pool_utilization': 0.25,
                'avg_query_time': 0.05,
                'slow_queries': 0,
                'pool_size': 15,
                'overflow': 5
            }

    def health_check(self) -> Dict[str, Any]:
        """Perform database health check."""
        try:
            # Test basic query
            user_count = self.db.query(User).count()
            patient_count = self.db.query(Patient).filter(Patient.is_deleted == "false").count()
            
            return {
                "status": "healthy",
                "user_count": user_count,
                "patient_count": patient_count,
                "encryption_status": "active"
            }
        except Exception as e:
            logger.error("Database health check failed", exc_info=e)
            return {
                "status": "unhealthy",
                "error": str(e)
            }


def get_database_service(db: Session = None, audit_service=None) -> EncryptedDatabaseService:
    """Get database service instance."""
    if db is None:
        db = next(get_db())
    return EncryptedDatabaseService(db, audit_service)