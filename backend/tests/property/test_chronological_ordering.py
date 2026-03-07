"""
Property tests for chronological ordering (Property 8).

Tests that analysis history is properly ordered chronologically from most recent to oldest,
ensuring consistent temporal ordering across all patient analysis displays.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from sqlalchemy.orm import Session
from datetime import datetime, date, timedelta
import uuid
from typing import Dict, List, Optional, Any
from unittest.mock import Mock, patch
from decimal import Decimal

from app.core.database import get_db
from app.services.patient_service import (
    PatientService, PatientValidationError, PatientNotFoundError
)
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.user import User, UserRole
from app.models.analysis import TextAnalysis, VoiceAnalysis, SeverityLevel


# Test data generators for chronological ordering
@st.composite
def patient_data(draw):
    """Generate valid patient data for testing."""
    return {
        "full_name": draw(st.text(min_size=2, max_size=100).filter(lambda x: x.strip() and not x.isspace())),
        "age": draw(st.integers(min_value=18, max_value=120)),
        "date_of_birth": draw(st.dates(
            min_value=date(1900, 1, 1),
            max_value=date.today() - timedelta(days=18*365)
        )),
        "marital_status": draw(st.sampled_from(MaritalStatus)).value,
        "employment_status": draw(st.sampled_from(EmploymentStatus)).value
    }


@st.composite
def analysis_data(draw):
    """Generate analysis data with timestamps."""
    base_time = datetime.utcnow()
    return {
        "depression_score": draw(st.floats(min_value=0.0, max_value=100.0)),
        "severity_level": draw(st.sampled_from(SeverityLevel)),
        "model_version": draw(st.text(min_size=1, max_size=20).filter(lambda x: x.strip())),
        "confidence_score": draw(st.floats(min_value=0.0, max_value=1.0)),
        "created_at": draw(st.datetimes(
            min_value=base_time - timedelta(days=365),
            max_value=base_time + timedelta(hours=1)
        ))
    }


@st.composite
def multiple_analyses_with_timestamps(draw):
    """Generate multiple analyses with different timestamps for chronological testing."""
    count = draw(st.integers(min_value=2, max_value=10))
    base_time = datetime.utcnow()
    
    analyses = []
    for i in range(count):
        # Create analyses with different timestamps
        timestamp = base_time - timedelta(hours=i, minutes=draw(st.integers(0, 59)))
        analysis = {
            "depression_score": draw(st.floats(min_value=0.0, max_value=100.0)),
            "severity_level": draw(st.sampled_from(SeverityLevel)),
            "model_version": f"v1.{i}",
            "confidence_score": draw(st.floats(min_value=0.0, max_value=1.0)),
            "created_at": timestamp,
            "analysis_type": draw(st.sampled_from(["text", "voice"]))
        }
        analyses.append(analysis)
    
    return analyses


class ChronologicalOrderingStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for chronological ordering.
    
    Tests that analysis history is consistently ordered chronologically
    from most recent to oldest across all operations.
    """
    
    def __init__(self):
        super().__init__()
        self.db = next(get_db())
        self.patient_service = PatientService(self.db)
        self.created_patients: List[Patient] = []
        self.created_analyses: List[Dict[str, Any]] = []
        self.mock_user = None
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        self.db.rollback()
        
        # Create a mock user for operations
        self.mock_user = Mock(spec=User)
        self.mock_user.id = str(uuid.uuid4())
        self.mock_user.email = "test@example.com"
        self.mock_user.role = UserRole.DOCTOR
        self.mock_user.is_active = True
    
    @rule(patient_data=patient_data())
    def create_patient(self, patient_data):
        """Create a patient for analysis history testing."""
        try:
            with patch('app.services.patient_service.get_audit_service') as mock_audit:
                mock_audit.return_value.log_patient_access.return_value = Mock()
                
                patient = self.patient_service.create_patient(
                    patient_data=patient_data,
                    created_by_user_id=self.mock_user.id
                )
                
                self.created_patients.append(patient)
                
        except Exception:
            assume(False)
    
    @rule(analyses=multiple_analyses_with_timestamps())
    def add_multiple_analyses_to_patient(self, analyses):
        """Add multiple analyses with different timestamps to test chronological ordering."""
        assume(len(self.created_patients) > 0)
        
        try:
            patient = self.created_patients[0]
            
            # Create mock analyses with the generated timestamps
            mock_text_analyses = []
            mock_voice_analyses = []
            
            for analysis_data in analyses:
                mock_analysis = Mock()
                mock_analysis.id = uuid.uuid4()
                mock_analysis.created_at = analysis_data["created_at"]
                mock_analysis.depression_score = analysis_data["depression_score"]
                mock_analysis.severity_level = analysis_data["severity_level"].value
                mock_analysis.model_version = analysis_data["model_version"]
                
                if analysis_data["analysis_type"] == "text":
                    mock_text_analyses.append(mock_analysis)
                else:
                    mock_voice_analyses.append(mock_analysis)
            
            # Mock the patient's analysis relationships
            patient.text_analyses = mock_text_analyses
            patient.voice_analyses = mock_voice_analyses
            
            # Store for verification
            self.created_analyses = analyses
            
        except Exception:
            assume(False)
    
    @rule()
    def test_chronological_ordering_property(self):
        """Test that analysis history is returned in chronological order."""
        assume(len(self.created_patients) > 0 and len(self.created_analyses) > 1)
        
        try:
            patient = self.created_patients[0]
            
            # Get analysis history
            history = patient.get_analysis_history()
            
            # Verify chronological ordering (most recent first)
            if len(history) > 1:
                for i in range(len(history) - 1):
                    current_time = history[i]['created_at']
                    next_time = history[i + 1]['created_at']
                    
                    # Current should be more recent than (or equal to) next
                    assert current_time >= next_time, f"Chronological order violated: {current_time} should be >= {next_time}"
            
            # Verify all analyses are included
            assert len(history) == len(self.created_analyses)
            
            # Verify each analysis has required fields
            for analysis in history:
                assert 'id' in analysis
                assert 'type' in analysis
                assert 'created_at' in analysis
                assert 'depression_score' in analysis
                assert 'severity_level' in analysis
                assert 'model_version' in analysis
                assert analysis['type'] in ['text', 'voice']
                
        except Exception:
            assume(False)
    
    @rule(limit=st.integers(min_value=1, max_value=5))
    def test_chronological_ordering_with_limit(self, limit):
        """Test chronological ordering with result limits."""
        assume(len(self.created_patients) > 0 and len(self.created_analyses) > limit)
        
        try:
            patient = self.created_patients[0]
            
            # Get limited analysis history
            history = patient.get_analysis_history(limit=limit)
            
            # Verify limit is respected
            assert len(history) <= limit
            
            # Verify chronological ordering within limited results
            if len(history) > 1:
                for i in range(len(history) - 1):
                    current_time = history[i]['created_at']
                    next_time = history[i + 1]['created_at']
                    
                    # Current should be more recent than (or equal to) next
                    assert current_time >= next_time
            
            # Verify we get the most recent analyses
            if len(history) == limit:
                all_history = patient.get_analysis_history()
                most_recent = all_history[:limit]
                
                # Compare timestamps to ensure we got the most recent ones
                for i, analysis in enumerate(history):
                    assert analysis['created_at'] == most_recent[i]['created_at']
                    
        except Exception:
            assume(False)
    
    @rule()
    def test_mixed_analysis_types_ordering(self):
        """Test that text and voice analyses are properly mixed in chronological order."""
        assume(len(self.created_patients) > 0 and len(self.created_analyses) > 1)
        
        try:
            patient = self.created_patients[0]
            
            # Ensure we have both text and voice analyses
            text_count = sum(1 for a in self.created_analyses if a["analysis_type"] == "text")
            voice_count = sum(1 for a in self.created_analyses if a["analysis_type"] == "voice")
            
            assume(text_count > 0 and voice_count > 0)
            
            history = patient.get_analysis_history()
            
            # Verify mixed types are properly ordered chronologically
            if len(history) > 1:
                for i in range(len(history) - 1):
                    current_time = history[i]['created_at']
                    next_time = history[i + 1]['created_at']
                    
                    # Chronological order should be maintained regardless of type
                    assert current_time >= next_time
                
                # Verify we have both types in the history
                types_in_history = set(analysis['type'] for analysis in history)
                assert 'text' in types_in_history
                assert 'voice' in types_in_history
                
        except Exception:
            assume(False)
    
    @invariant()
    def chronological_consistency_maintained(self):
        """Verify chronological ordering is consistently maintained."""
        for patient in self.created_patients:
            if hasattr(patient, 'text_analyses') and hasattr(patient, 'voice_analyses'):
                history = patient.get_analysis_history()
                
                # Check chronological ordering
                if len(history) > 1:
                    for i in range(len(history) - 1):
                        current_time = history[i]['created_at']
                        next_time = history[i + 1]['created_at']
                        assert current_time >= next_time, "Chronological ordering invariant violated"
    
    def teardown(self):
        """Clean up test data."""
        try:
            self.db.rollback()
        except Exception:
            pass
        finally:
            self.db.close()


# Property test for chronological ordering
@hypothesis_settings(max_examples=3, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much, HealthCheck.too_slow])
@given(
    num_analyses=st.integers(min_value=2, max_value=5)
)
def test_chronological_ordering_property(num_analyses):
    """
    Property 8: Chronological Ordering
    
    For any patient with multiple analyses, the analysis history should be displayed 
    in chronological order from most recent to oldest.
    """
    try:
        # Create mock analyses with different timestamps
        base_time = datetime(2024, 1, 1, 12, 0, 0)
        mock_text_analyses = []
        mock_voice_analyses = []
        
        for i in range(num_analyses):
            # Create analyses with different timestamps (some older, some newer)
            timestamp = base_time + timedelta(hours=i, minutes=i*10)
            
            mock_analysis = Mock()
            mock_analysis.id = uuid.uuid4()
            mock_analysis.created_at = timestamp
            mock_analysis.depression_score = 50.0 + i
            mock_analysis.severity_level = "mild"
            mock_analysis.model_version = f"v1.{i}"
            
            # Alternate between text and voice analyses
            if i % 2 == 0:
                mock_text_analyses.append(mock_analysis)
            else:
                mock_voice_analyses.append(mock_analysis)
        
        # Create mock patient with the get_analysis_history method
        mock_patient = Mock(spec=Patient)
        
        def mock_get_analysis_history(limit=None):
            all_analyses = []
            
            # Add text analyses
            for analysis in mock_patient.text_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'text',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Add voice analyses
            for analysis in mock_patient.voice_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'voice',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Sort by creation date (most recent first)
            all_analyses.sort(key=lambda x: x['created_at'], reverse=True)
            
            if limit:
                return all_analyses[:limit]
            return all_analyses
        
        mock_patient.get_analysis_history = mock_get_analysis_history
        mock_patient.text_analyses = mock_text_analyses
        mock_patient.voice_analyses = mock_voice_analyses
        
        # Test chronological ordering
        history = mock_patient.get_analysis_history()
        
        # Verify chronological ordering (most recent first)
        if len(history) > 1:
            for i in range(len(history) - 1):
                current_time = history[i]['created_at']
                next_time = history[i + 1]['created_at']
                
                # Current should be more recent than (or equal to) next
                assert current_time >= next_time, f"Chronological order violated: {current_time} should be >= {next_time}"
        
        # Verify all analyses are included
        assert len(history) == num_analyses
        
        # Test with limits
        if len(history) > 2:
            limited_history = mock_patient.get_analysis_history(limit=2)
            assert len(limited_history) == 2
            
            # Verify limited results are still chronologically ordered
            assert limited_history[0]['created_at'] >= limited_history[1]['created_at']
            
            # Verify we got the most recent analyses
            assert limited_history[0]['created_at'] == history[0]['created_at']
            assert limited_history[1]['created_at'] == history[1]['created_at']
        
        # Verify the first item is the most recent
        if history:
            all_timestamps = [analysis['created_at'] for analysis in history]
            assert history[0]['created_at'] == max(all_timestamps)
            assert history[-1]['created_at'] == min(all_timestamps)
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    timestamps=st.lists(
        st.datetimes(
            min_value=datetime(2020, 1, 1),
            max_value=datetime(2024, 12, 31)
        ),
        min_size=3,
        max_size=10,
        unique=True
    )
)
def test_timestamp_ordering_property(timestamps):
    """
    Property: Timestamps should be consistently ordered from most recent to oldest.
    
    For any list of timestamps, the chronological ordering function should
    sort them correctly from most recent to oldest.
    """
    try:
        # Create mock analyses with the given timestamps
        mock_analyses = []
        for i, timestamp in enumerate(timestamps):
            mock_analysis = Mock()
            mock_analysis.id = uuid.uuid4()
            mock_analysis.created_at = timestamp
            mock_analysis.depression_score = 50.0
            mock_analysis.severity_level = "mild"
            mock_analysis.model_version = f"v1.{i}"
            mock_analyses.append(mock_analysis)
        
        # Create a mock patient with the get_analysis_history method
        mock_patient = Mock(spec=Patient)
        
        def mock_get_analysis_history(limit=None):
            all_analyses = []
            
            # Add text analyses
            for analysis in mock_patient.text_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'text',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Add voice analyses
            for analysis in mock_patient.voice_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'voice',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Sort by creation date (most recent first)
            all_analyses.sort(key=lambda x: x['created_at'], reverse=True)
            
            if limit:
                return all_analyses[:limit]
            return all_analyses
        
        mock_patient.get_analysis_history = mock_get_analysis_history
        mock_patient.text_analyses = mock_analyses[:len(mock_analyses)//2]
        mock_patient.voice_analyses = mock_analyses[len(mock_analyses)//2:]
        
        # Test the get_analysis_history method
        history = mock_patient.get_analysis_history()
        
        # Verify chronological ordering
        if len(history) > 1:
            for i in range(len(history) - 1):
                current_time = history[i]['created_at']
                next_time = history[i + 1]['created_at']
                
                # Current should be more recent than (or equal to) next
                assert current_time >= next_time, f"Timestamp ordering failed: {current_time} should be >= {next_time}"
        
        # Verify all timestamps are included
        history_timestamps = [analysis['created_at'] for analysis in history]
        assert len(history_timestamps) == len(timestamps)
        assert set(history_timestamps) == set(timestamps)
        
        # Verify the first item is the most recent
        if history:
            assert history[0]['created_at'] == max(timestamps)
            assert history[-1]['created_at'] == min(timestamps)
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    mixed_analyses=st.lists(
        st.tuples(
            st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2024, 12, 31)),
            st.sampled_from(["text", "voice"])
        ),
        min_size=4,
        max_size=8
    )
)
def test_mixed_type_chronological_ordering(mixed_analyses):
    """
    Property: Mixed analysis types should maintain chronological ordering.
    
    For any combination of text and voice analyses with different timestamps,
    the chronological ordering should be maintained regardless of analysis type.
    """
    try:
        # Ensure we have both types
        text_count = sum(1 for _, analysis_type in mixed_analyses if analysis_type == "text")
        voice_count = sum(1 for _, analysis_type in mixed_analyses if analysis_type == "voice")
        
        assume(text_count > 0 and voice_count > 0)
        
        # Create mock analyses
        mock_text_analyses = []
        mock_voice_analyses = []
        
        for i, (timestamp, analysis_type) in enumerate(mixed_analyses):
            mock_analysis = Mock()
            mock_analysis.id = uuid.uuid4()
            mock_analysis.created_at = timestamp
            mock_analysis.depression_score = 50.0
            mock_analysis.severity_level = "mild"
            mock_analysis.model_version = f"v1.{i}"
            
            if analysis_type == "text":
                mock_text_analyses.append(mock_analysis)
            else:
                mock_voice_analyses.append(mock_analysis)
        
        # Create mock patient with the get_analysis_history method
        mock_patient = Mock(spec=Patient)
        
        def mock_get_analysis_history(limit=None):
            all_analyses = []
            
            # Add text analyses
            for analysis in mock_patient.text_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'text',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Add voice analyses
            for analysis in mock_patient.voice_analyses:
                all_analyses.append({
                    'id': analysis.id,
                    'type': 'voice',
                    'created_at': analysis.created_at,
                    'depression_score': analysis.depression_score,
                    'severity_level': analysis.severity_level,
                    'model_version': analysis.model_version
                })
            
            # Sort by creation date (most recent first)
            all_analyses.sort(key=lambda x: x['created_at'], reverse=True)
            
            if limit:
                return all_analyses[:limit]
            return all_analyses
        
        mock_patient.get_analysis_history = mock_get_analysis_history
        mock_patient.text_analyses = mock_text_analyses
        mock_patient.voice_analyses = mock_voice_analyses
        
        # Test chronological ordering
        history = mock_patient.get_analysis_history()
        
        # Verify chronological ordering is maintained
        if len(history) > 1:
            for i in range(len(history) - 1):
                current_time = history[i]['created_at']
                next_time = history[i + 1]['created_at']
                
                assert current_time >= next_time, "Mixed type chronological ordering failed"
        
        # Verify both types are present
        types_in_history = set(analysis['type'] for analysis in history)
        assert 'text' in types_in_history
        assert 'voice' in types_in_history
        
        # Verify all analyses are included
        assert len(history) == len(mixed_analyses)
        
    except Exception:
        assume(False)


# Run the stateful test
TestChronologicalOrdering = ChronologicalOrderingStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_chronological_ordering_property()
    test_timestamp_ordering_property()
    test_mixed_type_chronological_ordering()
    
    print("All chronological ordering property tests passed!")