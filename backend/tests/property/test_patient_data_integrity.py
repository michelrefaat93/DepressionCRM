"""
Property tests for patient data integrity (Property 6).

Tests patient record operations including unique ID generation, field storage,
validation, timestamps, analysis history linkage, and update integrity.

**Validates: Requirements 2.1, 2.2, 2.3, 2.6, 2.7, 2.9**
"""

import pytest
import uuid
from datetime import datetime, date, timedelta
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.strategies import composite
from sqlalchemy.orm import Session

from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User, UserRole
from app.models.analysis import TextAnalysis, VoiceAnalysis
from app.services.patient_service import PatientService, PatientValidationError
from app.core.security import security_manager


# Test data generators
@composite
def valid_patient_data(draw):
    """Generate valid patient data for testing."""
    age = draw(st.integers(min_value=18, max_value=100))
    birth_year = datetime.now().year - age
    
    # Use valid email domains to avoid DNS lookup issues
    valid_domains = ["example.com", "test.com", "example.org"]
    email_local = draw(st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('Ll', 'Nd'))))
    email_domain = draw(st.sampled_from(valid_domains))
    
    return {
        "full_name": draw(st.text(min_size=3, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters=' '))),
        "date_of_birth": f"{birth_year}-{draw(st.integers(min_value=1, max_value=12)):02d}-{draw(st.integers(min_value=1, max_value=28)):02d}",
        "age": age,
        "marital_status": draw(st.sampled_from(["single", "married", "divorced"])),
        "employment_status": draw(st.sampled_from(["student", "employee", "unemployed", "other"])),
        "phone": draw(st.one_of(st.none(), st.text(min_size=10, max_size=15, alphabet=st.characters(whitelist_categories=('Nd',), whitelist_characters='-() ')))),
        "email": draw(st.one_of(st.none(), st.just(f"{email_local}@{email_domain}"))),
        "consent_research": draw(st.booleans()),
        "consent_data_sharing": draw(st.booleans()),
        "privacy_level": draw(st.sampled_from(["standard", "high", "maximum"]))
    }


@composite
def valid_update_data(draw):
    """Generate valid patient update data."""
    fields_to_update = draw(st.lists(
        st.sampled_from(["age", "marital_status", "employment_status", "phone", "email", "privacy_level"]),
        min_size=1,
        max_size=3,
        unique=True
    ))
    
    # Use valid email domains to avoid DNS lookup issues
    valid_domains = ["example.com", "test.com", "example.org"]
    
    update_data = {}
    for field in fields_to_update:
        if field == "age":
            update_data[field] = draw(st.integers(min_value=18, max_value=100))
        elif field == "marital_status":
            update_data[field] = draw(st.sampled_from(["single", "married", "divorced"]))
        elif field == "employment_status":
            update_data[field] = draw(st.sampled_from(["student", "employee", "unemployed", "other"]))
        elif field == "phone":
            update_data[field] = draw(st.text(min_size=10, max_size=15, alphabet=st.characters(whitelist_categories=('Nd',), whitelist_characters='-() ')))
        elif field == "email":
            email_local = draw(st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('Ll', 'Nd'))))
            email_domain = draw(st.sampled_from(valid_domains))
            update_data[field] = f"{email_local}@{email_domain}"
        elif field == "privacy_level":
            update_data[field] = draw(st.sampled_from(["standard", "high", "maximum"]))
    
    return update_data


# Property test for patient data integrity
@hypothesis_settings(max_examples=100, deadline=10000, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    patient_data_list=st.lists(valid_patient_data(), min_size=1, max_size=2)
)
def test_patient_data_integrity_property(db_session: Session, patient_data_list):
    """
    Property 6: Patient Data Integrity
    
    For any patient record operation, the system should:
    - Generate unique patient identifiers (Req 2.1)
    - Store all required fields correctly (Req 2.2)
    - Validate input data (Req 2.3)
    - Maintain timestamps (Req 2.6)
    - Link analysis history (Req 2.7)
    - Maintain referential integrity with updates (Req 2.9)
    
    **Validates: Requirements 2.1, 2.2, 2.3, 2.6, 2.7, 2.9**
    """
    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_password",
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Doctor"),
        is_active=True
    )
    db_session.add(test_user)
    db_session.commit()
    
    # Initialize patient service
    patient_service = PatientService(db_session)
    
    created_patient_ids = set()
    
    for patient_data in patient_data_list:
        # Test patient creation
        patient = patient_service.create_patient(
            patient_data=patient_data,
            created_by_user_id=str(test_user.id),
            ip_address="127.0.0.1",
            user_agent="test-agent"
        )
        
        # Requirement 2.1: Unique patient identifier generation
        assert patient.id is not None, "Patient ID must be generated"
        assert isinstance(patient.id, uuid.UUID), "Patient ID must be UUID"
        assert patient.id not in created_patient_ids, "Patient ID must be unique"
        created_patient_ids.add(patient.id)
        
        # Requirement 2.2: Store all required fields correctly
        # Decrypt to verify storage
        decrypted_name = security_manager.decrypt_data(patient.full_name)
        decrypted_dob = security_manager.decrypt_data(patient.date_of_birth)
        
        assert decrypted_name == patient_data["full_name"], "Full name must be stored correctly"
        assert decrypted_dob == patient_data["date_of_birth"], "Date of birth must be stored correctly"
        assert patient.age == patient_data["age"], "Age must be stored correctly"
        assert patient.marital_status.value == patient_data["marital_status"], "Marital status must be stored correctly"
        assert patient.employment_status.value == patient_data["employment_status"], "Employment status must be stored correctly"
        
        # Requirement 2.3: Data validation (implicitly tested by successful creation)
        # If validation failed, PatientValidationError would have been raised
        
        # Requirement 2.6: Timestamp creation
        assert patient.created_at is not None, "Created timestamp must be set"
        assert isinstance(patient.created_at, datetime), "Created timestamp must be datetime"
        assert patient.updated_at is not None, "Updated timestamp must be set"
        assert isinstance(patient.updated_at, datetime), "Updated timestamp must be datetime"
        
        # Verify timestamps are recent (within last minute)
        now = datetime.utcnow()
        time_diff = (now - patient.created_at).total_seconds()
        assert time_diff < 60, "Created timestamp must be recent"
        
        # Requirement 2.7: Analysis history linkage
        # Create a text analysis linked to this patient
        text_analysis = TextAnalysis(
            id=uuid.uuid4(),
            patient_id=patient.id,
            user_id=test_user.id,
            input_text=security_manager.encrypt_data("Sample text for analysis"),
            word_count=security_manager.encrypt_data("5"),  # Encrypted word count
            depression_score=45.5,
            severity_level="mild",
            model_version="v1.0",
            confidence_score=0.85
        )
        db_session.add(text_analysis)
        db_session.commit()
        db_session.refresh(patient)
        
        # Verify analysis is linked to patient
        assert len(patient.text_analyses) == 1, "Text analysis must be linked to patient"
        assert patient.text_analyses[0].id == text_analysis.id, "Correct analysis must be linked"
        assert patient.analysis_count == 1, "Analysis count must be correct"
        
        # Test analysis history retrieval
        history = patient.get_analysis_history()
        assert len(history) == 1, "Analysis history must contain one entry"
        assert history[0]["type"] == "text", "Analysis type must be correct"
        assert history[0]["id"] == text_analysis.id, "Analysis ID must match"
        
        # Requirement 2.9: Patient record updates maintain data integrity
        # Retrieve patient to ensure it exists
        retrieved_patient = patient_service.get_patient_by_id(
            patient_id=str(patient.id),
            user_id=str(test_user.id),
            decrypt_data=False
        )
        assert retrieved_patient is not None, "Patient must be retrievable"
        
        # Update patient data
        update_data = {"age": patient_data["age"] + 1}
        updated_patient = patient_service.update_patient(
            patient_id=str(patient.id),
            update_data=update_data,
            user_id=str(test_user.id)
        )
        
        # Verify update maintained integrity
        assert updated_patient.id == patient.id, "Patient ID must remain unchanged"
        assert updated_patient.age == patient_data["age"] + 1, "Age must be updated"
        assert updated_patient.updated_at > patient.updated_at, "Updated timestamp must be newer"
        
        # Verify analysis linkage is maintained after update
        db_session.refresh(updated_patient)
        assert len(updated_patient.text_analyses) == 1, "Analysis linkage must be maintained after update"
        assert updated_patient.analysis_count == 1, "Analysis count must be maintained"


# Property test for unique ID generation across multiple patients
@hypothesis_settings(max_examples=100, deadline=5000, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    num_patients=st.integers(min_value=2, max_value=5)
)
def test_unique_patient_id_generation(db_session: Session, num_patients):
    """
    Property: Unique patient ID generation
    
    For any number of patients created, all patient IDs must be unique.
    
    **Validates: Requirement 2.1**
    """
    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_password",
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Doctor"),
        is_active=True
    )
    db_session.add(test_user)
    db_session.commit()
    
    patient_service = PatientService(db_session)
    patient_ids = set()
    
    for i in range(num_patients):
        patient_data = {
            "full_name": f"Patient {i}",
            "date_of_birth": f"1990-01-{(i % 28) + 1:02d}",
            "age": 30 + i,
            "marital_status": "single",
            "employment_status": "employee"
        }
        
        patient = patient_service.create_patient(
            patient_data=patient_data,
            created_by_user_id=str(test_user.id)
        )
        
        # Verify ID is unique
        assert patient.id not in patient_ids, f"Patient ID {patient.id} must be unique"
        patient_ids.add(patient.id)
    
    # Verify all IDs are different
    assert len(patient_ids) == num_patients, "All patient IDs must be unique"


# Property test for field storage and retrieval
@hypothesis_settings(max_examples=100, deadline=5000, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    patient_data=valid_patient_data()
)
def test_patient_field_storage_and_retrieval(db_session: Session, patient_data):
    """
    Property: Patient field storage and retrieval
    
    For any patient data, all fields must be stored correctly and retrievable
    with proper encryption/decryption.
    
    **Validates: Requirements 2.2, 2.3**
    """
    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_password",
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Doctor"),
        is_active=True
    )
    db_session.add(test_user)
    db_session.commit()
    
    patient_service = PatientService(db_session)
    
    # Create patient
    patient = patient_service.create_patient(
        patient_data=patient_data,
        created_by_user_id=str(test_user.id)
    )
    
    # Retrieve patient with decryption
    retrieved_patient = patient_service.get_patient_by_id(
        patient_id=str(patient.id),
        user_id=str(test_user.id),
        decrypt_data=True
    )
    
    # Verify all fields are stored and retrieved correctly
    assert retrieved_patient is not None, "Patient must be retrievable"
    assert retrieved_patient.full_name == patient_data["full_name"], "Full name must match"
    assert retrieved_patient.date_of_birth == patient_data["date_of_birth"], "Date of birth must match"
    assert retrieved_patient.age == patient_data["age"], "Age must match"
    assert retrieved_patient.marital_status.value == patient_data["marital_status"], "Marital status must match"
    assert retrieved_patient.employment_status.value == patient_data["employment_status"], "Employment status must match"
    
    # Verify optional fields
    if patient_data.get("phone"):
        assert retrieved_patient.phone == patient_data["phone"], "Phone must match if provided"
    if patient_data.get("email"):
        assert retrieved_patient.email == patient_data["email"], "Email must match if provided"
    
    # Verify consent fields
    assert retrieved_patient.consent_research == patient_data["consent_research"], "Research consent must match"
    assert retrieved_patient.consent_data_sharing == patient_data["consent_data_sharing"], "Data sharing consent must match"


# Property test for update integrity
@hypothesis_settings(max_examples=100, deadline=5000, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    patient_data=valid_patient_data(),
    update_data=valid_update_data()
)
def test_patient_update_integrity(db_session: Session, patient_data, update_data):
    """
    Property: Patient update integrity
    
    For any patient update, the system must maintain data integrity,
    preserve unchanged fields, and update only specified fields.
    
    **Validates: Requirement 2.9**
    """
    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_password",
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Doctor"),
        is_active=True
    )
    db_session.add(test_user)
    db_session.commit()
    
    patient_service = PatientService(db_session)
    
    # Create patient
    original_patient = patient_service.create_patient(
        patient_data=patient_data,
        created_by_user_id=str(test_user.id)
    )
    
    original_id = original_patient.id
    original_created_at = original_patient.created_at
    
    # Update patient
    updated_patient = patient_service.update_patient(
        patient_id=str(original_patient.id),
        update_data=update_data,
        user_id=str(test_user.id)
    )
    
    # Verify integrity constraints
    assert updated_patient.id == original_id, "Patient ID must not change"
    assert updated_patient.created_at == original_created_at, "Created timestamp must not change"
    assert updated_patient.updated_at > original_created_at, "Updated timestamp must be newer"
    
    # Verify updated fields
    for field, value in update_data.items():
        if field in ["marital_status", "employment_status"]:
            assert getattr(updated_patient, field).value == value, f"{field} must be updated"
        else:
            assert getattr(updated_patient, field) == value, f"{field} must be updated"
    
    # Verify unchanged fields remain the same (check a field not in update_data)
    if "age" not in update_data:
        assert updated_patient.age == patient_data["age"], "Unchanged age must remain the same"


# Property test for analysis history linkage
@hypothesis_settings(max_examples=100, deadline=10000, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    num_analyses=st.integers(min_value=1, max_value=5)
)
def test_analysis_history_linkage(db_session: Session, num_analyses):
    """
    Property: Analysis history linkage
    
    For any patient with analyses, the analysis history must be correctly
    linked and retrievable in chronological order.
    
    **Validates: Requirement 2.7**
    """
    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="hashed_password",
        role=UserRole.DOCTOR,
        first_name=security_manager.encrypt_data("Test"),
        last_name=security_manager.encrypt_data("Doctor"),
        is_active=True
    )
    db_session.add(test_user)
    db_session.commit()
    
    patient_service = PatientService(db_session)
    
    # Create patient
    patient_data = {
        "full_name": "Test Patient",
        "date_of_birth": "1990-01-01",
        "age": 33,
        "marital_status": "single",
        "employment_status": "employee"
    }
    
    patient = patient_service.create_patient(
        patient_data=patient_data,
        created_by_user_id=str(test_user.id)
    )
    
    # Create multiple analyses
    analysis_ids = []
    for i in range(num_analyses):
        analysis = TextAnalysis(
            id=uuid.uuid4(),
            patient_id=patient.id,
            user_id=test_user.id,
            input_text=security_manager.encrypt_data(f"Analysis text {i}"),
            word_count=security_manager.encrypt_data(str(20 + i)),  # Encrypted word count
            depression_score=40.0 + i * 5,
            severity_level="mild",
            model_version="v1.0",
            confidence_score=0.85
        )
        db_session.add(analysis)
        analysis_ids.append(analysis.id)
    
    db_session.commit()
    db_session.refresh(patient)
    
    # Verify analysis count
    assert patient.analysis_count == num_analyses, f"Analysis count must be {num_analyses}"
    assert len(patient.text_analyses) == num_analyses, f"Text analyses count must be {num_analyses}"
    
    # Verify all analyses are linked
    linked_ids = {analysis.id for analysis in patient.text_analyses}
    assert linked_ids == set(analysis_ids), "All analyses must be linked to patient"
    
    # Verify analysis history retrieval
    history = patient.get_analysis_history()
    assert len(history) == num_analyses, "Analysis history must contain all analyses"
    
    # Verify chronological ordering (most recent first)
    for i in range(len(history) - 1):
        assert history[i]["created_at"] >= history[i + 1]["created_at"], \
            "Analysis history must be in chronological order (most recent first)"


if __name__ == "__main__":
    # Run property tests
    print("Running patient data integrity property tests...")
    pytest.main([__file__, "-v"])
