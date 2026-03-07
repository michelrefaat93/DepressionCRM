"""
Create test patients with proper encryption.
"""
import sys
import uuid
from datetime import datetime, date

from app.core.database import SessionLocal
from app.core.security import security_manager
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User

def create_test_patients():
    """Create test patients with proper encryption."""
    db = SessionLocal()
    
    try:
        # Get the test user to use as creator
        test_user = db.query(User).filter(User.email == "testuser@example.com").first()
        if not test_user:
            print("❌ Test user not found! Please create test user first.")
            return False
        
        print(f"✅ Found test user: {test_user.email} (ID: {test_user.id})")
        
        # Define test patients
        patients_data = [
            {
                "full_name": "John Doe",
                "date_of_birth": "1992-05-15",
                "age": 34,
                "marital_status": "single",
                "employment_status": "employee",
                "email": "john.doe@example.com",
                "phone": "+1-555-0101"
            },
            {
                "full_name": "Jane Smith",
                "date_of_birth": "1987-08-22",
                "age": 39,
                "marital_status": "married",
                "employment_status": "employee",
                "email": "jane.smith@example.com",
                "phone": "+1-555-0102"
            },
            {
                "full_name": "Bob Johnson",
                "date_of_birth": "1994-03-10",
                "age": 32,
                "marital_status": "single",
                "employment_status": "student",
                "email": "bob.johnson@example.com",
                "phone": "+1-555-0103"
            },
            {
                "full_name": "Alice Williams",
                "date_of_birth": "1980-11-30",
                "age": 46,
                "marital_status": "divorced",
                "employment_status": "employee",
                "email": "alice.williams@example.com",
                "phone": "+1-555-0104"
            }
        ]
        
        created_count = 0
        
        for patient_data in patients_data:
            # Encrypt sensitive fields
            encrypted_name = security_manager.encrypt_data(patient_data["full_name"])
            encrypted_dob = security_manager.encrypt_data(patient_data["date_of_birth"])
            encrypted_email = security_manager.encrypt_data(patient_data["email"])
            encrypted_phone = security_manager.encrypt_data(patient_data["phone"])
            
            # Create patient
            patient = Patient(
                id=uuid.uuid4(),
                full_name=encrypted_name,
                date_of_birth=encrypted_dob,
                age=patient_data["age"],
                marital_status=MaritalStatus(patient_data["marital_status"]),
                employment_status=EmploymentStatus(patient_data["employment_status"]),
                email=encrypted_email,
                phone=encrypted_phone,
                consent_research=security_manager.encrypt_data("false"),
                consent_data_sharing=security_manager.encrypt_data("false"),
                privacy_level="standard",
                created_by=test_user.id,
                is_deleted=security_manager.encrypt_data("false")
            )
            
            db.add(patient)
            db.commit()
            db.refresh(patient)
            
            # Verify encryption worked
            decrypted_name = security_manager.decrypt_data(patient.full_name)
            print(f"✅ Created patient: {decrypted_name} (Age: {patient.age})")
            created_count += 1
        
        print(f"\n✅ Successfully created {created_count} patients!")
        return True
        
    except Exception as e:
        print(f"❌ Error creating patients: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    success = create_test_patients()
    sys.exit(0 if success else 1)
