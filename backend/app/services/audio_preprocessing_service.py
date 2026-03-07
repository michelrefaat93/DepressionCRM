"""
Audio Preprocessing Service for Depression Analysis CRM.

This service provides comprehensive audio preprocessing capabilities including
MFCC feature extraction, noise removal, normalization, and spectrogram generation
for the depression analysis CNN-LSTM voice models.
"""

import numpy as np
import librosa
import librosa.display
import scipy.signal
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum
import structlog
import io
import soundfile as sf
from scipy.io import wavfile
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend

from app.core.config import settings

logger = structlog.get_logger()


class AudioPreprocessingError(Exception):
    """Raised when audio preprocessing fails."""
    pass


class AudioValidationError(Exception):
    """Raised when audio validation fails."""
    pass


@dataclass
class AudioValidationResult:
    """Result of audio validation."""
    is_valid: bool
    duration: float
    sample_rate: int
    channels: int
    errors: List[str]
    warnings: List[str]


@dataclass
class AudioFeatures:
    """Extracted audio features for model input."""
    mfcc: np.ndarray  # MFCC coefficients (n_mfcc, n_frames)
    mfcc_delta: np.ndarray  # Delta MFCC coefficients
    mfcc_delta2: np.ndarray  # Delta-delta MFCC coefficients
    spectrogram: np.ndarray  # Mel spectrogram for CNN input
    chroma: np.ndarray  # Chroma features
    spectral_contrast: np.ndarray  # Spectral contrast
    tonnetz: np.ndarray  # Tonal centroid features
    zero_crossing_rate: np.ndarray  # Zero crossing rate
    spectral_rolloff: np.ndarray  # Spectral rolloff
    spectral_centroid: np.ndarray  # Spectral centroid
    rms_energy: np.ndarray  # RMS energy


@dataclass
class PreprocessedAudio:
    """Result of audio preprocessing."""
    original_duration: float
    processed_duration: float
    sample_rate: int
    features: AudioFeatures
    feature_matrix: np.ndarray  # Combined feature matrix for model input
    spectrogram_image: Optional[bytes]  # PNG image of spectrogram
    validation: AudioValidationResult
    metadata: Dict[str, Any]


class AudioPreprocessingService:
    """
    Comprehensive audio preprocessing service for depression analysis.
    
    Provides MFCC extraction, noise removal, normalization, and spectrogram
    generation capabilities for CNN-LSTM voice model input.
    """
    
    def __init__(
        self,
        target_sample_rate: int = 16000,
        n_mfcc: int = 13,
        n_fft: int = 2048,
        hop_length: int = 512,
        n_mels: int = 128,
        max_duration: float = 30.0,
        min_duration: float = 5.0
    ):
        self.target_sample_rate = target_sample_rate
        self.n_mfcc = n_mfcc
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.n_mels = n_mels
        self.max_duration = max_duration
        self.min_duration = min_duration
        
        # Feature extraction parameters
        self.frame_length = n_fft
        self.win_length = n_fft
        
        logger.info(
            "Audio preprocessing service initialized",
            target_sample_rate=self.target_sample_rate,
            n_mfcc=self.n_mfcc,
            max_duration=self.max_duration,
            min_duration=self.min_duration
        )
    
    def validate_audio_input(self, audio_data: np.ndarray, sample_rate: int) -> AudioValidationResult:
        """
        Validate audio input according to requirements.
        
        Args:
            audio_data: Audio signal array
            sample_rate: Sample rate of the audio
            
        Returns:
            AudioValidationResult: Validation results
        """
        errors = []
        warnings = []
        
        # Basic validation
        if audio_data is None or len(audio_data) == 0:
            errors.append("Audio data is empty or invalid")
            return AudioValidationResult(
                is_valid=False,
                duration=0.0,
                sample_rate=sample_rate,
                channels=0,
                errors=errors,
                warnings=warnings
            )
        
        # Handle multi-channel audio
        if audio_data.ndim > 1:
            channels = audio_data.shape[1] if audio_data.shape[1] < audio_data.shape[0] else audio_data.shape[0]
            if channels > 1:
                warnings.append(f"Multi-channel audio detected ({channels} channels), will convert to mono")
        else:
            channels = 1
        
        # Calculate duration
        duration = len(audio_data) / sample_rate
        
        # Duration validation (5-30 seconds as per requirements)
        if duration < self.min_duration:
            errors.append(f"Audio duration too short: {duration:.2f}s (minimum {self.min_duration}s)")
        elif duration > self.max_duration:
            errors.append(f"Audio duration too long: {duration:.2f}s (maximum {self.max_duration}s)")
        
        # Sample rate validation
        if sample_rate < 8000:
            errors.append(f"Sample rate too low: {sample_rate}Hz (minimum 8000Hz)")
        elif sample_rate != self.target_sample_rate:
            warnings.append(f"Sample rate {sample_rate}Hz will be resampled to {self.target_sample_rate}Hz")
        
        # Audio quality checks
        if np.max(np.abs(audio_data)) < 0.001:
            warnings.append("Audio signal appears very quiet")
        elif np.max(np.abs(audio_data)) > 0.99:
            warnings.append("Audio signal may be clipped")
        
        # Check for silence
        rms = np.sqrt(np.mean(audio_data**2))
        if rms < 0.01:
            warnings.append("Audio contains significant silence")
        
        is_valid = len(errors) == 0
        
        return AudioValidationResult(
            is_valid=is_valid,
            duration=duration,
            sample_rate=sample_rate,
            channels=channels,
            errors=errors,
            warnings=warnings
        )
    
    def load_audio_from_bytes(self, audio_bytes: bytes) -> Tuple[np.ndarray, int]:
        """
        Load audio from bytes data.
        
        Args:
            audio_bytes: Audio file bytes
            
        Returns:
            Tuple[np.ndarray, int]: Audio data and sample rate
        """
        try:
            # Try to load with soundfile first
            audio_data, sample_rate = sf.read(io.BytesIO(audio_bytes))
            return audio_data, sample_rate
        except Exception as e:
            logger.warning("Failed to load with soundfile, trying librosa", error=str(e))
            
            try:
                # Fallback to librosa
                audio_data, sample_rate = librosa.load(io.BytesIO(audio_bytes), sr=None)
                return audio_data, sample_rate
            except Exception as e2:
                logger.error("Failed to load audio with both soundfile and librosa", error=str(e2))
                raise AudioPreprocessingError(f"Failed to load audio: {str(e2)}")
    
    def load_audio_from_file(self, file_path: str) -> Tuple[np.ndarray, int]:
        """
        Load audio from file path.
        
        Args:
            file_path: Path to audio file
            
        Returns:
            Tuple[np.ndarray, int]: Audio data and sample rate
        """
        try:
            audio_data, sample_rate = librosa.load(file_path, sr=None)
            return audio_data, sample_rate
        except Exception as e:
            logger.error("Failed to load audio file", file_path=file_path, error=str(e))
            raise AudioPreprocessingError(f"Failed to load audio file: {str(e)}")
    
    def normalize_audio(self, audio_data: np.ndarray) -> np.ndarray:
        """
        Normalize audio signal.
        
        Args:
            audio_data: Input audio signal
            
        Returns:
            np.ndarray: Normalized audio signal
        """
        try:
            # Convert to mono if stereo
            if audio_data.ndim > 1:
                audio_data = librosa.to_mono(audio_data.T)
            
            # Remove DC offset
            audio_data = audio_data - np.mean(audio_data)
            
            # Normalize to [-1, 1] range
            max_val = np.max(np.abs(audio_data))
            if max_val > 0:
                audio_data = audio_data / max_val
            
            return audio_data
            
        except Exception as e:
            logger.error("Audio normalization failed", exc_info=e)
            raise AudioPreprocessingError(f"Audio normalization failed: {str(e)}")
    
    def remove_noise(self, audio_data: np.ndarray, sample_rate: int) -> np.ndarray:
        """
        Apply noise reduction to audio signal.
        
        Args:
            audio_data: Input audio signal
            sample_rate: Sample rate of the audio
            
        Returns:
            np.ndarray: Denoised audio signal
        """
        try:
            # Apply high-pass filter to remove low-frequency noise
            nyquist = sample_rate / 2
            low_cutoff = 80  # Hz
            high_cutoff = min(8000, nyquist * 0.95)  # Hz
            
            # Design Butterworth bandpass filter
            low = low_cutoff / nyquist
            high = high_cutoff / nyquist
            
            b, a = scipy.signal.butter(4, [low, high], btype='band')
            filtered_audio = scipy.signal.filtfilt(b, a, audio_data)
            
            # Apply spectral gating for noise reduction
            # This is a simplified version - in production, you might use more sophisticated methods
            stft = librosa.stft(filtered_audio, n_fft=self.n_fft, hop_length=self.hop_length)
            magnitude = np.abs(stft)
            
            # Estimate noise floor from quiet segments
            noise_floor = np.percentile(magnitude, 20, axis=1, keepdims=True)
            
            # Apply spectral gating
            gate_threshold = noise_floor * 2.0
            mask = magnitude > gate_threshold
            
            # Apply mask with smooth transitions
            mask = scipy.signal.medfilt(mask.astype(float), kernel_size=(1, 3))
            stft_cleaned = stft * mask
            
            # Reconstruct audio
            cleaned_audio = librosa.istft(stft_cleaned, hop_length=self.hop_length)
            
            return cleaned_audio
            
        except Exception as e:
            logger.warning("Noise removal failed, returning original audio", exc_info=e)
            return audio_data
    
    def resample_audio(self, audio_data: np.ndarray, original_sr: int) -> np.ndarray:
        """
        Resample audio to target sample rate.
        
        Args:
            audio_data: Input audio signal
            original_sr: Original sample rate
            
        Returns:
            np.ndarray: Resampled audio signal
        """
        try:
            if original_sr != self.target_sample_rate:
                audio_data = librosa.resample(
                    audio_data, 
                    orig_sr=original_sr, 
                    target_sr=self.target_sample_rate
                )
            return audio_data
            
        except Exception as e:
            logger.error("Audio resampling failed", exc_info=e)
            raise AudioPreprocessingError(f"Audio resampling failed: {str(e)}")
    
    def extract_mfcc_features(self, audio_data: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Extract MFCC features with delta and delta-delta coefficients.
        
        Args:
            audio_data: Input audio signal
            
        Returns:
            Tuple[np.ndarray, np.ndarray, np.ndarray]: MFCC, delta, delta-delta
        """
        try:
            # Extract MFCC features
            mfcc = librosa.feature.mfcc(
                y=audio_data,
                sr=self.target_sample_rate,
                n_mfcc=self.n_mfcc,
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                n_mels=self.n_mels
            )
            
            # Calculate delta (first derivative) features
            mfcc_delta = librosa.feature.delta(mfcc)
            
            # Calculate delta-delta (second derivative) features
            mfcc_delta2 = librosa.feature.delta(mfcc, order=2)
            
            return mfcc, mfcc_delta, mfcc_delta2
            
        except Exception as e:
            logger.error("MFCC extraction failed", exc_info=e)
            raise AudioPreprocessingError(f"MFCC extraction failed: {str(e)}")
    
    def extract_additional_features(self, audio_data: np.ndarray) -> Dict[str, np.ndarray]:
        """
        Extract additional audio features for comprehensive analysis.
        
        Args:
            audio_data: Input audio signal
            
        Returns:
            Dict[str, np.ndarray]: Dictionary of extracted features
        """
        try:
            features = {}
            
            # Chroma features
            features['chroma'] = librosa.feature.chroma_stft(
                y=audio_data,
                sr=self.target_sample_rate,
                n_fft=self.n_fft,
                hop_length=self.hop_length
            )
            
            # Spectral contrast
            features['spectral_contrast'] = librosa.feature.spectral_contrast(
                y=audio_data,
                sr=self.target_sample_rate,
                n_fft=self.n_fft,
                hop_length=self.hop_length
            )
            
            # Tonnetz (tonal centroid features)
            features['tonnetz'] = librosa.feature.tonnetz(
                y=audio_data,
                sr=self.target_sample_rate
            )
            
            # Zero crossing rate
            features['zero_crossing_rate'] = librosa.feature.zero_crossing_rate(
                audio_data,
                frame_length=self.frame_length,
                hop_length=self.hop_length
            )
            
            # Spectral rolloff
            features['spectral_rolloff'] = librosa.feature.spectral_rolloff(
                y=audio_data,
                sr=self.target_sample_rate,
                hop_length=self.hop_length
            )
            
            # Spectral centroid
            features['spectral_centroid'] = librosa.feature.spectral_centroid(
                y=audio_data,
                sr=self.target_sample_rate,
                hop_length=self.hop_length
            )
            
            # RMS energy
            features['rms_energy'] = librosa.feature.rms(
                y=audio_data,
                frame_length=self.frame_length,
                hop_length=self.hop_length
            )
            
            return features
            
        except Exception as e:
            logger.warning("Additional feature extraction failed", exc_info=e)
            # Return empty features if extraction fails
            return {key: np.array([]) for key in [
                'chroma', 'spectral_contrast', 'tonnetz', 'zero_crossing_rate',
                'spectral_rolloff', 'spectral_centroid', 'rms_energy'
            ]}
    
    def generate_spectrogram(self, audio_data: np.ndarray) -> np.ndarray:
        """
        Generate mel spectrogram for CNN input.
        
        Args:
            audio_data: Input audio signal
            
        Returns:
            np.ndarray: Mel spectrogram
        """
        try:
            # Generate mel spectrogram
            mel_spec = librosa.feature.melspectrogram(
                y=audio_data,
                sr=self.target_sample_rate,
                n_fft=self.n_fft,
                hop_length=self.hop_length,
                n_mels=self.n_mels,
                fmax=self.target_sample_rate // 2
            )
            
            # Convert to log scale (dB)
            mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
            
            return mel_spec_db
            
        except Exception as e:
            logger.error("Spectrogram generation failed", exc_info=e)
            raise AudioPreprocessingError(f"Spectrogram generation failed: {str(e)}")
    
    def create_spectrogram_image(self, spectrogram: np.ndarray) -> bytes:
        """
        Create PNG image of spectrogram for visualization.
        
        Args:
            spectrogram: Mel spectrogram array
            
        Returns:
            bytes: PNG image data
        """
        try:
            plt.figure(figsize=(10, 4))
            librosa.display.specshow(
                spectrogram,
                sr=self.target_sample_rate,
                hop_length=self.hop_length,
                x_axis='time',
                y_axis='mel',
                cmap='viridis'
            )
            plt.colorbar(format='%+2.0f dB')
            plt.title('Mel Spectrogram')
            plt.tight_layout()
            
            # Save to bytes
            img_buffer = io.BytesIO()
            plt.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
            img_buffer.seek(0)
            img_data = img_buffer.getvalue()
            plt.close()
            
            return img_data
            
        except Exception as e:
            logger.warning("Spectrogram image creation failed", exc_info=e)
            return b''
    
    def combine_features(self, features: AudioFeatures) -> np.ndarray:
        """
        Combine all features into a single matrix for model input.
        
        Args:
            features: Extracted audio features
            
        Returns:
            np.ndarray: Combined feature matrix
        """
        try:
            feature_list = []
            
            # Add MFCC features
            if features.mfcc.size > 0:
                feature_list.append(features.mfcc)
            if features.mfcc_delta.size > 0:
                feature_list.append(features.mfcc_delta)
            if features.mfcc_delta2.size > 0:
                feature_list.append(features.mfcc_delta2)
            
            # Add additional features
            for feature_array in [
                features.chroma, features.spectral_contrast, features.tonnetz,
                features.zero_crossing_rate, features.spectral_rolloff,
                features.spectral_centroid, features.rms_energy
            ]:
                if feature_array.size > 0:
                    feature_list.append(feature_array)
            
            if not feature_list:
                raise AudioPreprocessingError("No valid features to combine")
            
            # Concatenate all features
            combined_features = np.vstack(feature_list)
            
            return combined_features
            
        except Exception as e:
            logger.error("Feature combination failed", exc_info=e)
            raise AudioPreprocessingError(f"Feature combination failed: {str(e)}")
    
    def preprocess_audio(
        self,
        audio_data: np.ndarray,
        sample_rate: int,
        generate_image: bool = True
    ) -> PreprocessedAudio:
        """
        Complete audio preprocessing pipeline.
        
        Args:
            audio_data: Input audio signal
            sample_rate: Sample rate of the audio
            generate_image: Whether to generate spectrogram image
            
        Returns:
            PreprocessedAudio: Preprocessed audio with all features
            
        Raises:
            AudioValidationError: If audio validation fails
            AudioPreprocessingError: If preprocessing fails
        """
        try:
            original_duration = len(audio_data) / sample_rate
            
            # Validate input
            validation = self.validate_audio_input(audio_data, sample_rate)
            if not validation.is_valid:
                raise AudioValidationError(f"Audio validation failed: {', '.join(validation.errors)}")
            
            # Normalize audio
            normalized_audio = self.normalize_audio(audio_data)
            
            # Resample if necessary
            resampled_audio = self.resample_audio(normalized_audio, sample_rate)
            
            # Remove noise
            cleaned_audio = self.remove_noise(resampled_audio, self.target_sample_rate)
            
            # Extract MFCC features
            mfcc, mfcc_delta, mfcc_delta2 = self.extract_mfcc_features(cleaned_audio)
            
            # Extract additional features
            additional_features = self.extract_additional_features(cleaned_audio)
            
            # Generate spectrogram
            spectrogram = self.generate_spectrogram(cleaned_audio)
            
            # Create features object
            features = AudioFeatures(
                mfcc=mfcc,
                mfcc_delta=mfcc_delta,
                mfcc_delta2=mfcc_delta2,
                spectrogram=spectrogram,
                chroma=additional_features.get('chroma', np.array([])),
                spectral_contrast=additional_features.get('spectral_contrast', np.array([])),
                tonnetz=additional_features.get('tonnetz', np.array([])),
                zero_crossing_rate=additional_features.get('zero_crossing_rate', np.array([])),
                spectral_rolloff=additional_features.get('spectral_rolloff', np.array([])),
                spectral_centroid=additional_features.get('spectral_centroid', np.array([])),
                rms_energy=additional_features.get('rms_energy', np.array([]))
            )
            
            # Combine features for model input
            feature_matrix = self.combine_features(features)
            
            # Generate spectrogram image if requested
            spectrogram_image = None
            if generate_image:
                spectrogram_image = self.create_spectrogram_image(spectrogram)
            
            # Calculate processed duration
            processed_duration = len(cleaned_audio) / self.target_sample_rate
            
            # Create metadata
            metadata = {
                'original_sample_rate': sample_rate,
                'target_sample_rate': self.target_sample_rate,
                'original_duration': original_duration,
                'processed_duration': processed_duration,
                'n_mfcc': self.n_mfcc,
                'n_fft': self.n_fft,
                'hop_length': self.hop_length,
                'n_mels': self.n_mels,
                'feature_shape': feature_matrix.shape,
                'spectrogram_shape': spectrogram.shape,
                'validation_warnings': validation.warnings
            }
            
            result = PreprocessedAudio(
                original_duration=original_duration,
                processed_duration=processed_duration,
                sample_rate=self.target_sample_rate,
                features=features,
                feature_matrix=feature_matrix,
                spectrogram_image=spectrogram_image,
                validation=validation,
                metadata=metadata
            )
            
            logger.info(
                "Audio preprocessing completed",
                original_duration=original_duration,
                processed_duration=processed_duration,
                feature_shape=feature_matrix.shape,
                spectrogram_shape=spectrogram.shape
            )
            
            return result
            
        except AudioValidationError:
            raise
        except Exception as e:
            logger.error("Audio preprocessing failed", exc_info=e)
            raise AudioPreprocessingError(f"Audio preprocessing failed: {str(e)}")
    
    def preprocess_audio_from_bytes(
        self,
        audio_bytes: bytes,
        generate_image: bool = True
    ) -> PreprocessedAudio:
        """
        Preprocess audio from bytes data.
        
        Args:
            audio_bytes: Audio file bytes
            generate_image: Whether to generate spectrogram image
            
        Returns:
            PreprocessedAudio: Preprocessed audio with all features
        """
        try:
            # Load audio from bytes
            audio_data, sample_rate = self.load_audio_from_bytes(audio_bytes)
            
            # Process audio
            return self.preprocess_audio(audio_data, sample_rate, generate_image)
            
        except Exception as e:
            logger.error("Audio preprocessing from bytes failed", exc_info=e)
            raise AudioPreprocessingError(f"Audio preprocessing from bytes failed: {str(e)}")
    
    def preprocess_audio_from_file(
        self,
        file_path: str,
        generate_image: bool = True
    ) -> PreprocessedAudio:
        """
        Preprocess audio from file path.
        
        Args:
            file_path: Path to audio file
            generate_image: Whether to generate spectrogram image
            
        Returns:
            PreprocessedAudio: Preprocessed audio with all features
        """
        try:
            # Load audio from file
            audio_data, sample_rate = self.load_audio_from_file(file_path)
            
            # Process audio
            return self.preprocess_audio(audio_data, sample_rate, generate_image)
            
        except Exception as e:
            logger.error("Audio preprocessing from file failed", exc_info=e, file_path=file_path)
            raise AudioPreprocessingError(f"Audio preprocessing from file failed: {str(e)}")
    
    def get_preprocessing_stats(self) -> Dict[str, Any]:
        """
        Get audio preprocessing service statistics.
        
        Returns:
            Dict[str, Any]: Service statistics
        """
        return {
            'target_sample_rate': self.target_sample_rate,
            'n_mfcc': self.n_mfcc,
            'n_fft': self.n_fft,
            'hop_length': self.hop_length,
            'n_mels': self.n_mels,
            'max_duration': self.max_duration,
            'min_duration': self.min_duration,
            'frame_length': self.frame_length,
            'win_length': self.win_length
        }


# Global service instance
_audio_preprocessing_service: Optional[AudioPreprocessingService] = None


def get_audio_preprocessing_service() -> AudioPreprocessingService:
    """Get or create the global audio preprocessing service instance."""
    global _audio_preprocessing_service
    
    if _audio_preprocessing_service is None:
        _audio_preprocessing_service = AudioPreprocessingService()
    
    return _audio_preprocessing_service


def initialize_audio_preprocessing_service(
    target_sample_rate: int = 16000,
    n_mfcc: int = 13,
    max_duration: float = 30.0,
    min_duration: float = 5.0
) -> AudioPreprocessingService:
    """Initialize the audio preprocessing service with custom parameters."""
    global _audio_preprocessing_service
    _audio_preprocessing_service = AudioPreprocessingService(
        target_sample_rate=target_sample_rate,
        n_mfcc=n_mfcc,
        max_duration=max_duration,
        min_duration=min_duration
    )
    return _audio_preprocessing_service