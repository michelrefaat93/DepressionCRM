"""
Property tests for data anonymization (Property 24).

**Validates: Requirements 6.6, 7.4, 7.5**

Tests comprehensive data anonymization functionality to ensure:
- All PII is removed from research exports
- Anonymization is consistent and deterministic
- Analytical value is preserved
- No reverse engineering is possible
- Different anonymization techniques work correctly

Requirements:
- 6.6: WHEN research exports are generated, THE Security_Manager SHALL anonymize all personally identifiable information
- 7.4: THE Report_Generator SHALL support anonymized data exports for research purposes  
- 7.5: WHEN exporting research data, THE Report_Generator SHALL remove all personally identifiable information
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from datetime import datetime, date
import uuid
import json
import hashlib
import re
from typing import Dict, Any, List, Set

from app.models.patient import Patient, MaritalStatus, EmploymentStatus


# Test the core anonymization functionality directly
def test_patient_anonymization_basic():
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Test basic anonymization functionality of the Patient model.
    """
    # Create a mock patient with PII
    patient = Patient()
    patient.id = uuid.uuid4()
    patient.full_name = "John Doe"  # This would be encrypted in real usage
    patient.age = 35
    patient.date_of_birth = date(1988, 5, 15)  # This would be encrypted in real usage
    patient.marital_status = MaritalStatus.MARRIED
    patient.employment_status = EmploymentStatus.EMPLOYEE
    patient.created_at = datetime(2023, 1, 1)
    
    # Mock the relationships
    patient.text_analyses = []
    patient.voice_analyses = []
    
    # Test anonymization
    anonymized = patient.anonymize_for_research()
    
    # Verify PII removal
    assert 'full_name' not in anonymized
    assert 'date_of_birth' not in anonymized
    assert 'email' not in anonymized
    assert 'phone' not in anonymized
    assert 'address' not in anonymized
    
    # Verify analytical value preservation
    assert 'age_range' in anonymized
    assert 'marital_status' in anonymized
    assert 'employment_status' in anonymized
    assert 'analysis_count' in anonymized
    assert 'created_year' in anonymized
    
    # Verify age generalization
    assert anonymized['age_range'] == '30_49'  # Age 35 should be in 30-49 range
    
    # Verify categorical data preservation
    assert anonymized['marital_status'] == 'married'
    assert anonymized['employment_status'] == 'employee'
    
    # Verify anonymous ID is truncated
    assert len(anonymized['anonymous_id']) == 8
    assert anonymized['anonymous_id'] == str(patient.id)[:8]
    
    # Verify year-only date
    assert anonymized['created_year'] == 2023


def test_patient_anonymization_consistency():
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Test that anonymization is deterministic and consistent.
    """
    # Create a mock patient
    patient = Patient()
    patient.id = uuid.uuid4()
    patient.full_name = "Jane Smith"
    patient.age = 28
    patient.date_of_birth = date(1995, 8, 20)
    patient.marital_status = MaritalStatus.SINGLE
    patient.employment_status = EmploymentStatus.STUDENT
    patient.created_at = datetime(2023, 6, 15)
    
    # Mock the relationships
    patient.text_analyses = []
    patient.voice_analyses = []
    
    # Test consistency across multiple calls
    anonymized_1 = patient.anonymize_for_research()
    anonymized_2 = patient.anonymize_for_research()
    anonymized_3 = patient.anonymize_for_research()
    
    # All results should be identical
    assert anonymized_1 == anonymized_2
    assert anonymized_2 == anonymized_3
    assert anonymized_1 == anonymized_3


def test_age_range_anonymization():
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Test that age ranges are correctly anonymized.
    """
    test_cases = [
        (17, "under_18"),
        (18, "18_29"),
        (25, "18_29"),
        (29, "18_29"),
        (30, "30_49"),
        (45, "30_49"),
        (49, "30_49"),
        (50, "50_69"),
        (65, "50_69"),
        (69, "50_69"),
        (70, "70_plus"),
        (85, "70_plus")
    ]
    
    for age, expected_range in test_cases:
        patient = Patient()
        patient.id = uuid.uuid4()
        patient.full_name = f"Test User {age}"
        patient.age = age
        patient.date_of_birth = date(2023 - age, 1, 1)
        patient.marital_status = MaritalStatus.SINGLE
        patient.employment_status = EmploymentStatus.OTHER
        patient.created_at = datetime(2023, 1, 1)
        
        # Mock the relationships
        patient.text_analyses = []
        patient.voice_analyses = []
        
        anonymized = patient.anonymize_for_research()
        assert anonymized['age_range'] == expected_range, f"Age {age} should map to {expected_range}, got {anonymized['age_range']}"


def test_anonymization_prevents_reverse_engineering():
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Test that anonymized data cannot be reverse-engineered.
    """
    # Create multiple patients with different PII
    patients = []
    original_data = []
    
    for i in range(5):
        patient = Patient()
        patient.id = uuid.uuid4()
        patient.full_name = f"User {i} Name"
        patient.age = 25 + i * 5
        patient.date_of_birth = date(1998 - i * 5, i + 1, i + 1)
        patient.marital_status = list(MaritalStatus)[i % len(MaritalStatus)]
        patient.employment_status = list(EmploymentStatus)[i % len(EmploymentStatus)]
        patient.created_at = datetime(2023, i + 1, 1)
        
        # Mock the relationships
        patient.text_analyses = []
        patient.voice_analyses = []
        
        patients.append(patient)
        original_data.append({
            'id': str(patient.id),
            'full_name': patient.full_name,
            'age': patient.age,
            'date_of_birth': patient.date_of_birth
        })
    
    # Get anonymized data
    anonymized_data = [p.anonymize_for_research() for p in patients]
    
    # Verify anonymous IDs are unique
    anonymous_ids = [data['anonymous_id'] for data in anonymized_data]
    assert len(set(anonymous_ids)) == len(anonymous_ids), "Anonymous IDs should be unique"
    
    # Verify no original PII is present
    for i, anonymized in enumerate(anonymized_data):
        original = original_data[i]
        
        # Original full names should not appear
        assert original['full_name'] not in str(anonymized)
        
        # Original exact ages should not appear as standalone values (only in ranges)
        # Note: Age digits may appear in age ranges like "30_49", which is acceptable
        age_str = str(original['age'])
        # Check that the age doesn't appear as a standalone number (not part of a range)
        import re
        standalone_age_pattern = rf'\b{re.escape(age_str)}\b(?!_)'
        assert not re.search(standalone_age_pattern, str(anonymized)), f"Age {age_str} should not appear as standalone value"
        
        # Original exact dates should not appear (only years)
        assert str(original['date_of_birth']) not in str(anonymized)
        
        # Anonymous ID should be different from original ID
        assert anonymized['anonymous_id'] != original['id']
        assert len(anonymized['anonymous_id']) < len(original['id'])


def test_anonymization_preserves_analytical_relationships():
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Test that anonymization preserves analytical value and relationships.
    """
    # Create patients with different characteristics
    young_student = Patient()
    young_student.id = uuid.uuid4()
    young_student.full_name = "Young Student"
    young_student.age = 20
    young_student.marital_status = MaritalStatus.SINGLE
    young_student.employment_status = EmploymentStatus.STUDENT
    young_student.created_at = datetime(2023, 1, 1)
    young_student.text_analyses = []
    young_student.voice_analyses = []
    
    older_employee = Patient()
    older_employee.id = uuid.uuid4()
    older_employee.full_name = "Older Employee"
    older_employee.age = 45
    older_employee.marital_status = MaritalStatus.MARRIED
    older_employee.employment_status = EmploymentStatus.EMPLOYEE
    older_employee.created_at = datetime(2023, 1, 1)
    older_employee.text_analyses = []
    older_employee.voice_analyses = []
    
    # Anonymize both
    young_anon = young_student.anonymize_for_research()
    older_anon = older_employee.anonymize_for_research()
    
    # Verify analytical relationships are preserved
    assert young_anon['age_range'] == '18_29'
    assert older_anon['age_range'] == '30_49'
    
    assert young_anon['marital_status'] == 'single'
    assert older_anon['marital_status'] == 'married'
    
    assert young_anon['employment_status'] == 'student'
    assert older_anon['employment_status'] == 'employee'
    
    # Verify we can still distinguish between different demographic groups
    assert young_anon['age_range'] != older_anon['age_range']
    assert young_anon['marital_status'] != older_anon['marital_status']
    assert young_anon['employment_status'] != older_anon['employment_status']


# Property-based test using Hypothesis with simpler data generation
@given(
    age=st.integers(min_value=18, max_value=100),
    marital_status=st.sampled_from(MaritalStatus),
    employment_status=st.sampled_from(EmploymentStatus)
)
@settings(max_examples=10, deadline=5000)
def test_anonymization_property_based(age, marital_status, employment_status):
    """
    **Property 24: Data anonymization**
    **Validates: Requirements 6.6, 7.4, 7.5**
    
    Property-based test for anonymization functionality.
    """
    # Create patient with generated data
    patient = Patient()
    patient.id = uuid.uuid4()
    patient.full_name = f"Test User {age}"
    patient.age = age
    patient.date_of_birth = date(2023 - age, 1, 1)
    patient.marital_status = marital_status
    patient.employment_status = employment_status
    patient.created_at = datetime(2023, 1, 1)
    
    # Mock the relationships
    patient.text_analyses = []
    patient.voice_analyses = []
    
    # Test anonymization
    anonymized = patient.anonymize_for_research()
    
    # Property: No PII fields should be present
    pii_fields = ['full_name', 'date_of_birth', 'email', 'phone', 'address']
    for field in pii_fields:
        assert field not in anonymized
    
    # Property: Analytical fields should be present
    analytical_fields = ['age_range', 'marital_status', 'employment_status', 'analysis_count', 'created_year']
    for field in analytical_fields:
        assert field in anonymized
    
    # Property: Age should be generalized correctly
    if age < 18:
        assert anonymized['age_range'] == 'under_18'
    elif age < 30:
        assert anonymized['age_range'] == '18_29'
    elif age < 50:
        assert anonymized['age_range'] == '30_49'
    elif age < 70:
        assert anonymized['age_range'] == '50_69'
    else:
        assert anonymized['age_range'] == '70_plus'
    
    # Property: Categorical data should be preserved
    assert anonymized['marital_status'] == marital_status.value
    assert anonymized['employment_status'] == employment_status.value
    
    # Property: Anonymous ID should be truncated
    assert len(anonymized['anonymous_id']) == 8
    assert anonymized['anonymous_id'] == str(patient.id)[:8]


if __name__ == "__main__":
    # Run the tests
    test_patient_anonymization_basic()
    test_patient_anonymization_consistency()
    test_age_range_anonymization()
    test_anonymization_prevents_reverse_engineering()
    test_anonymization_preserves_analytical_relationships()
    
    print("All data anonymization tests passed!")