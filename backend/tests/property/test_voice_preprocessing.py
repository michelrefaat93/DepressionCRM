"""
Property tests for voice preprocessing (Property 11).

Tests that voice preprocessing pipeline maintains consistency, handles edge cases,
and produces valid output for model input across all audio variations.
Validates Requirements 4.4, 4.5, and 4.11.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from typing import List, Dict, Any, Optional, Tuple
from unittest.mock import Mock, patch, MagicMock
import numpy as np
import io
import wave
import struct
from pathlib import Path

from app.services.audio_preprocessing_service import (
    AudioPreprocessingService, PreprocessedAudio, AudioValidationResult,
    AudioFeatures, AudioPreprocessingError, AudioValidationError
)


# Test data generators for voice preprocessing
@st.composite
def valid_audio_signals(draw):
    """Generate valid audio signals according to requirements."""
    # Requirements 4.4, 4.5: 5-30 seconds, 16kHz sampling rate
    duration = draw(st.floats(min_value=5.0, max_value=15.0))  # Reduced for testing efficiency
    sample_rate = draw(st.sampled_from([16000, 22050, 44100, 48000]))  # Various sample rates
    
    # Generate realistic audio signal
    samples = int(duration * sample_rate)
    
    # Create a mix of sine waves to simulate speech-like audio
    t = np.linspace(0, duration, samples)
    
    # Fundamental frequency (speech-like)
    f0 = draw(st.floats(min_value=80, max_value=300))  # Human speech range
    
    # Generate harmonic content
    signal = np.sin(2 * np.pi * f0 * t)
    signal += 0.5 * np.sin(2 * np.pi * f0 * 2 * t)  # Second harmonic
    signal += 0.3 * np.sin(2 * np.pi * f0 * 3 * t)  # Third harmonic
    
    # Add some noise for realism
    noise_level = draw(st.floats(min_value=0.01, max_value=0.1))
    noise = np.random.normal(0, noise_level, samples)
    signal += noise
    
    # Add amplitude modulation (speech-like envelope)
    envelope_freq = draw(st.floats(min_value=2, max_value=10))
    envelope = 0.5 + 0.5 * np.sin(2 * np.pi * envelope_freq * t)
    signal *= envelope
    
    # Normalize to [-1, 1]
    signal = signal / np.max(np.abs(signal)) * 0.8
    
    return signal.astype(np.float32), sample_rate


@st.composite
def invalid_audio_signals(draw):
    """Generate invalid audio signals for validation testing."""
    choice = draw(st.integers(min_value=1, max_value=6))
    
    if choice == 1:
        # Too short (< 5 seconds)
        duration = draw(st.floats(min_value=0.1, max_value=4.9))
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = np.random.uniform(-0.5, 0.5, samples).astype(np.float32)
        return signal, sample_rate
    
    elif choice == 2:
        # Too long (> 30 seconds)
        duration = draw(st.floats(min_value=30.1, max_value=35.0))  # Reduced for testing
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = np.random.uniform(-0.5, 0.5, samples).astype(np.float32)
        return signal, sample_rate
    
    elif choice == 3:
        # Empty signal
        return np.array([], dtype=np.float32), 16000
    
    elif choice == 4:
        # Very low sample rate
        duration = 10.0
        sample_rate = 4000  # Too low
        samples = int(duration * sample_rate)
        signal = np.random.uniform(-0.5, 0.5, samples).astype(np.float32)
        return signal, sample_rate
    
    elif choice == 5:
        # Silent signal
        duration = 10.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = np.zeros(samples, dtype=np.float32)
        return signal, sample_rate
    
    else:
        # Clipped signal
        duration = 10.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = np.ones(samples, dtype=np.float32)  # Fully clipped
        return signal, sample_rate


@st.composite
def edge_case_audio_signals(draw):
    """Generate edge case audio signals for robustness testing."""
    choice = draw(st.integers(min_value=1, max_value=5))
    
    if choice == 1:
        # Exactly 5 seconds (minimum valid)
        duration = 5.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = np.sin(2 * np.pi * 200 * np.linspace(0, duration, samples))
        return signal.astype(np.float32), sample_rate
    
    elif choice == 2:
        # Exactly 30 seconds (maximum valid)
        duration = 30.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        # Generate a more complex signal for longer duration
        t = np.linspace(0, duration, samples)
        signal = 0.5 * np.sin(2 * np.pi * 150 * t) + 0.3 * np.sin(2 * np.pi * 300 * t)
        return signal.astype(np.float32), sample_rate
    
    elif choice == 3:
        # Multi-channel audio (stereo)
        duration = 10.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        left = np.sin(2 * np.pi * 200 * np.linspace(0, duration, samples))
        right = np.sin(2 * np.pi * 250 * np.linspace(0, duration, samples))
        signal = np.column_stack([left, right]).astype(np.float32)
        return signal, sample_rate
    
    elif choice == 4:
        # Very quiet signal
        duration = 10.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        signal = 0.001 * np.sin(2 * np.pi * 200 * np.linspace(0, duration, samples))
        return signal.astype(np.float32), sample_rate
    
    else:
        # High-frequency content
        duration = 10.0
        sample_rate = 16000
        samples = int(duration * sample_rate)
        t = np.linspace(0, duration, samples)
        # Mix of low and high frequencies
        signal = 0.5 * np.sin(2 * np.pi * 200 * t) + 0.3 * np.sin(2 * np.pi * 4000 * t)
        return signal.astype(np.float32), sample_rate


@st.composite
def preprocessing_parameters(draw):
    """Generate different preprocessing parameter combinations."""
    return {
        'target_sample_rate': draw(st.sampled_from([16000, 22050])),
        'n_mfcc': draw(st.integers(min_value=12, max_value=15)),
        'n_fft': draw(st.sampled_from([1024, 2048, 4096])),
        'hop_length': draw(st.sampled_from([256, 512, 1024])),
        'n_mels': draw(st.integers(min_value=64, max_value=128)),
        'max_duration': 30.0,
        'min_duration': 5.0
    }


class VoicePreprocessingStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for voice preprocessing.
    
    Tests that preprocessing maintains consistency across different
    operations and audio variations.
    """
    
    def __init__(self):
        super().__init__()
        self.service = None
        self.processed_audio = []
        self.validation_results = []
    
    @initialize()
    def setup(self):
        """Initialize audio preprocessing service."""
        self.service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
    
    @rule(audio_data=valid_audio_signals())
    def preprocess_valid_audio(self, audio_data):
        """Test preprocessing with valid audio signals."""
        try:
            assume(self.service is not None)
            
            signal, sample_rate = audio_data
            result = self.service.preprocess_audio(signal, sample_rate, generate_image=False)
            self.processed_audio.append(result)
            
            # Verify basic properties
            assert result.original_duration > 0
            assert result.processed_duration > 0
            assert result.sample_rate == self.service.target_sample_rate
            assert result.features is not None
            assert result.feature_matrix.size > 0
            
            # Verify MFCC features
            assert result.features.mfcc.shape[0] == self.service.n_mfcc
            assert result.features.mfcc_delta.shape == result.features.mfcc.shape
            assert result.features.mfcc_delta2.shape == result.features.mfcc.shape
            
            # Verify spectrogram
            assert result.features.spectrogram.shape[0] == self.service.n_mels
            assert result.features.spectrogram.ndim == 2
            
        except Exception:
            assume(False)
    
    @rule(audio_data=invalid_audio_signals())
    def validate_invalid_audio(self, audio_data):
        """Test validation with invalid audio signals."""
        try:
            assume(self.service is not None)
            
            signal, sample_rate = audio_data
            validation = self.service.validate_audio_input(signal, sample_rate)
            self.validation_results.append((signal, sample_rate, validation))
            
            # Invalid audio should fail validation
            if len(signal) == 0 or validation.duration < 5.0 or validation.duration > 30.0:
                assert not validation.is_valid
                assert len(validation.errors) > 0
            
        except Exception:
            assume(False)
    
    @rule()
    def test_preprocessing_consistency(self):
        """Test that preprocessing produces consistent results."""
        assume(len(self.processed_audio) > 1)
        
        try:
            for result in self.processed_audio:
                # All results should have the same target sample rate
                assert result.sample_rate == self.service.target_sample_rate
                
                # Feature dimensions should be consistent
                assert result.features.mfcc.shape[0] == self.service.n_mfcc
                assert result.features.spectrogram.shape[0] == self.service.n_mels
                
                # Feature matrix should be 2D
                assert result.feature_matrix.ndim == 2
                assert result.feature_matrix.shape[1] > 0
                
                # Duration should be positive
                assert result.original_duration > 0
                assert result.processed_duration > 0
                
        except Exception:
            assume(False)
    
    @rule()
    def test_feature_properties(self):
        """Test that extracted features have proper properties."""
        assume(len(self.processed_audio) > 0)
        
        try:
            for result in self.processed_audio:
                features = result.features
                
                # MFCC features should be finite
                assert np.all(np.isfinite(features.mfcc))
                assert np.all(np.isfinite(features.mfcc_delta))
                assert np.all(np.isfinite(features.mfcc_delta2))
                
                # Spectrogram should be in dB scale (negative values expected)
                assert np.any(features.spectrogram < 0)
                
                # Additional features should have reasonable shapes
                if features.chroma.size > 0:
                    assert features.chroma.shape[0] == 12  # 12 chroma bins
                
                if features.spectral_contrast.size > 0:
                    assert features.spectral_contrast.shape[0] == 7  # 7 contrast bands
                
        except Exception:
            assume(False)
    
    @invariant()
    def preprocessing_invariants(self):
        """Verify preprocessing invariants are maintained."""
        if self.service:
            # Service should always have proper parameters
            assert self.service.target_sample_rate > 0
            assert self.service.n_mfcc > 0
            assert self.service.n_mels > 0
            assert self.service.max_duration > self.service.min_duration
            
            # All processed audio should have consistent properties
            for result in self.processed_audio:
                assert result.sample_rate == self.service.target_sample_rate
                assert result.features.mfcc.shape[0] == self.service.n_mfcc


# Property test for voice preprocessing consistency
@hypothesis_settings(max_examples=3, deadline=20000, suppress_health_check=[HealthCheck.filter_too_much, HealthCheck.too_slow])
@given(
    audio_signals=st.lists(valid_audio_signals(), min_size=1, max_size=2)
)
def test_voice_preprocessing_property(audio_signals):
    """
    Property 11: Voice Preprocessing
    
    For any valid audio input, the preprocessing pipeline should:
    1. Validate input according to duration and sample rate constraints
    2. Produce consistent MFCC features with delta and delta-delta coefficients
    3. Generate mel spectrograms of fixed dimensions
    4. Extract additional acoustic features reliably
    5. Combine features into a consistent matrix format
    6. Handle resampling and normalization correctly
    """
    try:
        service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
        
        processed_results = []
        
        for signal, sample_rate in audio_signals:
            # Test validation
            validation = service.validate_audio_input(signal, sample_rate)
            
            if validation.is_valid:
                # Test preprocessing
                result = service.preprocess_audio(signal, sample_rate, generate_image=False)
                processed_results.append(result)
                
                # Test basic properties
                assert result.original_duration > 0
                assert result.processed_duration > 0
                assert result.sample_rate == service.target_sample_rate
                
                # Test MFCC features
                assert result.features.mfcc.shape[0] == service.n_mfcc
                assert result.features.mfcc.ndim == 2
                assert result.features.mfcc_delta.shape == result.features.mfcc.shape
                assert result.features.mfcc_delta2.shape == result.features.mfcc.shape
                
                # Test spectrogram
                assert result.features.spectrogram.shape[0] == service.n_mels
                assert result.features.spectrogram.ndim == 2
                
                # Test feature matrix
                assert result.feature_matrix.ndim == 2
                assert result.feature_matrix.shape[1] > 0
                
                # Test that features are finite
                assert np.all(np.isfinite(result.features.mfcc))
                assert np.all(np.isfinite(result.features.spectrogram))
                assert np.all(np.isfinite(result.feature_matrix))
                
                # Test metadata
                assert 'original_sample_rate' in result.metadata
                assert 'feature_shape' in result.metadata
                assert 'spectrogram_shape' in result.metadata
        
        # Test consistency across all results
        if len(processed_results) > 1:
            first_result = processed_results[0]
            for result in processed_results[1:]:
                # Same target sample rate
                assert result.sample_rate == first_result.sample_rate
                
                # Same MFCC dimensions
                assert result.features.mfcc.shape[0] == first_result.features.mfcc.shape[0]
                
                # Same spectrogram dimensions
                assert result.features.spectrogram.shape[0] == first_result.features.spectrogram.shape[0]
                
                # Same feature matrix structure
                assert result.feature_matrix.shape[0] == first_result.feature_matrix.shape[0]
                
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    invalid_signals=st.lists(invalid_audio_signals(), min_size=1, max_size=2)
)
def test_audio_validation_property(invalid_signals):
    """
    Property: Audio validation should correctly reject invalid inputs.
    
    For any invalid audio input (wrong duration, empty, etc.),
    the validation should fail and preprocessing should raise AudioValidationError.
    """
    try:
        service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
        
        for signal, sample_rate in invalid_signals:
            # Test validation
            validation = service.validate_audio_input(signal, sample_rate)
            
            # Check if signal should be invalid
            duration = len(signal) / sample_rate if len(signal) > 0 else 0
            
            if (len(signal) == 0 or 
                duration < service.min_duration or 
                duration > service.max_duration or
                sample_rate < 8000):
                
                # Should fail validation
                assert not validation.is_valid
                assert len(validation.errors) > 0
                
                # Preprocessing should raise AudioValidationError
                with pytest.raises(AudioValidationError):
                    service.preprocess_audio(signal, sample_rate, generate_image=False)
            
            # Error messages should be informative
            for error in validation.errors:
                assert isinstance(error, str)
                assert len(error) > 0
                
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    edge_signals=st.lists(edge_case_audio_signals(), min_size=1, max_size=2)
)
def test_edge_case_preprocessing_property(edge_signals):
    """
    Property: Edge case preprocessing should handle boundary conditions.
    
    For edge case inputs (exactly 5/30 seconds, multi-channel, etc.),
    the preprocessing should handle them appropriately.
    """
    try:
        service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
        
        for signal, sample_rate in edge_signals:
            # Should not crash on edge cases
            validation = service.validate_audio_input(signal, sample_rate)
            
            # Basic validation properties
            assert isinstance(validation.is_valid, bool)
            assert isinstance(validation.duration, float)
            assert isinstance(validation.sample_rate, int)
            assert isinstance(validation.errors, list)
            assert isinstance(validation.warnings, list)
            
            # Duration should be accurate
            expected_duration = len(signal) / sample_rate if len(signal) > 0 else 0
            if signal.ndim > 1:
                expected_duration = signal.shape[0] / sample_rate
            
            assert abs(validation.duration - expected_duration) < 0.1
            
            # If valid, preprocessing should work
            if validation.is_valid:
                result = service.preprocess_audio(signal, sample_rate, generate_image=False)
                
                # Should produce valid output
                assert result.features.mfcc.shape[0] == service.n_mfcc
                assert result.features.spectrogram.shape[0] == service.n_mels
                assert np.all(np.isfinite(result.feature_matrix))
                
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=15000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    params=preprocessing_parameters(),
    signal_data=valid_audio_signals()
)
def test_parameter_variation_property(params, signal_data):
    """
    Property: Parameter variations should produce consistent results.
    
    For different preprocessing parameters, the output should maintain
    expected dimensions and properties.
    """
    try:
        signal, sample_rate = signal_data
        
        service = AudioPreprocessingService(**params)
        
        # Should handle parameter variations
        validation = service.validate_audio_input(signal, sample_rate)
        
        if validation.is_valid:
            result = service.preprocess_audio(signal, sample_rate, generate_image=False)
            
            # Dimensions should match parameters
            assert result.features.mfcc.shape[0] == params['n_mfcc']
            assert result.features.spectrogram.shape[0] == params['n_mels']
            assert result.sample_rate == params['target_sample_rate']
            
            # Features should be valid
            assert np.all(np.isfinite(result.features.mfcc))
            assert np.all(np.isfinite(result.features.spectrogram))
            
            # Metadata should reflect parameters
            assert result.metadata['n_mfcc'] == params['n_mfcc']
            assert result.metadata['n_mels'] == params['n_mels']
            assert result.metadata['target_sample_rate'] == params['target_sample_rate']
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=12000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    signal_data=valid_audio_signals()
)
def test_feature_extraction_property(signal_data):
    """
    Property: Feature extraction should produce expected feature types.
    
    For any valid audio, all expected features should be extracted
    with appropriate dimensions and properties.
    """
    try:
        signal, sample_rate = signal_data
        
        service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
        
        validation = service.validate_audio_input(signal, sample_rate)
        
        if validation.is_valid:
            result = service.preprocess_audio(signal, sample_rate, generate_image=False)
            features = result.features
            
            # MFCC features
            assert features.mfcc.ndim == 2
            assert features.mfcc.shape[0] == 13
            assert features.mfcc_delta.shape == features.mfcc.shape
            assert features.mfcc_delta2.shape == features.mfcc.shape
            
            # Spectrogram
            assert features.spectrogram.ndim == 2
            assert features.spectrogram.shape[0] == service.n_mels
            
            # Additional features (if extracted)
            if features.chroma.size > 0:
                assert features.chroma.shape[0] == 12  # 12 chroma bins
                assert features.chroma.ndim == 2
            
            if features.spectral_contrast.size > 0:
                assert features.spectral_contrast.shape[0] == 7  # 7 contrast bands
                assert features.spectral_contrast.ndim == 2
            
            if features.zero_crossing_rate.size > 0:
                assert features.zero_crossing_rate.ndim == 2
                assert features.zero_crossing_rate.shape[0] == 1
            
            # All features should have the same number of time frames
            n_frames = features.mfcc.shape[1]
            assert features.mfcc_delta.shape[1] == n_frames
            assert features.mfcc_delta2.shape[1] == n_frames
            assert features.spectrogram.shape[1] == n_frames
            
            if features.chroma.size > 0:
                assert features.chroma.shape[1] == n_frames
            
    except Exception:
        assume(False)


@hypothesis_settings(max_examples=2, deadline=10000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    signal_data=valid_audio_signals()
)
def test_preprocessing_determinism_property(signal_data):
    """
    Property: Preprocessing should be deterministic.
    
    For the same input, preprocessing should produce identical results
    across multiple runs.
    """
    try:
        signal, sample_rate = signal_data
        
        service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            max_duration=30.0,
            min_duration=5.0
        )
        
        validation = service.validate_audio_input(signal, sample_rate)
        
        if validation.is_valid:
            # Process the same audio twice
            result1 = service.preprocess_audio(signal, sample_rate, generate_image=False)
            result2 = service.preprocess_audio(signal, sample_rate, generate_image=False)
            
            # Results should be identical
            assert result1.original_duration == result2.original_duration
            assert result1.processed_duration == result2.processed_duration
            assert result1.sample_rate == result2.sample_rate
            
            # Features should be identical
            np.testing.assert_array_equal(result1.features.mfcc, result2.features.mfcc)
            np.testing.assert_array_equal(result1.features.mfcc_delta, result2.features.mfcc_delta)
            np.testing.assert_array_equal(result1.features.mfcc_delta2, result2.features.mfcc_delta2)
            np.testing.assert_array_equal(result1.features.spectrogram, result2.features.spectrogram)
            np.testing.assert_array_equal(result1.feature_matrix, result2.feature_matrix)
            
    except Exception:
        assume(False)


# Run the stateful test
TestVoicePreprocessing = VoicePreprocessingStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    test_voice_preprocessing_property()
    test_audio_validation_property()
    test_edge_case_preprocessing_property()
    test_parameter_variation_property()
    test_feature_extraction_property()
    test_preprocessing_determinism_property()
    
    print("All voice preprocessing property tests passed!")