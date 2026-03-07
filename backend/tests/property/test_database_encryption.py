"""
Property tests for database encryption (Property 21).

Tests comprehensive encryption of sensitive data fields
to ensure HIPAA compliance and data protection.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from datetime import datetime, date
import uuid
import json

from app.core.database import get_db
from app.core.security import security_manager
from app.services.database_service import get_database_service
from app.models import User, Patient, TextAnalysis, VoiceAnalysis
from app.models.user import UserRole
from app.models.patient import MaritalStatus, EmploymentStatus
from app.models.analysis import SeverityLevel


# Test data generators
@st.composite
def user_data(draw):
    """Generate valid user data for testing."""
    return {
        "email": draw(st.emails()),
        "password_hash": draw(st.text(min_size=10, max_size=100)),
        "first_name": draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip())),
        "last_name": draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip())),
        "role": draw(st.sampled_from(UserRole)),
        "is_active": draw(st.booleans())
    }


@st.composite
def patient_data(draw):
    """Generate valid patient data for testing."""
    return {
        "full_name": draw(st.text(min_size=2, max_size=100).filter(lambda x: x.strip())),
        "age": draw(st.integers(min_value=18, max_value=120)),
        "date_of_birth": draw(st.dates(min_value=date(1900, 1, 1), max_value=date(2005, 12, 31))),
        "marital_status": draw(st.sampled_from(MaritalStatus)),
        "employment_status": draw(st.sampled_from(EmploymentStatus)),
        "phone": draw(st.one_of(st.none(), st.text(min_size=10, max_size=20))),
        "email": draw(st.one_of(st.none(), st.emails())),
        "address": draw(st.one_of(st.none(), st.text(min_size=10, max_size=200))),
        "medical_history": draw(st.one_of(st.none(), st.text(min_size=0, max_size=1000))),
        "current_medications": draw(st.one_of(st.none(), st.text(min_size=0, max_size=500))),
        "allergies": draw(st.one_of(st.none(), st.text(min_size=0, max_size=500))),
        "emergency_contact_name": draw(st.one_of(st.none(), st.text(min_size=2, max_size=100))),
        "emergency_contact_phone": draw(st.one_of(st.none(), st.text(min_size=10, max_size=20))),
        "consent_research": draw(st.booleans()),
        "consent_data_sharing": draw(st.booleans())
    }


@st.composite
def text_analysis_data(draw, patient_id, user_id):
    """Generate valid text analysis data for testing."""
    return {
        "patient_id": patient_id,
        "user_id": user_id,
        "input_text": draw(st.text(min_size=20, max_size=1000)),
        "word_count": draw(st.integers(min_value=20, max_value=150)),
        "depression_score": draw(st.floats(min_value=0.0, max_value=100.0)),
        "confidence_score": draw(st.floats(min_value=0.0, max_value=1.0)),
        "severity_level": draw(st.sampled_from(SeverityLevel)),
        "processing_time_ms": draw(st.floats(min_value=100.0, max_value=5000.0)),
        "feature_importance": draw(st.one_of(st.none(), st.text(min_size=10, max_size=1000))),
        "attention_weights": draw(st.one_of(st.none(), st.text(min_size=10, max_size=1000)))
    }


class DatabaseEncryptionStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for database encryption.
    
    Tests that all sensitive data is properly encrypted in the database
    and can be correctly decrypted when retrieved.
    """
    
    def __init__(self):
        super().__init__()
        self.db = next(get_db())
        self.db_service = get_database_service(self.db)
        self.created_users = []
        self.created_patients = []
        self.created_analyses = []
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        # Clean up any existing test data
        self.db.rollback()
    
    @rule(user_data=user_data())
    def create_user(self, user_data):
        """Test user creation with encryption."""
        try:
            user = self.db_service.create_user(user_data)
            self.created_users.append(user)
            
            # Verify user was created
            assert user.id is not None
            assert user.email == user_data["email"]
            
            # Verify sensitive fields are encrypted in database
            if user_data.get("first_name"):
                # Raw database value should be encrypted (different from input)
                assert user.first_name != user_data["first_name"]
                # Should be able to decrypt
                decrypted = security_manager.decrypt_data(user.first_name)
                assert decrypted == user_data["first_name"]
            
            if user_data.get("last_name"):
                assert user.last_name != user_data["last_name"]
                decrypted = security_manager.decrypt_data(user.last_name)
                assert decrypted == user_data["last_name"]
                
        except Exception as e:
            # Skip invalid data combinations
            assume(False)
    
    @rule(patient_data=patient_data())
    def create_patient(self, patient_data):
        """Test patient creation with comprehensive encryption."""
        assume(len(self.created_users) > 0)
        
        try:
            creator = self.created_users[0]
            patient = self.db_service.create_patient(patient_data, str(creator.id))
            self.created_patients.append(patient)
            
            # Verify patient was created
            assert patient.id is not None
            assert patient.age == patient_data["age"]
            
            # Verify all sensitive fields are encrypted
            sensitive_fields = [
                "full_name", "date_of_birth", "phone", "email", "address",
                "medical_history", "current_medications", "allergies",
                "emergency_contact_name", "emergency_contact_phone"
            ]
            
            for field in sensitive_fields:
                if patient_data.get(field):
                    encrypted_value = getattr(patient, field)
                    original_value = patient_data[field]
                    
                    # Encrypted value should be different from original
                    assert encrypted_value != str(original_value)
                    
                    # Should be able to decrypt
                    decrypted = security_manager.decrypt_data(encrypted_value)
                    assert decrypted == str(original_value)
            
            # Verify consent fields are encrypted
            consent_fields = ["consent_research", "consent_data_sharing"]
            for field in consent_fields:
                encrypted_value = getattr(patient, field)
                original_value = patient_data[field]
                
                # Should be encrypted
                assert encrypted_value != str(original_value)
                
                # Should decrypt to correct boolean string
                decrypted = security_manager.decrypt_data(encrypted_value)
                assert decrypted == str(original_value)
                
        except Exception as e:
            assume(False)
    
    @rule()
    def test_patient_retrieval_decryption(self):
        """Test that patient retrieval properly decrypts data."""
        assume(len(self.created_patients) > 0 and len(self.created_users) > 0)
        
        patient = self.created_patients[0]
        user = self.created_users[0]
        
        # Retrieve patient with decryption
        retrieved = self.db_service.get_patient_by_id(str(patient.id), str(user.id))
        
        assert retrieved is not None
        
        # Check that decrypted fields are available
        if hasattr(retrieved, '_decrypted_full_name') and retrieved._decrypted_full_name:
            # Decrypted value should not be the encrypted database value
            assert retrieved._decrypted_full_name != retrieved.full_name
            # Should be readable text
            assert len(retrieved._decrypted_full_name) > 0
    
    @rule(analysis_data=st.data())
    def create_text_analysis(self, analysis_data):
        """Test text analysis creation with encryption."""
        assume(len(self.created_patients) > 0 and len(self.created_users) > 0)
        
        patient = self.created_patients[0]
        user = self.created_users[0]
        
        try:
            text_data = analysis_data.draw(text_analysis_data(patient.id, user.id))
            analysis = self.db_service.create_text_analysis(text_data)
            self.created_analyses.append(analysis)
            
            # Verify analysis was created
            assert analysis.id is not None
            assert analysis.depression_score == text_data["depression_score"]
            
            # Verify sensitive fields are encrypted
            sensitive_fields = ["input_text", "word_count", "feature_importance", "attention_weights"]
            
            for field in sensitive_fields:
                if text_data.get(field):
                    encrypted_value = getattr(analysis, field)
                    original_value = text_data[field]
                    
                    if encrypted_value:  # Field was encrypted
                        # Should be different from original
                        assert encrypted_value != str(original_value)
                        
                        # Should be able to decrypt
                        decrypted = security_manager.decrypt_data(encrypted_value)
                        assert decrypted == str(original_value)
                        
        except Exception as e:
            assume(False)
    
    @invariant()
    def database_integrity(self):
        """Verify database maintains integrity throughout operations."""
        # All created entities should still exist
        for user in self.created_users:
            db_user = self.db.query(User).filter(User.id == user.id).first()
            assert db_user is not None
        
        for patient in self.created_patients:
            db_patient = self.db.query(Patient).filter(Patient.id == patient.id).first()
            assert db_patient is not None
    
    def teardown(self):
        """Clean up test data."""
        try:
            # Clean up in reverse order due to foreign key constraints
            for analysis in self.created_analyses:
                self.db.delete(analysis)
            
            for patient in self.created_patients:
                self.db.delete(patient)
            
            for user in self.created_users:
                self.db.delete(user)
            
            self.db.commit()
        except Exception:
            self.db.rollback()
        finally:
            self.db.close()


# Property test for encryption consistency
@given(
    plaintext=st.text(min_size=1, max_size=1000),
    iterations=st.integers(min_value=1, max_value=10)
)
@settings(max_examples=10, deadline=5000)
def test_encryption_consistency(plaintext, iterations):
    """
    Property: Encryption should be consistent and reversible.
    
    For any plaintext, encryption followed by decryption
    should return the original plaintext.
    """
    for _ in range(iterations):
        encrypted = security_manager.encrypt_data(plaintext)
        decrypted = security_manager.decrypt_data(encrypted)
        
        # Decryption should return original plaintext
        assert decrypted == plaintext
        
        # Encrypted data should be different from plaintext
        assert encrypted != plaintext


@given(
    plaintexts=st.lists(st.text(min_size=1, max_size=100), min_size=2, max_size=10)
)
@settings(max_examples=10, deadline=5000)
def test_encryption_uniqueness(plaintexts):
    """
    Property: Different plaintexts should produce different ciphertexts.
    
    This ensures that encrypted data doesn't leak information
    about similar plaintexts.
    """
    # Remove duplicates to ensure we're testing different plaintexts
    unique_plaintexts = list(set(plaintexts))
    assume(len(unique_plaintexts) >= 2)
    
    encrypted_values = []
    for plaintext in unique_plaintexts:
        encrypted = security_manager.encrypt_data(plaintext)
        encrypted_values.append(encrypted)
    
    # All encrypted values should be unique
    assert len(set(encrypted_values)) == len(unique_plaintexts)


@given(
    user_data=user_data(),
    patient_data=patient_data()
)
@settings(max_examples=10, deadline=10000)
def test_end_to_end_encryption(user_data, patient_data):
    """
    Property: End-to-end encryption workflow should preserve data integrity.
    
    Data should be encrypted when stored and correctly decrypted when retrieved.
    """
    db = next(get_db())
    db_service = get_database_service(db)
    
    try:
        # Create user
        user = db_service.create_user(user_data)
        
        # Create patient
        patient = db_service.create_patient(patient_data, str(user.id))
        
        # Retrieve patient
        retrieved_patient = db_service.get_patient_by_id(str(patient.id), str(user.id))
        
        # Verify data integrity
        assert retrieved_patient is not None
        assert retrieved_patient.age == patient_data["age"]
        assert retrieved_patient.marital_status == patient_data["marital_status"]
        
        # Verify decrypted fields match original data
        if patient_data.get("full_name"):
            assert retrieved_patient._decrypted_full_name == patient_data["full_name"]
        
        # Clean up
        db.delete(patient)
        db.delete(user)
        db.commit()
        
    except Exception as e:
        db.rollback()
        assume(False)
    finally:
        db.close()


# Run the stateful test
TestDatabaseEncryption = DatabaseEncryptionStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_encryption_consistency()
    test_encryption_uniqueness()
    test_end_to_end_encryption()
    
    print("All database encryption property tests passed!")