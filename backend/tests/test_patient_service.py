"""
Tests for patient management service.

This module tests the PatientService class functionality including
CRUD operations, validation, encryption, and audit logging.
"""

import pytest
import uuid
from datetime import datetime, date
from unittest.mock import Mock, patch, MagicMock
from sqlalchemy.orm import Session

from app.services.patient_service import (
    PatientService, PatientValidationError, PatientNotFoundError, 
    PatientAlreadyExistsError
)
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User, UserRole


@pytest.fixture
def mock_db():
    """Mock database session."""
    return Mock(spec=Session)


@pytest.fixture
def mock_security():
    """Mock security manager."""
    security = Mock()
    security.encrypt_data.side_effect = lambda x: f"encrypted_{x}"
    security.decrypt_data.side_effect = lambda x: x.replace("encrypted_", "")
    return security


@pytest.fixture
def mock_audit():
    """Mock audit service."""
    audit = Mock()
    return audit


@pytest.fixture
def mock_db_service():
    """Mock database service."""
    db_service = Mock()
    return db_service


@pytest.fixture
def patient_service(mock_db, mock_security, mock_audit, mock_db_service):
    """Create patient service with mocked dependencies."""
    with patch('app.services.patient_service.security_manager', mock_security), \
         patch('app.services.patient_service.get_audit_service', return_value=mock_audit), \
         patch('app.services.patient_service.get_database_service', return_value=mock_db_service):
        service = PatientService(mock_db)
        service.security = mock_security
        service.audit = mock_audit
        service.db_service = mock_db_service
        return service


@pytest.fixture
def sample_patient_data():
    """Sample patient data for testing."""
    return {
        "full_name": "John Doe",
        "date_of_birth": "1990-01-01",
        "age": 33,
        "marital_status": "single",
        "employment_status": "employee",
        "phone": "555-1234",
        "email": "test@gmail.com",  # Use a valid domain for testing
        "address": "123 Main St",
        "emergency_contact_name": "Jane Doe",
        "emergency_contact_phone": "555-5678",
        "medical_history": "No significant history",
        "current_medications": "None",
        "allergies": "None",
        "consent_research": True,
        "consent_data_sharing": False,
        "privacy_level": "standard"
    }


@pytest.fixture
def mock_user():
    """Mock user for testing."""
    user = Mock(spec=User)
    user.id = uuid.uuid4()
    user.role = UserRole.DOCTOR
    return user


class TestPatientService:
    """Test cases for PatientService."""
    
    def test_create_patient_success(self, patient_service, sample_patient_data, mock_user, mock_db):
        """Test successful patient creation."""
        # Setup
        patient_service.db_service.get_user_by_id.return_value = mock_user
        patient_service._find_duplicate_patient = Mock(return_value=None)
        mock_db.add = Mock()
        mock_db.commit = Mock()
        mock_db.refresh = Mock()
        
        # Execute
        result = patient_service.create_patient(
            patient_data=sample_patient_data,
            created_by_user_id=str(mock_user.id),
            ip_address="127.0.0.1",
            user_agent="test-agent"
        )
        
        # Verify
        assert isinstance(result, Patient)
        assert result.age == 33
        assert result.marital_status == MaritalStatus.SINGLE
        assert result.employment_status == EmploymentStatus.EMPLOYEE
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()
        patient_service.audit.log_patient_access.assert_called()
    
    def test_create_patient_validation_error(self, patient_service, mock_user):
        """Test patient creation with validation error."""
        # Setup
        invalid_data = {
            "full_name": "",  # Invalid: empty name
            "age": 33,
            "marital_status": "single",
            "employment_status": "employed"
        }
        
        # Execute & Verify
        with pytest.raises(PatientValidationError, match="Required field 'full_name' is missing or empty"):
            patient_service.create_patient(
                patient_data=invalid_data,
                created_by_user_id=str(mock_user.id)
            )
    
    def test_create_patient_duplicate_error(self, patient_service, sample_patient_data, mock_user):
        """Test patient creation with duplicate patient."""
        # Setup
        patient_service.db_service.get_user_by_id.return_value = mock_user
        existing_patient = Mock(spec=Patient)
        existing_patient.id = uuid.uuid4()
        patient_service._find_duplicate_patient = Mock(return_value=existing_patient)
        
        # Execute & Verify
        with pytest.raises(PatientAlreadyExistsError):
            patient_service.create_patient(
                patient_data=sample_patient_data,
                created_by_user_id=str(mock_user.id)
            )
    
    def test_get_patient_by_id_success(self, patient_service, mock_user, mock_db):
        """Test successful patient retrieval."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.id = uuid.UUID(patient_id)
        
        mock_db.query.return_value.filter.return_value.first.return_value = mock_patient
        patient_service._check_patient_access_permission = Mock(return_value=True)
        patient_service._decrypt_patient_data = Mock()
        
        # Execute
        result = patient_service.get_patient_by_id(
            patient_id=patient_id,
            user_id=str(mock_user.id),
            ip_address="127.0.0.1",
            user_agent="test-agent"
        )
        
        # Verify
        assert result == mock_patient
        patient_service.audit.log_patient_access.assert_called()
        patient_service._decrypt_patient_data.assert_called_with(mock_patient)
    
    def test_get_patient_by_id_not_found(self, patient_service, mock_user, mock_db):
        """Test patient retrieval when patient not found."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_db.query.return_value.filter.return_value.first.return_value = None
        
        # Execute
        result = patient_service.get_patient_by_id(
            patient_id=patient_id,
            user_id=str(mock_user.id)
        )
        
        # Verify
        assert result is None
        patient_service.audit.log_patient_access.assert_called()
    
    def test_get_patient_by_id_access_denied(self, patient_service, mock_user, mock_db):
        """Test patient retrieval with access denied."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.id = uuid.UUID(patient_id)
        
        mock_db.query.return_value.filter.return_value.first.return_value = mock_patient
        patient_service._check_patient_access_permission = Mock(return_value=False)
        
        # Execute
        result = patient_service.get_patient_by_id(
            patient_id=patient_id,
            user_id=str(mock_user.id)
        )
        
        # Verify
        assert result is None
        patient_service.audit.log_patient_access.assert_called()
    
    def test_update_patient_success(self, patient_service, mock_user, mock_db):
        """Test successful patient update."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.id = uuid.UUID(patient_id)
        mock_patient.age = 30
        mock_patient.updated_at = datetime.utcnow()
        
        patient_service.get_patient_by_id = Mock(return_value=mock_patient)
        patient_service._validate_patient_update_data = Mock()
        mock_db.commit = Mock()
        mock_db.refresh = Mock()
        
        update_data = {"age": 31, "phone": "555-9999"}
        
        # Execute
        result = patient_service.update_patient(
            patient_id=patient_id,
            update_data=update_data,
            user_id=str(mock_user.id)
        )
        
        # Verify
        assert result == mock_patient
        assert mock_patient.age == 31
        mock_db.commit.assert_called_once()
        patient_service.audit.log_patient_access.assert_called()
    
    def test_update_patient_not_found(self, patient_service, mock_user):
        """Test patient update when patient not found."""
        # Setup
        patient_id = str(uuid.uuid4())
        patient_service.get_patient_by_id = Mock(return_value=None)
        
        # Execute & Verify
        with pytest.raises(PatientNotFoundError):
            patient_service.update_patient(
                patient_id=patient_id,
                update_data={"age": 31},
                user_id=str(mock_user.id)
            )
    
    def test_delete_patient_soft_delete(self, patient_service, mock_user, mock_db):
        """Test soft delete of patient."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.id = uuid.UUID(patient_id)
        mock_patient.analysis_count = 5
        
        patient_service.get_patient_by_id = Mock(return_value=mock_patient)
        mock_db.commit = Mock()
        
        # Execute
        result = patient_service.delete_patient(
            patient_id=patient_id,
            user_id=str(mock_user.id),
            hard_delete=False
        )
        
        # Verify
        assert result is True
        assert mock_patient.deleted_at is not None
        mock_db.commit.assert_called_once()
        patient_service.audit.log_patient_access.assert_called()
    
    def test_delete_patient_hard_delete(self, patient_service, mock_user, mock_db):
        """Test hard delete of patient."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.id = uuid.UUID(patient_id)
        mock_patient.analysis_count = 0
        
        patient_service.get_patient_by_id = Mock(return_value=mock_patient)
        mock_db.delete = Mock()
        mock_db.commit = Mock()
        
        # Execute
        result = patient_service.delete_patient(
            patient_id=patient_id,
            user_id=str(mock_user.id),
            hard_delete=True
        )
        
        # Verify
        assert result is True
        mock_db.delete.assert_called_with(mock_patient)
        mock_db.commit.assert_called_once()
        patient_service.audit.log_patient_access.assert_called()
    
    def test_search_patients_success(self, patient_service, mock_user, mock_db):
        """Test successful patient search."""
        # Setup
        mock_patients = [Mock(spec=Patient) for _ in range(3)]
        mock_query = Mock()
        mock_query.filter.return_value = mock_query
        mock_query.count.return_value = 3
        mock_query.order_by.return_value = mock_query
        mock_query.offset.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.all.return_value = mock_patients
        
        mock_db.query.return_value = mock_query
        patient_service._apply_patient_access_filters = Mock(return_value=mock_query)
        patient_service._decrypt_patient_data = Mock()
        
        search_criteria = {"min_age": 18, "max_age": 65}
        
        # Execute
        patients, total_count = patient_service.search_patients(
            user_id=str(mock_user.id),
            search_criteria=search_criteria,
            page=1,
            page_size=20
        )
        
        # Verify
        assert len(patients) == 3
        assert total_count == 3
        patient_service.audit.log_event.assert_called()
    
    def test_get_patient_analysis_history(self, patient_service, mock_user):
        """Test getting patient analysis history."""
        # Setup
        patient_id = str(uuid.uuid4())
        mock_patient = Mock(spec=Patient)
        mock_patient.get_analysis_history.return_value = [
            {"id": uuid.uuid4(), "type": "text", "created_at": datetime.utcnow()}
        ]
        
        patient_service.get_patient_by_id = Mock(return_value=mock_patient)
        
        # Execute
        result = patient_service.get_patient_analysis_history(
            patient_id=patient_id,
            user_id=str(mock_user.id),
            limit=10
        )
        
        # Verify
        assert len(result) == 1
        assert result[0]["type"] == "text"
        patient_service.audit.log_patient_access.assert_called()
    
    def test_validate_patient_data_success(self, patient_service, sample_patient_data):
        """Test successful patient data validation."""
        # Should not raise any exception
        patient_service._validate_patient_data(sample_patient_data)
    
    def test_validate_patient_data_missing_required_field(self, patient_service):
        """Test validation with missing required field."""
        invalid_data = {
            "age": 33,
            "marital_status": "single",
            "employment_status": "employed"
            # Missing full_name and date_of_birth
        }
        
        with pytest.raises(PatientValidationError, match="Required field 'full_name' is missing or empty"):
            patient_service._validate_patient_data(invalid_data)
    
    def test_validate_patient_data_invalid_age(self, patient_service, sample_patient_data):
        """Test validation with invalid age."""
        sample_patient_data["age"] = -5
        
        with pytest.raises(PatientValidationError, match="Age must be a valid integer between 0 and 150"):
            patient_service._validate_patient_data(sample_patient_data)
    
    def test_validate_patient_data_invalid_email(self, patient_service, sample_patient_data):
        """Test validation with invalid email."""
        # Create a copy to avoid modifying the fixture
        test_data = sample_patient_data.copy()
        test_data["email"] = "invalid-email"
        
        with pytest.raises(PatientValidationError, match="Invalid email format"):
            patient_service._validate_patient_data(test_data)
    
    def test_validate_patient_data_invalid_marital_status(self, patient_service, sample_patient_data):
        """Test validation with invalid marital status."""
        sample_patient_data["marital_status"] = "invalid_status"
        
        with pytest.raises(PatientValidationError, match="Marital status must be one of"):
            patient_service._validate_patient_data(sample_patient_data)
    
    def test_validate_patient_data_invalid_employment_status(self, patient_service, sample_patient_data):
        """Test validation with invalid employment status."""
        sample_patient_data["employment_status"] = "invalid_employment"
        
        with pytest.raises(PatientValidationError, match="Employment status must be one of"):
            patient_service._validate_patient_data(sample_patient_data)
    
    def test_encrypt_patient_data(self, patient_service, sample_patient_data):
        """Test patient data encryption."""
        encrypted_data = patient_service._encrypt_patient_data(sample_patient_data)
        
        assert encrypted_data["full_name"] == "encrypted_John Doe"
        assert encrypted_data["email"] == "encrypted_test@gmail.com"
        assert "age" not in encrypted_data  # Age is not encrypted
    
    def test_decrypt_patient_data(self, patient_service):
        """Test patient data decryption."""
        mock_patient = Mock(spec=Patient)
        mock_patient.full_name = "encrypted_John Doe"
        mock_patient.email = "encrypted_john.doe@example.com"
        mock_patient.phone = "encrypted_555-1234"
        mock_patient.consent_research = "encrypted_true"
        
        patient_service._decrypt_patient_data(mock_patient)
        
        assert mock_patient.full_name == "John Doe"
        assert mock_patient.email == "john.doe@example.com"
        assert mock_patient.phone == "555-1234"
        assert mock_patient.consent_research is True
    
    def test_find_duplicate_patient(self, patient_service, mock_db):
        """Test finding duplicate patient."""
        # Setup
        mock_patient = Mock(spec=Patient)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_patient
        
        # Execute
        result = patient_service._find_duplicate_patient("John Doe", "1990-01-01")
        
        # Verify
        assert result == mock_patient
    
    def test_check_patient_access_permission_admin(self, patient_service):
        """Test patient access permission for admin user."""
        # Setup
        admin_user = Mock(spec=User)
        admin_user.role.value = "admin"
        patient_service.db_service.get_user_by_id.return_value = admin_user
        
        mock_patient = Mock(spec=Patient)
        
        # Execute
        result = patient_service._check_patient_access_permission(mock_patient, "user_id")
        
        # Verify
        assert result is True
    
    def test_check_patient_access_permission_doctor_own_patient(self, patient_service):
        """Test patient access permission for doctor accessing own patient."""
        # Setup
        doctor_user = Mock(spec=User)
        doctor_user.role.value = "doctor"
        patient_service.db_service.get_user_by_id.return_value = doctor_user
        
        # Use proper UUID format
        user_uuid = uuid.uuid4()
        mock_patient = Mock(spec=Patient)
        mock_patient.created_by = user_uuid
        
        # Execute
        result = patient_service._check_patient_access_permission(mock_patient, str(user_uuid))
        
        # Verify
        assert result is True
    
    def test_check_patient_access_permission_researcher_with_consent(self, patient_service):
        """Test patient access permission for researcher with patient consent."""
        # Setup
        researcher_user = Mock(spec=User)
        researcher_user.role.value = "researcher"
        patient_service.db_service.get_user_by_id.return_value = researcher_user
        
        mock_patient = Mock(spec=Patient)
        mock_patient.consent_research = "encrypted_true"
        
        # Execute
        result = patient_service._check_patient_access_permission(mock_patient, "user_id")
        
        # Verify
        assert result is True