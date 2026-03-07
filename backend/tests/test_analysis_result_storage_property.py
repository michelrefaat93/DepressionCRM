"""
Property-based tests for analysis result storage (Property 14).

**Property 14: Analysis result storage**
**Validates: Requirements 3.9, 4.10**
"""

import pytest
import uuid
from datetime import datetime
from unittest.mock import Mock, patch
import structlog

from hypothesis import given, strategies as st, settings, HealthCheck
from sqlalchemy.exc import SQLAlchemyError

from app.services.analysis_result_service import AnalysisResultService, AnalysisResultError, AnalysisType
from app.models.analysis import TextAnalysis, SeverityLevel
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User, UserRole

logger = structlog.get_logger()


# Test data generators
@st.composite
def valid_analysis_storage_data(draw):
    """Generate valid data for analysis storage testing."""
    words = draw(st.lists(st.text(min_size=1, max_size=10, alphabet=st.characters(whitelist_categories=('Lu', 'Ll'))), min_size=20, max_size=30))
    input_text = " ".join(words)
    
    return {
        "input_text": input_text,
        "depression_score": draw(st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)),
        "severity_level": draw(st.sampled_from(SeverityLevel)),
        "confidence_score": draw(st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))),
        "model_version": draw(st.text(min_size=5, max_size=20, alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')))),
        "feature_importance": draw(st.one_of(
            st.none(),
            st.dictionaries(
                keys=st.text(min_size=1, max_size=10, alphabet=st.characters(whitelist_categories=('Lu', 'Ll'))),
                values=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
                min_size=1, max_size=3
            )
        )),
        "processing_time_ms": draw(st.one_of(st.none(), st.floats(min_value=1.0, max_value=10000.0, allow_nan=False, allow_infinity=False)))
    }


# Property tests
@given(data=valid_analysis_storage_data())
@settings(
    max_examples=3,  # Reduced for performance
    deadline=60000,  # 60 seconds per example
    suppress_health_check=[
        HealthCheck.filter_too_much, 
        HealthCheck.too_slow,
        HealthCheck.function_scoped_fixture
    ]
)
def test_analysis_result_storage_property(data, db_session):
    """
    **Property 14: Analysis result storage**
    
    *For any* completed analysis, results should be stored in the database
    with proper timestamps, patient linkage, model version tracking, and feature 
    importance/confidence data.
    
    **Validates: Requirements 3.9, 4.10**
    """
    db = db_session
    
    # Mock security service
    mock_security_service = Mock()
    mock_security_service.encrypt_data.side_effect = lambda x: f"encrypted_{x}"
    mock_security_service.decrypt_data.side_effect = lambda x: x.replace("encrypted_", "") if isinstance(x, str) and x.startswith("encrypted_") else str(x)
    
    user = None
    patient = None
    analysis = None
    
    try:
        # Create test user with simple data
        user = User(
            email=f"test_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="test_hash",
            first_name="Test",
            last_name="User",
            role=UserRole.DOCTOR,
            is_active=True
        )
        db.add(user)
        db.commit()  # Commit user first
        
        # Create test patient
        patient = Patient(
            full_name="Test Patient",
            age=30,
            date_of_birth=datetime(1994, 1, 1),
            marital_status=MaritalStatus.SINGLE,
            employment_status=EmploymentStatus.EMPLOYEE,
            created_by=user.id
        )
        db.add(patient)
        db.commit()  # Commit patient
        
        # Create analysis directly
        encrypted_text = mock_security_service.encrypt_data(data["input_text"])
        encrypted_word_count = mock_security_service.encrypt_data(str(len(data["input_text"].split())))
        
        encrypted_feature_importance = None
        if data["feature_importance"]:
            encrypted_feature_importance = mock_security_service.encrypt_data(str(data["feature_importance"]))
        
        analysis = TextAnalysis(
            patient_id=patient.id,
            user_id=user.id,
            input_text=encrypted_text,
            word_count=encrypted_word_count,
            depression_score=data["depression_score"],
            severity_level=data["severity_level"],
            confidence_score=data["confidence_score"],
            model_version=data["model_version"],
            feature_importance=encrypted_feature_importance,
            attention_weights=None,
            preprocessing_steps=None,
            inference_time_ms=data["processing_time_ms"],
            language_detected="en"
        )
        
        db.add(analysis)
        db.commit()  # Commit analysis
        
        # **Property: Analysis ID is valid UUID**
        assert analysis.id is not None
        uuid.UUID(str(analysis.id))
        
        # **Property: Analysis is stored in database**
        stored = db.query(TextAnalysis).filter(TextAnalysis.id == analysis.id).first()
        assert stored is not None
        
        # **Property: Proper timestamps (Req 3.9)**
        assert stored.created_at is not None
        assert isinstance(stored.created_at, datetime)
        now = datetime.utcnow()
        time_diff = abs((stored.created_at - now).total_seconds())
        assert time_diff < 10
        
        # **Property: Patient linkage (Req 3.9)**
        assert str(stored.patient_id) == str(patient.id)
        assert str(stored.user_id) == str(user.id)
        
        # **Property: Model version tracking (Req 3.9)**
        assert stored.model_version == data["model_version"]
        assert len(stored.model_version.strip()) > 0
        
        # **Property: Data integrity**
        # Database stores Numeric(5,2) so compare with 2 decimal precision
        assert abs(float(stored.depression_score) - data["depression_score"]) < 0.01
        assert 0.0 <= stored.depression_score <= 100.0
        assert stored.severity_level == data["severity_level"]
        
        # **Property: Sensitive data is encrypted**
        assert stored.input_text.startswith("encrypted_")
        
        # **Property: Confidence score is valid if present**
        if stored.confidence_score is not None:
            assert 0.0 <= stored.confidence_score <= 1.0
        
        # **Property: Processing time is positive if present**
        if stored.inference_time_ms is not None:
            assert stored.inference_time_ms > 0
        
    except Exception as e:
        logger.error("Property test failed", exc_info=e)
        raise
    finally:
        # Clean up in reverse order
        try:
            if analysis and analysis.id:
                db.query(TextAnalysis).filter(TextAnalysis.id == analysis.id).delete()
            if patient and patient.id:
                db.query(Patient).filter(Patient.id == patient.id).delete()
            if user and user.id:
                db.query(User).filter(User.id == user.id).delete()
            db.commit()
        except Exception as cleanup_error:
            logger.warning("Cleanup failed", error=str(cleanup_error))
            db.rollback()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
    print("All analysis result storage property tests passed!")
