"""
Property tests for enum validation (Property 7).

Tests enum field validation including MaritalStatus, EmploymentStatus, UserRole,
and other enumerated types to ensure proper constraint enforcement.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings
from datetime import date

from app.models.patient import MaritalStatus, EmploymentStatus
from app.models.user import UserRole


# Test data generators for enum validation
@st.composite
def valid_marital_status(draw):
    """Generate valid marital status values."""
    return draw(st.sampled_from(MaritalStatus))


@st.composite
def valid_employment_status(draw):
    """Generate valid employment status values."""
    return draw(st.sampled_from(EmploymentStatus))


# Property test for enum validation - OPTIMIZED FOR SPEED
@hypothesis_settings(max_examples=5, deadline=1000)
@given(
    marital_status=valid_marital_status(),
    employment_status=valid_employment_status()
)
def test_enum_validation_property(marital_status, employment_status):
    """
    Property 7: Enum Validation
    
    For any enum field operation, the system should validate that only defined enum values
    are accepted, reject invalid values with appropriate errors, and maintain enum
    consistency across all operations.
    
    **Validates: Requirements 2.4, 2.5**
    """
    # Verify enum types are correct
    assert isinstance(marital_status, MaritalStatus)
    assert isinstance(employment_status, EmploymentStatus)
    
    # Verify enum values are in valid set
    assert marital_status in MaritalStatus
    assert employment_status in EmploymentStatus
    
    # Verify enum values match expected format
    assert marital_status.value in ["single", "married", "divorced"]
    assert employment_status.value in ["student", "employee", "unemployed", "other"]
    
    # Verify enum can be reconstructed from value
    reconstructed_marital = MaritalStatus(marital_status.value)
    reconstructed_employment = EmploymentStatus(employment_status.value)
    
    assert reconstructed_marital == marital_status
    assert reconstructed_employment == employment_status
    
    # Verify enum string representation
    assert str(marital_status.value) in ["single", "married", "divorced"]
    assert str(employment_status.value) in ["student", "employee", "unemployed", "other"]


# Test invalid enum rejection - SIMPLIFIED
@hypothesis_settings(max_examples=5, deadline=1000)
@given(
    invalid_value=st.one_of(
        st.text(min_size=1).filter(lambda x: x not in ["single", "married", "divorced", "student", "employee", "unemployed", "other"]),
        st.integers(),
        st.floats()
    )
)
def test_invalid_enum_rejection_property(invalid_value):
    """
    Property: Invalid enum values should be rejected with appropriate validation errors.
    
    For any invalid enum value, the system should reject the operation
    and provide meaningful validation error messages.
    """
    # Test invalid marital status
    with pytest.raises(ValueError):
        MaritalStatus(invalid_value)
    
    # Test invalid employment status
    with pytest.raises(ValueError):
        EmploymentStatus(invalid_value)


# Test enum value constraints
def test_marital_status_enum_constraints():
    """Test MaritalStatus enum has expected values and constraints."""
    # Test all expected values exist
    expected_values = ["single", "married", "divorced"]
    actual_values = [status.value for status in MaritalStatus]
    
    assert set(expected_values) == set(actual_values)
    assert len(MaritalStatus) == 3
    
    # Test enum creation from valid values
    for value in expected_values:
        status = MaritalStatus(value)
        assert status.value == value
        assert status in MaritalStatus
    
    # Test invalid values are rejected
    invalid_values = ["widowed", "separated", "unknown", ""]
    for invalid_value in invalid_values:
        with pytest.raises(ValueError):
            MaritalStatus(invalid_value)


def test_employment_status_enum_constraints():
    """Test EmploymentStatus enum has expected values and constraints."""
    # Test all expected values exist
    expected_values = ["student", "employee", "unemployed", "other"]
    actual_values = [status.value for status in EmploymentStatus]
    
    assert set(expected_values) == set(actual_values)
    assert len(EmploymentStatus) == 4
    
    # Test enum creation from valid values
    for value in expected_values:
        status = EmploymentStatus(value)
        assert status.value == value
        assert status in EmploymentStatus
    
    # Test invalid values are rejected
    invalid_values = ["retired", "self-employed", "contractor", ""]
    for invalid_value in invalid_values:
        with pytest.raises(ValueError):
            EmploymentStatus(invalid_value)


def test_user_role_enum_constraints():
    """Test UserRole enum has expected values and constraints."""
    # Test all expected values exist
    expected_values = ["admin", "doctor", "researcher"]
    actual_values = [role.value for role in UserRole]
    
    assert set(expected_values) == set(actual_values)
    assert len(UserRole) == 3
    
    # Test enum creation from valid values
    for value in expected_values:
        role = UserRole(value)
        assert role.value == value
        assert role in UserRole
    
    # Test invalid values are rejected
    invalid_values = ["nurse", "patient", "guest", ""]
    for invalid_value in invalid_values:
        with pytest.raises(ValueError):
            UserRole(invalid_value)


def test_enum_comparison_and_equality():
    """Test enum comparison and equality operations."""
    # Test MaritalStatus equality
    status1 = MaritalStatus.SINGLE
    status2 = MaritalStatus.SINGLE
    status3 = MaritalStatus.MARRIED
    
    assert status1 == status2
    assert status1 != status3
    assert status1 is status2  # Enums are singletons
    
    # Test EmploymentStatus equality
    emp1 = EmploymentStatus.EMPLOYEE
    emp2 = EmploymentStatus.EMPLOYEE
    emp3 = EmploymentStatus.STUDENT
    
    assert emp1 == emp2
    assert emp1 != emp3
    assert emp1 is emp2  # Enums are singletons


def test_enum_iteration():
    """Test that enums can be iterated over."""
    # Test MaritalStatus iteration
    marital_statuses = list(MaritalStatus)
    assert len(marital_statuses) == 3
    assert MaritalStatus.SINGLE in marital_statuses
    assert MaritalStatus.MARRIED in marital_statuses
    assert MaritalStatus.DIVORCED in marital_statuses
    
    # Test EmploymentStatus iteration
    employment_statuses = list(EmploymentStatus)
    assert len(employment_statuses) == 4
    assert EmploymentStatus.STUDENT in employment_statuses
    assert EmploymentStatus.EMPLOYEE in employment_statuses
    assert EmploymentStatus.UNEMPLOYED in employment_statuses
    assert EmploymentStatus.OTHER in employment_statuses


if __name__ == "__main__":
    # Run property tests
    test_enum_validation_property()
    test_invalid_enum_rejection_property()
    
    # Run constraint tests
    test_marital_status_enum_constraints()
    test_employment_status_enum_constraints()
    test_user_role_enum_constraints()
    test_enum_comparison_and_equality()
    test_enum_iteration()
    
    print("All enum validation property tests passed!")
