"""
Test to reproduce and fix the "no patient found" error when adding patients.

This test simulates the exact scenario the user is experiencing to identify
the root cause and provide a fix.
"""

import pytest
import uuid
import json
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db, Base
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.core.security import security_manager


# Test database setup
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_patient_issue.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override database dependency for testing."""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module")
def setup_test_db():
    """Set up test database with tables."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def test_client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def test_user_and_token(setup_test_db):
    """Create a test user and authentication token."""
    db = TestingSessionLocal()
    
    try:
        # Create test user
        user = User(
            id=uuid.uuid4(),
            email="test.doctor@example.com",
            password_hash=security_manager.hash_password("testpassword123"),
            role=UserRole.DOCTOR,
            first_name=security_manager.encrypt_data("Test"),
            last_name=security_manager.encrypt_data("Doctor"),
            is_active=True
        )
        
        db.add(user)
        db.commit()
        db.refresh(user)
        
        # Create authentication token
        from app.core.security import create_access_token
        token = create_access_token(data={"sub": str(user.id)})
        
        return user, token
        
    finally:
        db.close()


class TestPatientCreationIssue:
    """Test class to reproduce the patient creation issue."""
    
    def test_patient_creation_end_to_end(self, test_client, test_user_and_token):
        """Test the complete patient creation flow that the user is experiencing."""
        user, token = test_user_and_token
        
        # Patient data that should be valid
        patient_data = {
            "full_name": "John Doe",
            "date_of_birth": "1990-01-01",
            "age": 34,
            "marital_status": "single",
            "employment_status": "employee",
            "phone": "555-1234",
            "email": "john.doe@example.com",
            "consent_research": True,
            "consent_data_sharing": False,
            "privacy_level": "standard"
        }
        
        # Make the API request
        headers = {"Authorization": f"Bearer {token}"}
        response = test_client.post("/api/v1/patients/", json=patient_data, headers=headers)
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        
        # This should succeed but might be failing
        if response.status_code != 201:
            pytest.fail(f"Patient creation failed with status {response.status_code}: {response.text}")
        
        # Verify patient was created
        patient_response = response.json()
        assert "id" in patient_response
        patient_id = patient_response["id"]
        
        # Try to retrieve the patient (this might be where "no patient found" occurs)
        get_response = test_client.get(f"/api/v1/patients/{patient_id}", headers=headers)
        
        print(f"Get response status: {get_response.status_code}")
        print(f"Get response body: {get_response.text}")
        
        if get_response.status_code == 404:
            pytest.fail("Patient not found after creation - this is the bug!")
        
        assert get_response.status_code == 200
        retrieved_patient = get_response.json()
        assert retrieved_patient["full_name"] == "John Doe"
    
    def test_patient_search_after_creation(self, test_client, test_user_and_token):
        """Test that created patients appear in search results."""
        user, token = test_user_and_token
        
        # Create a patient first
        patient_data = {
            "full_name": "Jane Smith",
            "date_of_birth": "1985-05-15",
            "age": 39,
            "marital_status": "married",
            "employment_status": "employee",
            "consent_research": True,
            "consent_data_sharing": True,
            "privacy_level": "standard"
        }
        
        headers = {"Authorization": f"Bearer {token}"}
        create_response = test_client.post("/api/v1/patients/", json=patient_data, headers=headers)
        
        if create_response.status_code != 201:
            pytest.fail(f"Patient creation failed: {create_response.text}")
        
        # Search for patients
        search_response = test_client.get("/api/v1/patients/?page=1&page_size=10", headers=headers)
        
        print(f"Search response status: {search_response.status_code}")
        print(f"Search response body: {search_response.text}")
        
        assert search_response.status_code == 200
        search_results = search_response.json()
        
        # Check if our patient appears in results
        assert "patients" in search_results
        patients = search_results["patients"]
        
        if len(patients) == 0:
            pytest.fail("No patients found in search - this might be the issue!")
        
        # Look for our patient
        found_patient = None
        for patient in patients:
            if patient["full_name"] == "Jane Smith":
                found_patient = patient
                break
        
        if not found_patient:
            pytest.fail("Created patient not found in search results!")
        
        assert found_patient["age"] == 39
        assert found_patient["marital_status"] == "married"
    
    def test_uuid_format_handling(self, test_client, test_user_and_token):
        """Test UUID format handling which might be causing the access permission issue."""
        user, token = test_user_and_token
        
        # Create patient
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
        
        headers = {"Authorization": f"Bearer {token}"}
        create_response = test_client.post("/api/v1/patients/", json=patient_data, headers=headers)
        
        if create_response.status_code != 201:
            pytest.fail(f"Patient creation failed: {create_response.text}")
        
        patient_id = create_response.json()["id"]
        
        # Test different UUID formats that might cause issues
        test_cases = [
            patient_id,  # Standard UUID with hyphens
            patient_id.replace("-", ""),  # UUID without hyphens
            patient_id.upper(),  # Uppercase UUID
            patient_id.lower(),  # Lowercase UUID
        ]
        
        for test_uuid in test_cases:
            print(f"Testing UUID format: {test_uuid}")
            get_response = test_client.get(f"/api/v1/patients/{test_uuid}", headers=headers)
            
            if get_response.status_code == 404:
                print(f"UUID format {test_uuid} failed - this might be the issue!")
                # Don't fail immediately, let's see which formats work
            else:
                print(f"UUID format {test_uuid} worked!")
    
    def test_database_direct_access(self, setup_test_db, test_user_and_token):
        """Test direct database access to see if patients are actually being stored."""
        user, token = test_user_and_token
        
        db = TestingSessionLocal()
        
        try:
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
            
            print(f"Created patient with ID: {patient.id}")
            
            # Try to retrieve it
            retrieved = db.query(Patient).filter(Patient.id == patient.id).first()
            
            if not retrieved:
                pytest.fail("Patient not found in database after direct creation!")
            
            print(f"Retrieved patient: {retrieved.id}")
            
            # Check if the issue is with the encryption/decryption
            print(f"Encrypted full_name: {retrieved.full_name}")
            decrypted_name = security_manager.decrypt_data(retrieved.full_name)
            print(f"Decrypted full_name: {decrypted_name}")
            
            assert decrypted_name == "Direct DB Patient"
            
        finally:
            db.close()


if __name__ == "__main__":
    # Run the tests
    pytest.main([__file__, "-v", "-s"])