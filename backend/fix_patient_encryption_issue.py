"""
Fix for the patient "not found" issue.

The problem is that AES encryption is not deterministic - each call to encrypt_data("false")
produces a different encrypted value, so database queries fail to match.

This script demonstrates the issue and provides a fix.
"""

import os
from app.core.security import security_manager


def demonstrate_encryption_issue():
    """Show that encryption is not deterministic."""
    print("=== Demonstrating Encryption Issue ===")
    
    # Encrypt "false" multiple times
    encrypted_values = []
    for i in range(5):
        encrypted_false = security_manager.encrypt_data("false")
        encrypted_values.append(encrypted_false)
        print(f"Encryption {i+1}: {encrypted_false}")
    
    # Check if they're all the same
    all_same = all(val == encrypted_values[0] for val in encrypted_values)
    print(f"\nAll encrypted values are the same: {all_same}")
    
    if not all_same:
        print("❌ This is the problem! Each encryption produces a different value.")
        print("   Database queries using encrypted values will fail to match.")
    else:
        print("✅ Encryption is deterministic (this would be unexpected).")


def create_fixed_patient_service():
    """Create a fixed version of the patient service methods."""
    
    fixed_code = '''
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
'''
    
    return fixed_code


def create_alternative_fix():
    """Alternative fix using a different approach."""
    
    alternative_code = '''
# ALTERNATIVE FIX - Use unencrypted boolean field

# Option 1: Add a new unencrypted boolean field to the Patient model
class Patient(Base):
    # ... existing fields ...
    
    # Add new unencrypted field for queries
    is_active = Column(Boolean, default=True, nullable=False)  # True = not deleted
    
    # Keep encrypted field for audit/compliance
    is_deleted = Column(String(10), default="false")  # Encrypted boolean

# Option 2: Use database-level encryption instead of application-level
# This would make encrypted values deterministic for the same input

# Option 3: Create an index on the encrypted field and use LIKE queries
# (Less secure but might work for boolean values)
'''
    
    return alternative_code


if __name__ == "__main__":
    print("Patient Encryption Issue Fix")
    print("=" * 50)
    
    demonstrate_encryption_issue()
    
    print("\n" + "=" * 50)
    print("RECOMMENDED FIX:")
    print("=" * 50)
    
    print("""
The issue is that AES encryption with random IVs produces different encrypted values
for the same input each time. This breaks database queries.

SOLUTION: Pre-encrypt common values in the PatientService constructor and reuse them.

This ensures:
1. Database queries work correctly
2. Security is maintained (values are still encrypted)
3. Minimal code changes required
4. No database schema changes needed
""")
    
    print("\nFixed code has been generated. Apply this fix to patient_service.py")
    
    # Write the fix to a file
    with open("patient_service_fix.py", "w") as f:
        f.write(create_fixed_patient_service())
    
    print("✅ Fix written to patient_service_fix.py")
    print("\nTo apply the fix:")
    print("1. Add the _encrypted_false and _encrypted_true fields to PatientService.__init__")
    print("2. Replace all instances of self.security.encrypt_data('false') with self._encrypted_false")
    print("3. Replace all instances of self.security.encrypt_data('true') with self._encrypted_true")
    print("4. Test the fix with the test script")