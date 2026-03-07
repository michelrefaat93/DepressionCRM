"""
Simple test to reproduce the "no patient found" error.

This test focuses on the core issue without complex setup.
"""

import pytest
import uuid
import os
from datetime import datetime
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.core.security import security_manager
from app.services.patient_service import PatientService


# Simple test database
TEST_DB_PATH = "test_patient_debug.db"
SQLALCHEMY_DATABASE_URL = f"sqlite:///./{TEST_DB_PATH}"


def setup_test_database():
    """Set up a clean test database."""
    # Remove existing test database
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)
    
    # Create new database
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine


def create_test_user(db_session):
    """Create a test user for patient operations."""
    user = User(
        id=uuid.uuid4(),
        email=f"test.user.{uuid.uuid4().hex[:8]}@example.com",  # Unique email
        password_hash=security_manager.hash_password("testpassword123"),
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("User"),
        is_active=True
    )
    
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


class TestPatientIssueSimple:
    """Simple test to identify the patient creation issue."""
    
    def test_patient_creation_and_retrieval(self):
        """Test the core patient creation and retrieval flow."""
        print("\n=== Testing Patient Creation and Retrieval ===")
        
        # Setup database
        engine = setup_test_database()
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = SessionLocal()
        
        try:
            # Create test user
            print("1. Creating test user...")
            user = create_test_user(db)
            print(f"   Created user: {user.id} ({user.email})")
            
            # Create patient service
            print("2. Creating patient service...")
            patient_service = PatientService(db)
            
            # Patient data
            patient_data = {
                "full_name": "Test Patient",
                "date_of_birth": "1990-01-01",
                "age": 34,
                "marital_status": "single",
                "employment_status": "employee",
                "consent_research": True,
                "consent_data_sharing": False,
                "privacy_level": "standard"
            }
            
            # Create patient
            print("3. Creating patient...")
            try:
                patient = patient_service.create_patient(
                    patient_data=patient_data,
                    created_by_user_id=str(user.id),
                    ip_address="127.0.0.1",
                    user_agent="test-agent"
                )
                print(f"   Created patient: {patient.id}")
                print(f"   Patient name: {patient.full_name}")
                print(f"   Patient age: {patient.age}")
                
            except Exception as e:
                print(f"   ERROR creating patient: {e}")
                raise
            
            # Try to retrieve the patient
            print("4. Retrieving patient...")
            try:
                retrieved_patient = patient_service.get_patient_by_id(
                    patient_id=str(patient.id),
                    user_id=str(user.id),
                    ip_address="127.0.0.1",
                    user_agent="test-agent"
                )
                
                if retrieved_patient:
                    print(f"   SUCCESS: Retrieved patient {retrieved_patient.id}")
                    print(f"   Name: {retrieved_patient.full_name}")
                    print(f"   Age: {retrieved_patient.age}")
                else:
                    print("   ERROR: Patient not found after creation!")
                    print("   This is likely the bug you're experiencing!")
                    
                    # Let's debug this
                    print("\n=== DEBUGGING ===")
                    
                    # Check if patient exists in database
                    db_patient = db.query(Patient).filter(Patient.id == patient.id).first()
                    if db_patient:
                        print(f"   Patient EXISTS in database: {db_patient.id}")
                        print(f"   is_deleted field: {db_patient.is_deleted}")
                        
                        # Check if it's marked as deleted
                        try:
                            is_deleted_decrypted = security_manager.decrypt_data(db_patient.is_deleted)
                            print(f"   is_deleted decrypted: {is_deleted_decrypted}")
                        except Exception as decrypt_error:
                            print(f"   ERROR decrypting is_deleted: {decrypt_error}")
                        
                        # Check access permission
                        has_access = patient_service._check_patient_access_permission(db_patient, str(user.id))
                        print(f"   Access permission check: {has_access}")
                        
                    else:
                        print("   Patient NOT FOUND in database!")
                        
                    return False
                    
            except Exception as e:
                print(f"   ERROR retrieving patient: {e}")
                raise
            
            # Test search functionality
            print("5. Testing patient search...")
            try:
                patients, total_count = patient_service.search_patients(
                    user_id=str(user.id),
                    search_criteria=None,
                    page=1,
                    page_size=10
                )
                
                print(f"   Found {total_count} patients in search")
                if total_count > 0:
                    print(f"   First patient: {patients[0].full_name}")
                else:
                    print("   No patients found in search - this might be the issue!")
                    
            except Exception as e:
                print(f"   ERROR in patient search: {e}")
                raise
            
            print("\n=== Test completed successfully! ===")
            return True
            
        finally:
            db.close()
    
    def test_uuid_format_issue(self):
        """Test the UUID format handling issue we saw in the failing test."""
        print("\n=== Testing UUID Format Issue ===")
        
        # Setup database
        engine = setup_test_database()
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = SessionLocal()
        
        try:
            # Create test user
            user = create_test_user(db)
            patient_service = PatientService(db)
            
            # Create a patient
            patient_data = {
                "full_name": "UUID Test Patient",
                "date_of_birth": "1992-03-10",
                "age": 32,
                "marital_status": "single",
                "employment_status": "student",
                "consent_research": False,
                "consent_data_sharing": False,
                "privacy_level": "standard"
            }
            
            patient = patient_service.create_patient(
                patient_data=patient_data,
                created_by_user_id=str(user.id)
            )
            
            print(f"Created patient with ID: {patient.id}")
            print(f"User ID: {user.id}")
            print(f"Patient created_by: {patient.created_by}")
            
            # Test the access permission check directly
            print("\nTesting access permission check...")
            
            # Test with different UUID formats
            test_user_ids = [
                str(user.id),  # Standard UUID with hyphens
                str(user.id).replace("-", ""),  # UUID without hyphens
                str(user.id).upper(),  # Uppercase
                str(user.id).lower(),  # Lowercase
            ]
            
            for test_user_id in test_user_ids:
                print(f"Testing user ID format: {test_user_id}")
                try:
                    has_access = patient_service._check_patient_access_permission(patient, test_user_id)
                    print(f"  Access granted: {has_access}")
                except Exception as e:
                    print(f"  ERROR: {e}")
            
            print("\n=== UUID Format Test completed ===")
            
        finally:
            db.close()
    
    def test_database_direct_check(self):
        """Check what's actually in the database."""
        print("\n=== Direct Database Check ===")
        
        # Setup database
        engine = setup_test_database()
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        db = SessionLocal()
        
        try:
            # Create test user and patient directly
            user = create_test_user(db)
            
            # Create patient directly in database
            patient = Patient(
                id=uuid.uuid4(),
                full_name=security_manager.encrypt_data("Direct DB Patient"),
                date_of_birth=security_manager.encrypt_data("1988-07-20"),
                age=36,
                marital_status=MaritalStatus.DIVORCED,
                employment_status=EmploymentStatus.UNEMPLOYED,
                consent_research=security_manager.encrypt_data("false"),
                consent_data_sharing=security_manager.encrypt_data("false"),
                privacy_level="standard",
                created_by=user.id,
                is_deleted=security_manager.encrypt_data("false")
            )
            
            db.add(patient)
            db.commit()
            db.refresh(patient)
            
            print(f"Created patient directly: {patient.id}")
            
            # Query all patients
            all_patients = db.query(Patient).all()
            print(f"Total patients in database: {len(all_patients)}")
            
            for p in all_patients:
                print(f"  Patient {p.id}:")
                print(f"    created_by: {p.created_by}")
                print(f"    is_deleted: {p.is_deleted}")
                try:
                    is_deleted_val = security_manager.decrypt_data(p.is_deleted)
                    print(f"    is_deleted (decrypted): {is_deleted_val}")
                except Exception as e:
                    print(f"    is_deleted (decrypt error): {e}")
            
            # Test the query that the service uses
            print("\nTesting service query...")
            service_query = db.query(Patient).filter(
                Patient.id == patient.id,
                Patient.is_deleted == security_manager.encrypt_data("false")
            )
            
            found_patient = service_query.first()
            if found_patient:
                print(f"Service query found patient: {found_patient.id}")
            else:
                print("Service query did NOT find patient!")
                
                # Let's see what the encrypted "false" value looks like
                encrypted_false = security_manager.encrypt_data("false")
                print(f"Encrypted 'false' value: {encrypted_false}")
                print(f"Patient's is_deleted value: {patient.is_deleted}")
                print(f"Values match: {encrypted_false == patient.is_deleted}")
            
        finally:
            db.close()


if __name__ == "__main__":
    # Run the tests
    test_instance = TestPatientIssueSimple()
    
    print("Running patient issue tests...")
    
    try:
        test_instance.test_patient_creation_and_retrieval()
    except Exception as e:
        print(f"Test 1 failed: {e}")
    
    try:
        test_instance.test_uuid_format_issue()
    except Exception as e:
        print(f"Test 2 failed: {e}")
    
    try:
        test_instance.test_database_direct_check()
    except Exception as e:
        print(f"Test 3 failed: {e}")
    
    print("\nAll tests completed!")