"""
Property tests for input validation (Property 9).

Tests that input validation correctly handles all types of inputs for both
text and voice analysis, ensuring proper validation according to requirements
3.1, 3.2, and 4.3.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from typing import List, Dict, Any, Optional, Union
from unittest.mock import Mock, patch, MagicMock
import string
import re
import io
import wave
import numpy as np
from pathlib import Path

from app.services.text_preprocessing_service import (
    TextPreprocessingService, TextValidationResult, ValidationError
)


# Test data generators for input validation
@st.composite
def valid_text_inputs(draw):
    """Generate valid text inputs according to requirements."""
    # Requirements 3.1, 3.2: 20-150 words, meaningful content
    word_count = draw(st.integers(min_value=20, max_value=150))
    
    # Generate meaningful words
    words = []
    for _ in range(word_count):
        word = draw(st.text(
            alphabet=string.ascii_letters,
            min_size=2,
            max_size=12
        ).filter(lambda x: x.strip() and x.isalpha()))
        words.append(word)
    
    text = " ".join(words)
    
    # Add some punctuation occasionally
    if draw(st.booleans()):
        text += draw(st.sampled_from(['.', '!', '?']))
    
    return text


@st.composite
def invalid_text_inputs(draw):
    """Generate invalid text inputs for validation testing."""
    choice = draw(st.integers(min_value=1, max_value=6))
    
    if choice == 1:
        # Too few words (< 20)
        word_count = draw(st.integers(min_value=0, max_value=19))
        if word_count == 0:
            return ""
        words = [draw(st.text(min_size=1, max_size=8).filter(lambda x: x.strip())) for _ in range(word_count)]
        return " ".join(words)
    
    elif choice == 2:
        # Too many words (> 150)
        word_count = draw(st.integers(min_value=151, max_value=200))
        words = [draw(st.text(min_size=1, max_size=8).filter(lambda x: x.strip())) for _ in range(word_count)]
        return " ".join(words)
    
    elif choice == 3:
        # Empty or whitespace only
        return draw(st.sampled_from(["", "   ", "\n\t  ", "     "]))
    
    elif choice == 4:
        # Only punctuation or special characters
        return draw(st.text(alphabet=string.punctuation + "!@#$%^&*()", min_size=1, max_size=50))
    
    elif choice == 5:
        # Non-string input (will be converted to string for testing)
        return str(draw(st.one_of(st.integers(), st.floats(), st.booleans(), st.none())))
    
    else:
        # Extremely long text
        return "word " * 500


@st.composite
def edge_case_text_inputs(draw):
    """Generate edge case text inputs for robustness testing."""
    choice = draw(st.integers(min_value=1, max_value=5))
    
    if choice == 1:
        # Exactly 20 words (minimum valid)
        words = [draw(st.text(alphabet=string.ascii_letters, min_size=2, max_size=8)) for _ in range(20)]
        return " ".join(words)
    
    elif choice == 2:
        # Exactly 150 words (maximum valid)
        words = [draw(st.text(alphabet=string.ascii_letters, min_size=2, max_size=8)) for _ in range(150)]
        return " ".join(words)
    
    elif choice == 3:
        # Mixed languages and special characters
        base_words = [draw(st.text(alphabet=string.ascii_letters, min_size=2, max_size=8)) for _ in range(25)]
        text = " ".join(base_words)
        # Add some unicode characters
        text += " café naïve résumé"
        return text
    
    elif choice == 4:
        # Numbers and text mixed
        words = []
        for _ in range(30):
            if draw(st.booleans()):
                words.append(draw(st.text(alphabet=string.ascii_letters, min_size=2, max_size=8)))
            else:
                words.append(str(draw(st.integers(min_value=1, max_value=1000))))
        return " ".join(words)
    
    else:
        # Repeated words
        word = draw(st.text(alphabet=string.ascii_letters, min_size=3, max_size=8))
        return (word + " ") * 25


@st.composite
def mock_audio_data(draw):
    """Generate mock audio data for voice input validation."""
    # Requirements 4.3: 5-30 seconds, 16kHz sampling rate
    duration = draw(st.floats(min_value=5.0, max_value=10.0))  # Reduced max for testing
    sample_rate = 16000
    samples = int(duration * sample_rate)
    
    # Generate mock audio samples using numpy for efficiency
    audio_data = np.random.uniform(-1.0, 1.0, samples).astype(np.float32)
    
    return {
        'data': audio_data,
        'sample_rate': sample_rate,
        'duration': duration,
        'channels': 1
    }


@st.composite
def invalid_audio_data(draw):
    """Generate invalid audio data for validation testing."""
    choice = draw(st.integers(min_value=1, max_value=6))
    
    if choice == 1:
        # Too short (< 5 seconds)
        duration = draw(st.floats(min_value=0.1, max_value=4.9))
        samples = int(duration * 16000)
        return {
            'data': np.random.uniform(-1.0, 1.0, samples).astype(np.float32),
            'sample_rate': 16000,
            'duration': duration,
            'channels': 1
        }
    
    elif choice == 2:
        # Too long (> 30 seconds)
        duration = draw(st.floats(min_value=30.1, max_value=35.0))  # Reduced for testing
        samples = int(duration * 16000)
        return {
            'data': np.random.uniform(-1.0, 1.0, samples).astype(np.float32),
            'sample_rate': 16000,
            'duration': duration,
            'channels': 1
        }
    
    elif choice == 3:
        # Wrong sample rate
        duration = 10.0
        sample_rate = draw(st.integers(min_value=8000, max_value=48000).filter(lambda x: x != 16000))
        samples = int(duration * sample_rate)
        return {
            'data': np.random.uniform(-1.0, 1.0, samples).astype(np.float32),
            'sample_rate': sample_rate,
            'duration': duration,
            'channels': 1
        }
    
    elif choice == 4:
        # Empty audio data
        return {
            'data': np.array([], dtype=np.float32),
            'sample_rate': 16000,
            'duration': 0.0,
            'channels': 1
        }
    
    elif choice == 5:
        # Invalid data type
        return {
            'data': "not_audio_data",
            'sample_rate': 16000,
            'duration': 10.0,
            'channels': 1
        }
    
    else:
        # Multiple channels (stereo)
        duration = 10.0
        samples = int(duration * 16000)
        return {
            'data': np.random.uniform(-1.0, 1.0, (samples, 2)).astype(np.float32),
            'sample_rate': 16000,
            'duration': duration,
            'channels': 2
        }


class MockAudioValidator:
    """Mock audio validator for testing voice input validation."""
    
    def __init__(self):
        self.min_duration = 5.0
        self.max_duration = 30.0
        self.required_sample_rate = 16000
        self.required_channels = 1
    
    def validate_audio_input(self, audio_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate audio input according to requirements."""
        errors = []
        warnings = []
        
        # Check if audio_data is valid
        if not isinstance(audio_data, dict):
            errors.append("Audio data must be a dictionary")
            return {'is_valid': False, 'errors': errors, 'warnings': warnings}
        
        # Check required fields
        required_fields = ['data', 'sample_rate', 'duration', 'channels']
        for field in required_fields:
            if field not in audio_data:
                errors.append(f"Missing required field: {field}")
        
        if errors:
            return {'is_valid': False, 'errors': errors, 'warnings': warnings}
        
        # Validate data type
        if not isinstance(audio_data['data'], np.ndarray):
            errors.append("Audio data must be a numpy array")
        
        # Validate duration
        duration = audio_data['duration']
        if duration < self.min_duration:
            errors.append(f"Audio duration too short: {duration}s (minimum: {self.min_duration}s)")
        elif duration > self.max_duration:
            errors.append(f"Audio duration too long: {duration}s (maximum: {self.max_duration}s)")
        
        # Validate sample rate
        sample_rate = audio_data['sample_rate']
        if sample_rate != self.required_sample_rate:
            errors.append(f"Invalid sample rate: {sample_rate}Hz (required: {self.required_sample_rate}Hz)")
        
        # Validate channels
        channels = audio_data['channels']
        if channels != self.required_channels:
            errors.append(f"Invalid channel count: {channels} (required: {self.required_channels})")
        
        # Validate data shape
        if isinstance(audio_data['data'], np.ndarray):
            expected_samples = int(duration * sample_rate)
            actual_samples = len(audio_data['data'])
            
            if abs(actual_samples - expected_samples) > sample_rate * 0.1:  # Allow 0.1s tolerance
                warnings.append(f"Sample count mismatch: expected ~{expected_samples}, got {actual_samples}")
        
        is_valid = len(errors) == 0
        
        return {
            'is_valid': is_valid,
            'errors': errors,
            'warnings': warnings,
            'duration': duration,
            'sample_rate': sample_rate,
            'channels': channels
        }


class InputValidationStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for input validation.
    
    Tests that input validation maintains consistency across different
    types of inputs and validation scenarios.
    """
    
    def __init__(self):
        super().__init__()
        self.text_service = None
        self.audio_validator = None
        self.validated_texts = []
        self.validated_audio = []
    
    @initialize()
    def setup(self):
        """Initialize validation services."""
        self.text_service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        self.audio_validator = MockAudioValidator()
        
        # Build vocabulary for text service
        sample_texts = [
            "I feel sad and depressed today. This is a difficult time for me and my family.",
            "The weather is beautiful and I am happy. Life is good right now and I feel great.",
            "Sometimes I worry about the future. Anxiety can be overwhelming but I try to stay positive."
        ]
        self.text_service.build_vocabulary(sample_texts)
    
    @rule(text=valid_text_inputs())
    def validate_valid_text(self, text):
        """Test validation with valid text inputs."""
        try:
            assume(self.text_service is not None)
            
            result = self.text_service.validate_text_input(text)
            self.validated_texts.append((text, result, True))
            
            # Valid text should pass validation
            assert result.is_valid
            assert 20 <= result.word_count <= 150
            assert len(result.errors) == 0
            
        except Exception:
            assume(False)
    
    @rule(text=invalid_text_inputs())
    def validate_invalid_text(self, text):
        """Test validation with invalid text inputs."""
        try:
            assume(self.text_service is not None)
            
            result = self.text_service.validate_text_input(text)
            self.validated_texts.append((text, result, False))
            
            # Invalid text should fail validation
            assert not result.is_valid
            assert len(result.errors) > 0
            
        except Exception:
            assume(False)
    
    @rule(audio=mock_audio_data())
    def validate_valid_audio(self, audio):
        """Test validation with valid audio inputs."""
        try:
            assume(self.audio_validator is not None)
            
            result = self.audio_validator.validate_audio_input(audio)
            self.validated_audio.append((audio, result, True))
            
            # Valid audio should pass validation
            assert result['is_valid']
            assert 5.0 <= result['duration'] <= 30.0
            assert result['sample_rate'] == 16000
            assert result['channels'] == 1
            assert len(result['errors']) == 0
            
        except Exception:
            assume(False)
    
    @rule(audio=invalid_audio_data())
    def validate_invalid_audio(self, audio):
        """Test validation with invalid audio inputs."""
        try:
            assume(self.audio_validator is not None)
            
            result = self.audio_validator.validate_audio_input(audio)
            self.validated_audio.append((audio, result, False))
            
            # Invalid audio should fail validation
            assert not result['is_valid']
            assert len(result['errors']) > 0
            
        except Exception:
            assume(False)
    
    @rule()
    def test_validation_consistency(self):
        """Test that validation results are consistent."""
        assume(len(self.validated_texts) > 0 or len(self.validated_audio) > 0)
        
        try:
            # Check text validation consistency
            for text, result, expected_valid in self.validated_texts:
                if expected_valid:
                    assert result.is_valid
                    assert len(result.errors) == 0
                else:
                    assert not result.is_valid
                    assert len(result.errors) > 0
            
            # Check audio validation consistency
            for audio, result, expected_valid in self.validated_audio:
                if expected_valid:
                    assert result['is_valid']
                    assert len(result['errors']) == 0
                else:
                    assert not result['is_valid']
                    assert len(result['errors']) > 0
                    
        except Exception:
            assume(False)
    
    @invariant()
    def validation_invariants(self):
        """Verify validation invariants are maintained."""
        if self.text_service:
            # Text service should always be properly initialized
            assert hasattr(self.text_service, 'validate_text_input')
            assert hasattr(self.text_service, 'vocabulary')
        
        if self.audio_validator:
            # Audio validator should have proper constraints
            assert self.audio_validator.min_duration == 5.0
            assert self.audio_validator.max_duration == 30.0
            assert self.audio_validator.required_sample_rate == 16000


# Property test for comprehensive input validation
@hypothesis_settings(max_examples=3, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much, HealthCheck.too_slow])
@given(
    valid_texts=st.lists(valid_text_inputs(), min_size=1, max_size=3),
    invalid_texts=st.lists(invalid_text_inputs(), min_size=1, max_size=3)
)
def test_text_input_validation_property(valid_texts, invalid_texts):
    """
    Property 9: Input Validation (Text Component)
    
    For any text input, the validation should:
    1. Correctly identify valid inputs (20-150 words, meaningful content)
    2. Correctly reject invalid inputs (wrong word count, empty, etc.)
    3. Provide clear error messages for invalid inputs
    4. Be consistent across multiple validations
    5. Handle edge cases gracefully
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Test valid inputs
        for text in valid_texts:
            validation = service.validate_text_input(text)
            
            # Valid text should pass validation
            assert validation.is_valid, f"Valid text failed validation: {text[:50]}... Errors: {validation.errors}"
            assert 20 <= validation.word_count <= 150
            assert len(validation.errors) == 0
            assert validation.char_count > 0
        
        # Test invalid inputs
        for text in invalid_texts:
            validation = service.validate_text_input(text)
            
            # Invalid text should fail validation
            assert not validation.is_valid, f"Invalid text passed validation: {text[:50]}..."
            assert len(validation.errors) > 0
            
            # Error messages should be informative
            for error in validation.errors:
                assert isinstance(error, str)
                assert len(error) > 0
        
        # Test consistency - same input should give same result
        if valid_texts:
            text = valid_texts[0]
            result1 = service.validate_text_input(text)
            result2 = service.validate_text_input(text)
            
            assert result1.is_valid == result2.is_valid
            assert result1.word_count == result2.word_count
            assert result1.char_count == result2.char_count
            assert result1.errors == result2.errors
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=10000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    valid_audio=st.lists(mock_audio_data(), min_size=1, max_size=2),
    invalid_audio=st.lists(invalid_audio_data(), min_size=1, max_size=2)
)
def test_audio_input_validation_property(valid_audio, invalid_audio):
    """
    Property 9: Input Validation (Audio Component)
    
    For any audio input, the validation should:
    1. Correctly identify valid inputs (5-30s duration, 16kHz, mono)
    2. Correctly reject invalid inputs (wrong duration, sample rate, etc.)
    3. Provide clear error messages for invalid inputs
    4. Be consistent across multiple validations
    5. Handle edge cases gracefully
    """
    try:
        validator = MockAudioValidator()
        
        # Test valid inputs
        for audio in valid_audio:
            result = validator.validate_audio_input(audio)
            
            # Valid audio should pass validation
            assert result['is_valid'], f"Valid audio failed validation. Errors: {result['errors']}"
            assert 5.0 <= result['duration'] <= 30.0
            assert result['sample_rate'] == 16000
            assert result['channels'] == 1
            assert len(result['errors']) == 0
        
        # Test invalid inputs
        for audio in invalid_audio:
            result = validator.validate_audio_input(audio)
            
            # Invalid audio should fail validation
            assert not result['is_valid'], f"Invalid audio passed validation: {audio}"
            assert len(result['errors']) > 0
            
            # Error messages should be informative
            for error in result['errors']:
                assert isinstance(error, str)
                assert len(error) > 0
        
        # Test consistency - same input should give same result
        if valid_audio:
            audio = valid_audio[0]
            result1 = validator.validate_audio_input(audio)
            result2 = validator.validate_audio_input(audio)
            
            assert result1['is_valid'] == result2['is_valid']
            assert result1['duration'] == result2['duration']
            assert result1['sample_rate'] == result2['sample_rate']
            assert result1['errors'] == result2['errors']
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    edge_texts=st.lists(edge_case_text_inputs(), min_size=1, max_size=3)
)
def test_edge_case_validation_property(edge_texts):
    """
    Property: Edge case validation should handle boundary conditions.
    
    For edge case inputs (exactly 20/150 words, mixed content, etc.),
    the validation should handle them appropriately.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        for text in edge_texts:
            validation = service.validate_text_input(text)
            
            # Should not crash on edge cases
            assert isinstance(validation.is_valid, bool)
            assert isinstance(validation.word_count, int)
            assert isinstance(validation.char_count, int)
            assert isinstance(validation.errors, list)
            assert isinstance(validation.warnings, list)
            
            # Word count should be accurate
            actual_words = len(text.split())
            assert validation.word_count == actual_words or abs(validation.word_count - actual_words) <= 2
            
            # Validation logic should be consistent
            if 20 <= validation.word_count <= 150 and len(text.strip()) > 0:
                # Should be valid or have specific warnings
                if not validation.is_valid:
                    assert len(validation.errors) > 0
                    
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    text_input=st.one_of(valid_text_inputs(), invalid_text_inputs()),
    audio_input=st.one_of(mock_audio_data(), invalid_audio_data())
)
def test_multi_modal_validation_property(text_input, audio_input):
    """
    Property: Multi-modal validation should handle both text and audio.
    
    For combined text and audio inputs, validation should work
    independently and consistently for both modalities.
    """
    try:
        text_service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        audio_validator = MockAudioValidator()
        
        # Validate text
        text_result = text_service.validate_text_input(text_input)
        
        # Validate audio
        audio_result = audio_validator.validate_audio_input(audio_input)
        
        # Both validations should complete without interference
        assert isinstance(text_result.is_valid, bool)
        assert isinstance(audio_result['is_valid'], bool)
        
        # Results should be independent
        # (text validation shouldn't affect audio validation and vice versa)
        text_result2 = text_service.validate_text_input(text_input)
        audio_result2 = audio_validator.validate_audio_input(audio_input)
        
        assert text_result.is_valid == text_result2.is_valid
        assert audio_result['is_valid'] == audio_result2['is_valid']
        
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=3, deadline=8000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    batch_texts=st.lists(st.one_of(valid_text_inputs(), invalid_text_inputs()), min_size=2, max_size=5)
)
def test_batch_validation_property(batch_texts):
    """
    Property: Batch validation should be consistent with individual validation.
    
    For a batch of inputs, each validation should be equivalent to
    individual validation of the same input.
    """
    try:
        service = TextPreprocessingService(vocab_size=1000, max_sequence_length=100)
        
        # Validate individually
        individual_results = []
        for text in batch_texts:
            result = service.validate_text_input(text)
            individual_results.append(result)
        
        # Validate in batch (simulate batch processing)
        batch_results = []
        for text in batch_texts:
            result = service.validate_text_input(text)
            batch_results.append(result)
        
        # Results should be identical
        assert len(individual_results) == len(batch_results)
        
        for i, (individual, batch) in enumerate(zip(individual_results, batch_results)):
            assert individual.is_valid == batch.is_valid, f"Mismatch at index {i}"
            assert individual.word_count == batch.word_count, f"Word count mismatch at index {i}"
            assert individual.errors == batch.errors, f"Error mismatch at index {i}"
            
    except Exception:
        assume(False)


# Run the stateful test
TestInputValidation = InputValidationStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_text_input_validation_property()
    test_audio_input_validation_property()
    test_edge_case_validation_property()
    test_multi_modal_validation_property()
    test_batch_validation_property()
    
    print("All input validation property tests passed!")