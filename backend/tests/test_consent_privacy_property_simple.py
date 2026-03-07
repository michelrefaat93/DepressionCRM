"""
Property tests for consent and privacy (Property 22).

Tests comprehensive consent and privacy functionality including
explicit consent acknowledgment, GDPR-compliant data handling,
and right to deletion with comprehensive audit logging.

**Validates: Requirements 6.3, 6.4**
"""

import pytest
from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import uuid
from typing import Dict, List, Optional, Any

from app.core.database import get_db, get_transaction
from app.services.consent_service import (
    get_consent_service, ConsentService, ConsentType, ConsentError
)
from app.services.gdpr_service import (
    get_gdpr_service, GDPRService, GDPRError, GDPRRequestType
)
from app.services.auth_service import get_auth_service
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.analysis import TextAnalysis, VoiceAnalysis
from app.core.security import security_manager


# Test data generators
@st.composite
def simple_patient_data(draw):
    """Generate simple valid patient data."""
    return {
        "full_name": draw(st.text(min_size=5, max_size=50, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Zs')))),
        "age": draw(st.integers(min_value=18, max_value=100)),
        "date_of_birth": draw(st.dates(min_value=datetime(1920, 1, 1).date(), 
                                     max_value=datetime(2005, 1, 1).date())),
        "marital_status": draw(st.sampled_from(MaritalStatus)),
        "employment_status": draw(st.sampled_from(EmploymentStatus))
    }


@st.composite
def simple_user_data(draw):
    """Generate simple valid user data."""
    # Use UUID to ensure uniqueness across all Hypothesis runs
    unique_id = str(uuid.uuid4())[:8]
    timestamp = int(datetime.utcnow().timestamp() * 1000000)
    return {
        "email": f"test_{unique_id}_{timestamp}@example.com",
        "password": "SecurePassword123!",
        "first_name": draw(st.text(min_size=2, max_size=20, alphabet=st.characters(whitelist_categories=('Lu', 'Ll')))),
        "last_name": draw(st.text(min_size=2, max_size=20, alphabet=st.characters(whitelist_categories=('Lu', 'Ll')))),
        "role": draw(st.sampled_from(UserRole))
    }


@st.composite
def simple_consent_data(draw):
    """Generate simple consent operation data."""
    return {
        "consent_type": draw(st.sampled_from(ConsentType)),
        "purpose": draw(st.text(min_size=10, max_size=100, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Zs')))),
        "reason": draw(st.text(min_size=10, max_size=100, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Zs'))))
    }


@given(
    patient_data=simple_patient_data(),
    user_data=simple_user_data(),
    consent_data=simple_consent_data()
)
@settings(max_examples=2, deadline=8000, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_consent_and_privacy_property(patient_data, user_data, consent_data, db_session):
    """
    Property 22: Consent and Privacy
    
    For any patient data access, explicit consent acknowledgment should be required,
    and the system should implement GDPR-compliant data handling including right to deletion.
    
    **Validates: Requirements 6.3, 6.4**
    """
    db = db_session
    consent_service = get_consent_service()
    gdpr_service = get_gdpr_service()
    auth_service = get_auth_service(db)
    
    try:
        # Create user
        user = auth_service.register_user(
            email=user_data["email"],
            password=user_data["password"],
            first_name=user_data["first_name"],
            last_name=user_data["last_name"],
            role=user_data["role"]
        )
        
        # Create patient
        patient = Patient(
            full_name=security_manager.encrypt_data(patient_data["full_name"]),
            age=patient_data["age"],
            date_of_birth=security_manager.encrypt_data(str(patient_data["date_of_birth"])),
            marital_status=patient_data["marital_status"],
            employment_status=patient_data["employment_status"],
            created_by=user.id
        )
        
        db.add(patient)
        db.commit()
        
        # Test 1: Consent requirement enforcement (should fail without consent)
        with pytest.raises(ConsentError):
            consent_service.require_consent_acknowledgment(
                patient_id=str(patient.id),
                consent_type=consent_data["consent_type"],
                user_id=str(user.id),
                operation="test_operation",
                db=db
            )
        
        # Test 2: Grant consent
        success = consent_service.grant_consent(
            patient_id=str(patient.id),
            consent_type=consent_data["consent_type"],
            granted_by_user_id=str(user.id),
            purpose=consent_data["purpose"],
            db=db
        )
        assert success is True
        
        # Test 3: Verify consent is granted
        has_consent = consent_service.check_consent(
            patient_id=str(patient.id),
            consent_type=consent_data["consent_type"],
            db=db
        )
        assert has_consent is True
        
        # Test 4: Consent requirement enforcement (should succeed with consent)
        result = consent_service.require_consent_acknowledgment(
            patient_id=str(patient.id),
            consent_type=consent_data["consent_type"],
            user_id=str(user.id),
            operation="test_operation",
            db=db
        )
        assert result is True
        
        # Test 5: Get consent status
        consent_status = consent_service.get_consent_status(
            patient_id=str(patient.id),
            db=db
        )
        assert isinstance(consent_status, dict)
        assert "research" in consent_status
        assert "data_sharing" in consent_status
        
        # Test 6: GDPR data export
        export_data = gdpr_service.export_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            include_analyses=True,
            db=db
        )
        
        assert isinstance(export_data, dict)
        assert "patient_id" in export_data
        assert "personal_information" in export_data
        assert export_data["personal_information"]["full_name"] == patient_data["full_name"]
        assert export_data["personal_information"]["age"] == patient_data["age"]
        
        # Test 7: GDPR data rectification
        updates = {"full_name": "Updated Name"}
        rectify_result = gdpr_service.rectify_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            updates=updates,
            db=db
        )
        
        assert isinstance(rectify_result, dict)
        assert "updated_fields" in rectify_result
        assert "full_name" in rectify_result["updated_fields"]
        
        # Test 8: Consent revocation
        revoke_success = consent_service.revoke_consent(
            patient_id=str(patient.id),
            consent_type=consent_data["consent_type"],
            revoked_by_user_id=str(user.id),
            reason=consent_data["reason"],
            db=db
        )
        assert revoke_success is True
        
        # Test 9: Verify consent is revoked
        has_consent_after_revoke = consent_service.check_consent(
            patient_id=str(patient.id),
            consent_type=consent_data["consent_type"],
            db=db
        )
        assert has_consent_after_revoke is False
        
        # Test 10: GDPR soft deletion
        delete_result = gdpr_service.delete_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            reason="Test deletion",
            hard_delete=False,
            db=db
        )
        
        assert isinstance(delete_result, dict)
        assert delete_result["deletion_type"] == "soft_delete"
        assert "total_records_affected" in delete_result
        
        # Clean up
        db.delete(patient)
        db.delete(user)
        db.commit()
        
    except Exception as e:
        db.rollback()
        # Re-raise the exception to fail the test properly
        raise e


@given(
    patient_data=simple_patient_data(),
    user_data=simple_user_data()
)
@settings(max_examples=2, deadline=5000, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_consent_consistency_property(patient_data, user_data, db_session):
    """
    Property: Consent status should be consistent across operations.
    
    For any consent operations, the consent status should remain consistent
    and properly reflect granted/revoked states.
    """
    db = db_session
    consent_service = get_consent_service()
    auth_service = get_auth_service(db)
    
    try:
        # Create user and patient
        user = auth_service.register_user(
            email=user_data["email"],
            password=user_data["password"],
            first_name=user_data["first_name"],
            last_name=user_data["last_name"],
            role=user_data["role"]
        )
        
        patient = Patient(
            full_name=security_manager.encrypt_data(patient_data["full_name"]),
            age=patient_data["age"],
            date_of_birth=security_manager.encrypt_data(str(patient_data["date_of_birth"])),
            marital_status=patient_data["marital_status"],
            employment_status=patient_data["employment_status"],
            created_by=user.id
        )
        
        db.add(patient)
        db.commit()
        
        # Test consent consistency for research consent
        consent_type = ConsentType.RESEARCH
        
        # Initially should have no consent
        initial_status = consent_service.check_consent(
            patient_id=str(patient.id),
            consent_type=consent_type,
            db=db
        )
        assert initial_status is False
        
        # Grant consent
        consent_service.grant_consent(
            patient_id=str(patient.id),
            consent_type=consent_type,
            granted_by_user_id=str(user.id),
            purpose="Test purpose",
            db=db
        )
        
        # Should now have consent
        granted_status = consent_service.check_consent(
            patient_id=str(patient.id),
            consent_type=consent_type,
            db=db
        )
        assert granted_status is True
        
        # Revoke consent
        consent_service.revoke_consent(
            patient_id=str(patient.id),
            consent_type=consent_type,
            revoked_by_user_id=str(user.id),
            reason="Test revocation",
            db=db
        )
        
        # Should no longer have consent
        revoked_status = consent_service.check_consent(
            patient_id=str(patient.id),
            consent_type=consent_type,
            db=db
        )
        assert revoked_status is False
        
        # Clean up
        db.delete(patient)
        db.delete(user)
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise e


@given(
    patient_data=simple_patient_data(),
    user_data=simple_user_data()
)
@settings(max_examples=1, deadline=5000, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_gdpr_compliance_property(patient_data, user_data, db_session):
    """
    Property: GDPR data handling should be complete and compliant.
    
    For any patient data, GDPR operations should handle all data types
    and maintain compliance with data protection regulations.
    """
    db = db_session
    gdpr_service = get_gdpr_service()
    auth_service = get_auth_service(db)
    
    try:
        # Create user and patient
        user = auth_service.register_user(
            email=user_data["email"],
            password=user_data["password"],
            first_name=user_data["first_name"],
            last_name=user_data["last_name"],
            role=user_data["role"]
        )
        
        patient = Patient(
            full_name=security_manager.encrypt_data(patient_data["full_name"]),
            age=patient_data["age"],
            date_of_birth=security_manager.encrypt_data(str(patient_data["date_of_birth"])),
            marital_status=patient_data["marital_status"],
            employment_status=patient_data["employment_status"],
            created_by=user.id
        )
        
        db.add(patient)
        db.commit()
        
        # Test data export completeness
        export_data = gdpr_service.export_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            include_analyses=True,
            db=db
        )
        
        # Verify all required sections are present
        required_sections = [
            "patient_id", "personal_information", "contact_information",
            "medical_information", "consent_status", "metadata", "analyses"
        ]
        for section in required_sections:
            assert section in export_data
        
        # Verify personal information is properly decrypted
        personal_info = export_data["personal_information"]
        assert personal_info["full_name"] == patient_data["full_name"]
        assert personal_info["age"] == patient_data["age"]
        
        # Test data rectification
        updates = {"full_name": "Updated Name"}
        rectify_result = gdpr_service.rectify_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            updates=updates,
            db=db
        )
        
        # Verify rectification worked
        assert "updated_fields" in rectify_result
        assert "full_name" in rectify_result["updated_fields"]
        
        # Test deletion (soft delete)
        delete_result = gdpr_service.delete_patient_data(
            patient_id=str(patient.id),
            requested_by_user_id=str(user.id),
            reason="GDPR compliance test",
            hard_delete=False,
            db=db
        )
        
        # Verify deletion result
        assert delete_result["deletion_type"] == "soft_delete"
        assert "total_records_affected" in delete_result
        
        # Clean up
        db.delete(patient)
        db.delete(user)
        db.commit()
        
    except Exception as e:
        db.rollback()
        raise e


if __name__ == "__main__":
    # Run property tests
    test_consent_and_privacy_property()
    test_consent_consistency_property()
    test_gdpr_compliance_property()
    
    print("All consent and privacy property tests passed!")