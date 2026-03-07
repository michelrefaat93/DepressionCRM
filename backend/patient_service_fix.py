
# FIXED VERSION - Use a constant for encrypted "false" value

class PatientService:
    def __init__(self, db: Session):
        self.db = db
        self.security = security_manager
        self.audit = get_audit_service(db)
        self.db_service = get_database_service(db, self.audit)
        
        # Pre-encrypt common values to ensure consistency
        self._encrypted_false = self.security.encrypt_data("false")
        self._encrypted_true = self.security.encrypt_data("true")
    
    def create_patient(self, patient_data, created_by_user_id, ip_address=None, user_agent=None):
        """Create patient with consistent encrypted values."""
        # ... existing code ...
        
        patient = Patient(
            # ... other fields ...
            is_deleted=self._encrypted_false  # Use pre-encrypted value
        )
        
        # ... rest of method ...
    
    def get_patient_by_id(self, patient_id, user_id, ip_address=None, user_agent=None, decrypt_data=True):
        """Get patient with consistent encrypted value comparison."""
        try:
            # Use pre-encrypted value for consistent comparison
            patient = self.db.query(Patient).filter(
                and_(
                    Patient.id == uuid.UUID(patient_id),
                    Patient.is_deleted == self._encrypted_false  # Use pre-encrypted value
                )
            ).first()
            
            # ... rest of method unchanged ...
            
        except Exception as e:
            logger.error("Patient retrieval failed", exc_info=e, patient_id=patient_id)
            return None
    
    def search_patients(self, user_id, search_criteria=None, page=1, page_size=20, ip_address=None, user_agent=None):
        """Search patients with consistent encrypted value."""
        try:
            # Use pre-encrypted value for consistent comparison
            query = self.db.query(Patient).filter(
                Patient.is_deleted == self._encrypted_false  # Use pre-encrypted value
            )
            
            # ... rest of method unchanged ...
            
        except Exception as e:
            logger.error("Patient search failed", exc_info=e, user_id=user_id)
            return [], 0
    
    def delete_patient(self, patient_id, user_id, ip_address=None, user_agent=None, hard_delete=False):
        """Delete patient with consistent encrypted values."""
        try:
            # ... existing code to get patient ...
            
            if hard_delete:
                # ... hard delete code ...
            else:
                # Soft delete - use pre-encrypted value
                patient.deleted_at = datetime.utcnow()
                patient.is_deleted = self._encrypted_true  # Use pre-encrypted value
            
            # ... rest of method unchanged ...
            
        except Exception as e:
            # ... error handling ...
    
    def _find_duplicate_patient(self, full_name, date_of_birth):
        """Find duplicate with consistent encrypted value."""
        if not full_name or not date_of_birth:
            return None
        
        encrypted_name = self.security.encrypt_data(full_name)
        encrypted_dob = self.security.encrypt_data(date_of_birth)
        
        return self.db.query(Patient).filter(
            and_(
                Patient.full_name == encrypted_name,
                Patient.date_of_birth == encrypted_dob,
                Patient.is_deleted == self._encrypted_false  # Use pre-encrypted value
            )
        ).first()
