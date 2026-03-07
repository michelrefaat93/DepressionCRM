"""
Test the patient encryption fix.
"""

import os
import uuid
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.core.security import security_manager
from app.services.patient_service import PatientService


# Test database
TEST_DB_PATH = "test_patient_fix.db"
SQLALCHEMY_DATABASE_URL = f"sqlite:///./{TEST_DB_PATH}"


def setup_test_database():
    """Set up a clean test database."""
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)
    
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine


def create_test_user(db_session):
    """Create a test user."""
    user = User(
        id=uuid.uuid4(),
        email=f"test.fix.{uuid.uuid4().hex[:8]}@example.com",
        password_hash=security_manager.hash_password("testpassword123"),
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Fix"),
        is_active=True
    )
    
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_patient_fix():
    """Test that the patient creation and retrieval now works."""
    print("=== Testing Patient Fix ===")
    
    # Setup
    engine = setup_test_database()
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    try:
        # Create user
        print("1. Creating test user...")
        user = create_test_user(db)
        print(f"   User created: {user.id}")
        
        # Create patient service
        print("2. Creating patient service...")
        patient_service = PatientService(db)
        print(f"   Pre-encrypted false value: {patient_service._encrypted_false}")
        print(f"   Pre-encrypted true value: {patient_service._encrypted_true}")
        
        # Create patient
        print("3. Creating patient...")
        patient_data = {
            "full_name": "Fixed Patient",
            "date_of_birth": "1985-12-25",
            "age": 39,
            "marital_status": "married",
            "employment_status": "employee",
            "consent_research": True,
            "consent_data_sharing": True,
            "privacy_level": "standard"
        }
        
        patient = patient_service.create_patient(
            patient_data=patient_data,
            created_by_user_id=str(user.id),
            ip_address="127.0.0.1",
            user_agent="test-fix"
        )
        
        print(f"   Patient created: {patient.id}")
        print(f"   Patient is_deleted field: {patient.is_deleted}")
        print(f"   Matches pre-encrypted false: {patient.is_deleted == patient_service._encrypted_false}")
        
        # Try to retrieve the patient
        print("4. Retrieving patient...")
        retrieved_patient = patient_service.get_patient_by_id(
            patient_id=str(patient.id),
            user_id=str(user.id),
            ip_address="127.0.0.1",
            user_agent="test-fix"
        )
        
        if retrieved_patient:
            print(f"   ✅ SUCCESS! Retrieved patient: {retrieved_patient.id}")
            print(f"   Name: {retrieved_patient.full_name}")
            print(f"   Age: {retrieved_patient.age}")
        else:
            print("   ❌ FAILED! Patient still not found.")
            return False
        
        # Test search
        print("5. Testing patient search...")
        patients, total_count = patient_service.search_patients(
            user_id=str(user.id),
            search_criteria=None,
            page=1,
            page_size=10
        )
        
        print(f"   Found {total_count} patients")
        if total_count > 0:
            print(f"   ✅ SUCCESS! First patient: {patients[0].full_name}")
        else:
            print("   ❌ FAILED! No patients found in search.")
            return False
        
        # Test creating another patient
        print("6. Creating second patient...")
        patient_data_2 = {
            "full_name": "Second Patient",
            "date_of_birth": "1992-06-15",
            "age": 32,
            "marital_status": "single",
            "employment_status": "student",
            "consent_research": False,
            "consent_data_sharing": False,
            "privacy_level": "high"
        }
        
        patient_2 = patient_service.create_patient(
            patient_data=patient_data_2,
            created_by_user_id=str(user.id)
        )
        
        print(f"   Second patient created: {patient_2.id}")
        
        # Search again
        print("7. Searching for both patients...")
        patients, total_count = patient_service.search_patients(
            user_id=str(user.id)
        )
        
        print(f"   Found {total_count} patients total")
        if total_count == 2:
            print("   ✅ SUCCESS! Both patients found.")
            for i, p in enumerate(patients):
                print(f"     Patient {i+1}: {p.full_name} (age {p.age})")
        else:
            print(f"   ❌ Expected 2 patients, found {total_count}")
            return False
        
        print("\n🎉 ALL TESTS PASSED! The fix works!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        db.close()


if __name__ == "__main__":
    print("Testing Patient Encryption Fix")
    print("=" * 50)
    
    success = test_patient_fix()
    
    if success:
        print("\n✅ Fix verified! The 'no patient found' issue should be resolved.")
        print("\nWhat was fixed:")
        print("- Pre-encrypted common values in PatientService constructor")
        print("- Used consistent encrypted values for database queries")
        print("- Patient creation and retrieval now work correctly")
        print("- Patient search functionality restored")
    else:
        print("\n❌ Fix verification failed. Additional debugging needed.")
    
    # Cleanup
    if os.path.exists(TEST_DB_PATH):
        try:
            os.remove(TEST_DB_PATH)
        except:
            pass