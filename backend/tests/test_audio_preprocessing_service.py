"""
Unit tests for audio preprocessing service.

Tests MFCC extraction, noise removal, and audio validation.
"""

import pytest
import numpy as np
from app.services.audio_preprocessing_service import AudioPreprocessingService


class TestAudioPreprocessingService:
    """Test audio preprocessing functionality."""
    
    @pytest.fixture
    def audio_service(self):
        """Create audio preprocessing service."""
        return AudioPreprocessingService()
    
    @pytest.fixture
    def sample_audio(self):
        """Generate sample audio data."""
        sample_rate = 16000
        duration = 10.0  # 10 seconds
        t = np.linspace(0, duration, int(sample_rate * duration))
        # Generate 440 Hz sine wave (A4 note)
        audio = 0.5 * np.sin(2 * np.pi * 440 * t)
        return audio, sample_rate
    
    def test_mfcc_extraction(self, audio_service, sample_audio):
        """Test MFCC feature extraction."""
        audio, sample_rate = sample_audio
        
        mfcc_features = audio_service.extract_mfcc(audio, sample_rate)
        
        assert mfcc_features is not None
        assert mfcc_features.shape[0] == 13  # 13 MFCC coefficients
        assert not np.isnan(mfcc_features).any()
    
    def test_audio_validation_valid(self, audio_service, sample_audio):
        """Test audio validation with valid audio."""
        audio, sample_rate = sample_audio
        
        is_valid, message = audio_service.validate_audio(audio, sample_rate)
        
        assert is_valid
        assert message == "Audio is valid"
    
    def test_audio_validation_too_short(self, audio_service):
        """Test audio validation with too short audio."""
        sample_rate = 16000
        duration = 3.0  # Too short (< 5 seconds)
        audio = np.random.randn(int(sample_rate * duration))
        
        is_valid, message = audio_service.validate_audio(audio, sample_rate)
        
        assert not is_valid
        assert "too short" in message.lower()
    
    def test_audio_validation_too_long(self, audio_service):
        """Test audio validation with too long audio."""
        sample_rate = 16000
        duration = 35.0  # Too long (> 30 seconds)
        audio = np.random.randn(int(sample_rate * duration))
        
        is_valid, message = audio_service.validate_audio(audio, sample_rate)
        
        assert not is_valid
        assert "too long" in message.lower()
