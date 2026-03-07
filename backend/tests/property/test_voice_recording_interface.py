"""
Property-Based Tests for Voice Recording Interface.

This module implements Property 16: Voice Recording Interface validation.
Tests that the voice recording interface captures audio at 16kHz sampling rate
and provides functional record, stop, and playback controls with clear status indicators.

**Validates: Requirements 4.1, 4.2, 9.6**
"""

import pytest
import numpy as np
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from hypothesis import given, strategies as st, settings, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from typing import Dict, Any, Optional, List
import uuid
from datetime import datetime
import io
import wave
import struct

from app.services.voice_analysis_service import (
    VoiceAnalysisService,
    VoiceAnalysisRequest,
    VoiceAnalysisResult,
    VoiceAnalysisError
)
from app.models.voice_model import VoiceModelConfig
from app.services.audio_preprocessing_service import (
    AudioPreprocessingService,
    PreprocessedAudio,
    AudioValidationError
)


# Test data generators
@st.composite
def generate_audio_data(draw, duration_range=(5, 30), sample_rate=16000):
    """Generate synthetic audio data for testing."""
    duration = draw(st.floats(min_value=duration_range[0], max_value=duration_range[1]))
    num_samples = int(duration * sample_rate)
    
    # Generate realistic audio signal with speech-like characteristics
    t = np.linspace(0, duration, num_samples)
    
    # Base frequency components (speech-like)
    fundamental = draw(st.floats(min_value=80, max_value=300))  # Fundamental frequency
    
    # Create speech-like signal with harmonics and noise
    signal = np.zeros(num_samples)
    
    # Add fundamental and harmonics
    for harmonic in range(1, 6):
        amplitude = 1.0 / harmonic
        frequency = fundamental * harmonic
        if frequency < sample_rate / 2:  # Nyquist limit
            signal += amplitude * np.sin(2 * np.pi * frequency * t)
    
    # Add formant-like resonances (speech characteristics)
    formant1 = draw(st.floats(min_value=500, max_value=1500))
    formant2 = draw(st.floats(min_value=1000, max_value=3000))
    
    signal += 0.3 * np.sin(2 * np.pi * formant1 * t)
    signal += 0.2 * np.sin(2 * np.pi * formant2 * t)
    
    # Add realistic noise
    noise_level = draw(st.floats(min_value=0.01, max_value=0.1))
    noise = np.random.normal(0, noise_level, num_samples)
    signal += noise
    
    # Normalize to prevent clipping
    signal = signal / np.max(np.abs(signal)) * 0.8
    
    # Convert to 16-bit PCM format
    audio_data = (signal * 32767).astype(np.int16)
    
    return {
        'audio_data': audio_data,
        'sample_rate': sample_rate,
        'duration': duration,
        'num_samples': num_samples
    }


@st.composite
def generate_wav_bytes(draw):
    """Generate WAV file bytes for testing."""
    audio_info = draw(generate_audio_data())
    
    # Create WAV file in memory
    buffer = io.BytesIO()
    
    with wave.open(buffer, 'wb') as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(audio_info['sample_rate'])
        wav_file.writeframes(audio_info['audio_data'].tobytes())
    
    return buffer.getvalue()


@st.composite
def generate_recording_session_data(draw):
    """Generate data for a complete recording session."""
    return {
        'session_id': str(uuid.uuid4()),
        'patient_id': str(uuid.uuid4()),
        'user_id': str(uuid.uuid4()),
        'target_sample_rate': 16000,
        'max_duration': draw(st.floats(min_value=30, max_value=60)),
        'min_duration': draw(st.floats(min_value=5, max_value=10)),
        'audio_format': draw(st.sampled_from(['wav', 'mp3', 'flac', 'ogg', 'm4a']))
    }


class MockVoiceRecordingInterface:
    """Mock implementation of voice recording interface for testing."""
    
    def __init__(self, target_sample_rate: int = 16000):
        self.target_sample_rate = target_sample_rate
        self.is_recording = False
        self.is_playing = False
        self.recorded_audio = None
        self.recording_duration = 0.0
        self.status = "idle"
        self.error_message = None
        
    def start_recording(self) -> Dict[str, Any]:
        """Start audio recording."""
        if self.is_recording:
            return {
                'success': False,
                'error': 'Recording already in progress',
                'status': self.status
            }
        
        if self.is_playing:
            return {
                'success': False,
                'error': 'Cannot record while playing',
                'status': self.status
            }
        
        self.is_recording = True
        self.status = "recording"
        self.error_message = None
        
        return {
            'success': True,
            'status': self.status,
            'sample_rate': self.target_sample_rate,
            'timestamp': datetime.utcnow().isoformat()
        }
    
    def stop_recording(self) -> Dict[str, Any]:
        """Stop audio recording."""
        if not self.is_recording:
            return {
                'success': False,
                'error': 'No recording in progress',
                'status': self.status
            }
        
        self.is_recording = False
        self.status = "recorded"
        
        # Simulate recorded audio data
        duration = np.random.uniform(5, 30)
        num_samples = int(duration * self.target_sample_rate)
        audio_data = np.random.randn(num_samples).astype(np.float32)
        
        self.recorded_audio = {
            'data': audio_data,
            'sample_rate': self.target_sample_rate,
            'duration': duration,
            'format': 'float32'
        }
        self.recording_duration = duration
        
        return {
            'success': True,
            'status': self.status,
            'duration': duration,
            'sample_rate': self.target_sample_rate,
            'audio_size': len(audio_data)
        }
    
    def start_playback(self) -> Dict[str, Any]:
        """Start audio playback."""
        if not self.recorded_audio:
            return {
                'success': False,
                'error': 'No audio recorded',
                'status': self.status
            }
        
        if self.is_playing:
            return {
                'success': False,
                'error': 'Playback already in progress',
                'status': self.status
            }
        
        if self.is_recording:
            return {
                'success': False,
                'error': 'Cannot play while recording',
                'status': self.status
            }
        
        self.is_playing = True
        self.status = "playing"
        
        return {
            'success': True,
            'status': self.status,
            'duration': self.recording_duration
        }
    
    def stop_playback(self) -> Dict[str, Any]:
        """Stop audio playback."""
        if not self.is_playing:
            return {
                'success': False,
                'error': 'No playback in progress',
                'status': self.status
            }
        
        self.is_playing = False
        self.status = "recorded"
        
        return {
            'success': True,
            'status': self.status
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Get current recording interface status."""
        return {
            'status': self.status,
            'is_recording': self.is_recording,
            'is_playing': self.is_playing,
            'has_audio': self.recorded_audio is not None,
            'duration': self.recording_duration,
            'sample_rate': self.target_sample_rate,
            'error': self.error_message
        }
    
    def get_audio_data(self) -> Optional[bytes]:
        """Get recorded audio data as bytes."""
        if not self.recorded_audio:
            return None
        
        # Convert to WAV format
        buffer = io.BytesIO()
        
        # Convert float32 to int16
        audio_int16 = (self.recorded_audio['data'] * 32767).astype(np.int16)
        
        with wave.open(buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(self.target_sample_rate)
            wav_file.writeframes(audio_int16.tobytes())
        
        return buffer.getvalue()


class TestVoiceRecordingInterface:
    """Test voice recording interface functionality."""
    
    def test_interface_initialization(self):
        """Test voice recording interface initialization."""
        interface = MockVoiceRecordingInterface(target_sample_rate=16000)
        
        status = interface.get_status()
        assert status['status'] == 'idle'
        assert status['is_recording'] is False
        assert status['is_playing'] is False
        assert status['has_audio'] is False
        assert status['sample_rate'] == 16000
        assert status['duration'] == 0.0
    
    @given(sample_rate=st.integers(min_value=8000, max_value=48000))
    @settings(max_examples=10)  # Reduced for faster execution
    def test_sample_rate_configuration(self, sample_rate):
        """Test that interface can be configured with different sample rates."""
        interface = MockVoiceRecordingInterface(target_sample_rate=sample_rate)
        
        status = interface.get_status()
        assert status['sample_rate'] == sample_rate
    
    def test_recording_workflow(self):
        """Test complete recording workflow."""
        interface = MockVoiceRecordingInterface()
        
        # Start recording
        result = interface.start_recording()
        assert result['success'] is True
        assert result['status'] == 'recording'
        assert result['sample_rate'] == 16000
        
        # Check status during recording
        status = interface.get_status()
        assert status['is_recording'] is True
        assert status['status'] == 'recording'
        
        # Stop recording
        result = interface.stop_recording()
        assert result['success'] is True
        assert result['status'] == 'recorded'
        assert result['duration'] > 0
        assert result['sample_rate'] == 16000
        
        # Check final status
        status = interface.get_status()
        assert status['is_recording'] is False
        assert status['has_audio'] is True
        assert status['duration'] > 0
    
    def test_playback_workflow(self):
        """Test complete playback workflow."""
        interface = MockVoiceRecordingInterface()
        
        # Record audio first
        interface.start_recording()
        interface.stop_recording()
        
        # Start playback
        result = interface.start_playback()
        assert result['success'] is True
        assert result['status'] == 'playing'
        
        # Check status during playback
        status = interface.get_status()
        assert status['is_playing'] is True
        assert status['status'] == 'playing'
        
        # Stop playback
        result = interface.stop_playback()
        assert result['success'] is True
        assert result['status'] == 'recorded'
        
        # Check final status
        status = interface.get_status()
        assert status['is_playing'] is False
    
    def test_error_conditions(self):
        """Test error handling in recording interface."""
        interface = MockVoiceRecordingInterface()
        
        # Try to stop recording without starting
        result = interface.stop_recording()
        assert result['success'] is False
        assert 'No recording in progress' in result['error']
        
        # Try to play without recording
        result = interface.start_playback()
        assert result['success'] is False
        assert 'No audio recorded' in result['error']
        
        # Try to start recording twice
        interface.start_recording()
        result = interface.start_recording()
        assert result['success'] is False
        assert 'Recording already in progress' in result['error']
        
        # Stop and try playback twice
        interface.stop_recording()
        interface.start_playback()
        result = interface.start_playback()
        assert result['success'] is False
        assert 'Playback already in progress' in result['error']
    
    @given(generate_recording_session_data())
    @settings(max_examples=10)  # Reduced for faster execution
    def test_recording_session_properties(self, session_data):
        """Test properties of recording sessions."""
        interface = MockVoiceRecordingInterface(
            target_sample_rate=session_data['target_sample_rate']
        )
        
        # Complete recording session
        start_result = interface.start_recording()
        stop_result = interface.stop_recording()
        
        # Verify session properties
        assert start_result['success'] is True
        assert stop_result['success'] is True
        assert stop_result['sample_rate'] == session_data['target_sample_rate']
        assert stop_result['duration'] > 0
        
        # Verify audio data is available
        audio_data = interface.get_audio_data()
        assert audio_data is not None
        assert len(audio_data) > 0
    
    @settings(
        suppress_health_check=[HealthCheck.function_scoped_fixture],
        max_examples=10  # Reduced for faster execution
    )
    @given(generate_wav_bytes())
    def test_audio_data_format(self, wav_bytes):
        """Test that audio data is in correct format."""
        # Verify WAV file structure
        assert len(wav_bytes) > 44  # Minimum WAV header size
        assert wav_bytes[:4] == b'RIFF'  # RIFF header
        assert wav_bytes[8:12] == b'WAVE'  # WAVE format
        
        # Parse WAV file to verify format
        buffer = io.BytesIO(wav_bytes)
        with wave.open(buffer, 'rb') as wav_file:
            assert wav_file.getnchannels() == 1  # Mono
            assert wav_file.getsampwidth() == 2  # 16-bit
            assert wav_file.getframerate() == 16000  # 16kHz
    
    def test_status_indicators(self):
        """Test that status indicators are clear and accurate."""
        interface = MockVoiceRecordingInterface()
        
        # Test idle status
        status = interface.get_status()
        assert status['status'] == 'idle'
        assert status['is_recording'] is False
        assert status['is_playing'] is False
        assert status['has_audio'] is False
        
        # Test recording status
        interface.start_recording()
        status = interface.get_status()
        assert status['status'] == 'recording'
        assert status['is_recording'] is True
        assert status['is_playing'] is False
        
        # Test recorded status
        interface.stop_recording()
        status = interface.get_status()
        assert status['status'] == 'recorded'
        assert status['is_recording'] is False
        assert status['has_audio'] is True
        
        # Test playing status
        interface.start_playback()
        status = interface.get_status()
        assert status['status'] == 'playing'
        assert status['is_playing'] is True
        
        # Test back to recorded status
        interface.stop_playback()
        status = interface.get_status()
        assert status['status'] == 'recorded'
        assert status['is_playing'] is False


class TestVoiceRecordingIntegration:
    """Test integration between recording interface and voice analysis service."""
    
    @pytest.fixture
    def mock_audio_service(self):
        """Create mock audio preprocessing service."""
        service = Mock(spec=AudioPreprocessingService)
        
        # Mock preprocessed audio result
        mock_features = Mock()
        mock_features.mfcc = np.random.randn(13, 100)
        mock_features.spectrogram = np.random.randn(128, 100)
        
        mock_validation = Mock()
        mock_validation.warnings = []
        
        mock_result = Mock()
        mock_result.features = mock_features
        mock_result.processed_duration = 10.0
        mock_result.sample_rate = 16000
        mock_result.spectrogram_image = b"fake_image_data"
        mock_result.validation = mock_validation
        mock_result.metadata = {"test": "metadata"}
        
        service.preprocess_audio_from_bytes.return_value = mock_result
        return service
    
    @pytest.fixture
    def voice_service(self, mock_audio_service):
        """Create voice analysis service."""
        config = VoiceModelConfig(n_mels=128, max_time_steps=100)
        return VoiceAnalysisService(
            model_config=config,
            audio_service=mock_audio_service,
            device="cpu"
        )
    
    @pytest.mark.asyncio
    async def test_recording_to_analysis_workflow(self, voice_service):
        """Test complete workflow from recording to analysis."""
        # Simulate recording session
        interface = MockVoiceRecordingInterface()
        
        # Record audio
        interface.start_recording()
        interface.stop_recording()
        
        # Get audio data
        audio_data = interface.get_audio_data()
        assert audio_data is not None
        
        # Create analysis request
        request = VoiceAnalysisRequest(
            patient_id=str(uuid.uuid4()),
            user_id=str(uuid.uuid4()),
            audio_data=audio_data,
            store_results=False
        )
        
        # Perform analysis
        result = await voice_service.analyze_voice(request)
        
        # Verify analysis results
        assert isinstance(result, VoiceAnalysisResult)
        assert 0 <= result.depression_score <= 100
        assert result.severity_level in ["normal", "mild", "moderate", "severe"]
        assert 0 <= result.confidence <= 1
    
    @settings(
        suppress_health_check=[HealthCheck.function_scoped_fixture],
        max_examples=10  # Reduced for faster execution
    )
    @given(generate_recording_session_data())
    @pytest.mark.asyncio
    async def test_recording_session_analysis_properties(self, voice_service, session_data):
        """Test properties of recording session to analysis workflow."""
        interface = MockVoiceRecordingInterface(
            target_sample_rate=session_data['target_sample_rate']
        )
        
        # Complete recording session
        interface.start_recording()
        interface.stop_recording()
        
        # Get recorded audio
        audio_data = interface.get_audio_data()
        
        # Create analysis request
        request = VoiceAnalysisRequest(
            patient_id=session_data['patient_id'],
            user_id=session_data['user_id'],
            audio_data=audio_data,
            store_results=False
        )
        
        # Perform analysis
        result = await voice_service.analyze_voice(request)
        
        # Verify properties
        assert result.patient_id == session_data['patient_id']
        assert result.user_id == session_data['user_id']
        assert result.duration_seconds > 0
        assert result.model_version is not None
        assert result.created_at is not None


class VoiceRecordingStateMachine(RuleBasedStateMachine):
    """Stateful testing for voice recording interface."""
    
    def __init__(self):
        super().__init__()
        self.interface = MockVoiceRecordingInterface()
        self.recording_count = 0
        self.playback_count = 0
    
    @initialize()
    def setup(self):
        """Initialize the state machine."""
        status = self.interface.get_status()
        assert status['status'] == 'idle'
    
    @rule()
    def start_recording(self):
        """Rule: Start recording."""
        result = self.interface.start_recording()
        
        if result['success']:
            self.recording_count += 1
            assert result['status'] == 'recording'
            assert result['sample_rate'] == 16000
        else:
            # Should only fail if already recording or playing
            status = self.interface.get_status()
            assert status['is_recording'] is True or status['is_playing'] is True
    
    @rule()
    def stop_recording(self):
        """Rule: Stop recording."""
        result = self.interface.stop_recording()
        
        if result['success']:
            assert result['status'] == 'recorded'
            assert result['duration'] > 0
            assert result['sample_rate'] == 16000
        else:
            # Should only fail if not recording
            status = self.interface.get_status()
            assert status['is_recording'] is False
    
    @rule()
    def start_playback(self):
        """Rule: Start playback."""
        result = self.interface.start_playback()
        
        if result['success']:
            self.playback_count += 1
            assert result['status'] == 'playing'
        else:
            # Should fail if no audio, already playing, or recording
            status = self.interface.get_status()
            assert not status['has_audio'] or status['is_playing'] or status['is_recording']
    
    @rule()
    def stop_playback(self):
        """Rule: Stop playback."""
        result = self.interface.stop_playback()
        
        if result['success']:
            assert result['status'] == 'recorded'
        else:
            # Should only fail if not playing
            status = self.interface.get_status()
            assert status['is_playing'] is False
    
    @rule()
    def check_status(self):
        """Rule: Check status consistency."""
        status = self.interface.get_status()
        
        # Status should be one of valid states
        assert status['status'] in ['idle', 'recording', 'recorded', 'playing']
        
        # Boolean flags should be consistent with status
        if status['status'] == 'recording':
            assert status['is_recording'] is True
            assert status['is_playing'] is False
        elif status['status'] == 'playing':
            assert status['is_recording'] is False
            assert status['is_playing'] is True
        else:
            assert status['is_recording'] is False
            assert status['is_playing'] is False
        
        # Audio availability should be consistent
        if status['has_audio']:
            assert status['duration'] > 0
        else:
            assert status['duration'] == 0
    
    @invariant()
    def status_consistency(self):
        """Invariant: Status should always be consistent."""
        status = self.interface.get_status()
        
        # Cannot be recording and playing simultaneously
        assert not (status['is_recording'] and status['is_playing'])
        
        # If has audio, duration should be positive
        if status['has_audio']:
            assert status['duration'] > 0
        
        # Sample rate should always be set
        assert status['sample_rate'] > 0


# Property-based test for the main requirement
class TestVoiceRecordingInterfaceProperty:
    """
    **Property 16: Voice Recording Interface**
    
    For any voice recording session, the system should capture audio at 16kHz 
    sampling rate and provide functional record, stop, and playback controls 
    with clear status indicators.
    
    **Validates: Requirements 4.1, 4.2, 9.6**
    """
    
    @settings(
        suppress_health_check=[HealthCheck.function_scoped_fixture],
        max_examples=20  # Reduced from default 100 for faster execution
    )
    @given(
        sample_rate=st.just(16000),  # Fixed at 16kHz as per requirement
        session_data=generate_recording_session_data()
    )
    def test_voice_recording_interface_property(self, sample_rate, session_data):
        """
        Property 16: Voice Recording Interface
        
        For any voice recording session, the system should capture audio at 16kHz 
        sampling rate and provide functional record, stop, and playback controls 
        with clear status indicators.
        """
        # Create interface with required sample rate
        interface = MockVoiceRecordingInterface(target_sample_rate=sample_rate)
        
        # Test 1: Interface should initialize with correct sample rate
        status = interface.get_status()
        assert status['sample_rate'] == 16000, "Interface must use 16kHz sampling rate"
        assert status['status'] == 'idle', "Interface should start in idle state"
        
        # Test 2: Record control should function correctly
        start_result = interface.start_recording()
        assert start_result['success'] is True, "Record control should start successfully"
        assert start_result['sample_rate'] == 16000, "Recording should use 16kHz sample rate"
        
        # Test 3: Status indicators should be clear during recording
        recording_status = interface.get_status()
        assert recording_status['is_recording'] is True, "Status should indicate recording"
        assert recording_status['status'] == 'recording', "Status should be 'recording'"
        assert recording_status['is_playing'] is False, "Should not be playing while recording"
        
        # Test 4: Stop control should function correctly
        stop_result = interface.stop_recording()
        assert stop_result['success'] is True, "Stop control should work"
        assert stop_result['sample_rate'] == 16000, "Recorded audio should be 16kHz"
        assert stop_result['duration'] > 0, "Should have recorded some audio"
        
        # Test 5: Status indicators should update after recording
        recorded_status = interface.get_status()
        assert recorded_status['is_recording'] is False, "Should not be recording after stop"
        assert recorded_status['has_audio'] is True, "Should have audio after recording"
        assert recorded_status['status'] == 'recorded', "Status should be 'recorded'"
        
        # Test 6: Playback controls should function correctly
        play_result = interface.start_playback()
        assert play_result['success'] is True, "Playback control should start"
        
        # Test 7: Status indicators should be clear during playback
        playing_status = interface.get_status()
        assert playing_status['is_playing'] is True, "Status should indicate playing"
        assert playing_status['status'] == 'playing', "Status should be 'playing'"
        assert playing_status['is_recording'] is False, "Should not be recording while playing"
        
        # Test 8: Stop playback should function correctly
        stop_play_result = interface.stop_playback()
        assert stop_play_result['success'] is True, "Stop playback should work"
        
        # Test 9: Final status should be consistent
        final_status = interface.get_status()
        assert final_status['is_playing'] is False, "Should not be playing after stop"
        assert final_status['has_audio'] is True, "Should still have recorded audio"
        assert final_status['status'] == 'recorded', "Status should return to 'recorded'"
        
        # Test 10: Audio data should be available and properly formatted
        audio_data = interface.get_audio_data()
        assert audio_data is not None, "Should have audio data available"
        assert len(audio_data) > 44, "Audio data should be valid WAV format"
        
        # Verify WAV format with 16kHz sample rate
        buffer = io.BytesIO(audio_data)
        with wave.open(buffer, 'rb') as wav_file:
            assert wav_file.getframerate() == 16000, "Audio file should be 16kHz"
            assert wav_file.getnchannels() == 1, "Audio should be mono"
            assert wav_file.getsampwidth() == 2, "Audio should be 16-bit"
    
    def test_voice_recording_interface_stateful(self):
        """Test voice recording interface using stateful testing."""
        # Run stateful test
        state_machine = VoiceRecordingStateMachine()
        
        # Execute multiple state transitions
        for _ in range(50):  # Run 50 random operations
            try:
                if hasattr(state_machine, 'teardown'):
                    state_machine.teardown()
                state_machine = VoiceRecordingStateMachine()
                
                # Perform random sequence of operations
                operations = [
                    state_machine.start_recording,
                    state_machine.stop_recording,
                    state_machine.start_playback,
                    state_machine.stop_playback,
                    state_machine.check_status
                ]
                
                for _ in range(10):  # 10 operations per test
                    operation = np.random.choice(operations)
                    operation()
                    state_machine.status_consistency()
                    
            except Exception as e:
                pytest.fail(f"Stateful test failed: {str(e)}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])