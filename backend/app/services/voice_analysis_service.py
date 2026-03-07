"""
Voice Analysis Service for Depression Analysis CRM.

This service provides comprehensive voice analysis capabilities using the CNN-LSTM
voice model for depression detection from audio recordings. It handles audio upload,
preprocessing, model inference, and result storage with patient linkage.
"""

import uuid
import asyncio
from typing import Dict, Any, Optional, List, Tuple, Union
from dataclasses import dataclass, asdict
from datetime import datetime
import numpy as np
import torch
import io
import base64
from pathlib import Path
import structlog

from app.models.voice_model import (
    CNNLSTMVoiceModel,
    VoiceModelConfig,
    VoiceModelOutput,
    SeverityLevel,
    create_voice_model,
    load_voice_model
)
from app.services.audio_preprocessing_service import (
    AudioPreprocessingService,
    PreprocessedAudio,
    AudioValidationError,
    AudioPreprocessingError,
    get_audio_preprocessing_service
)
from app.services.model_performance_service import monitor_model_inference, get_performance_service
from app.core.config import settings
from app.core.database import get_db
try:
    from app.models.database import VoiceAnalysis, Patient, User, ModelVersion
except ImportError:
    # Database models not available yet - will be created later
    VoiceAnalysis = None
    Patient = None
    User = None
    ModelVersion = None
from sqlalchemy.orm import Session
from sqlalchemy import desc

logger = structlog.get_logger()


class VoiceAnalysisError(Exception):
    """Raised when voice analysis fails."""
    pass


class ModelLoadError(Exception):
    """Raised when model loading fails."""
    pass


@dataclass
class VoiceAnalysisRequest:
    """Request for voice analysis."""
    patient_id: str
    user_id: str
    audio_data: bytes
    audio_format: str = "wav"
    generate_spectrogram: bool = True
    store_results: bool = True


@dataclass
class VoiceAnalysisResult:
    """Result of voice analysis."""
    analysis_id: str
    patient_id: str
    user_id: str
    depression_score: float
    severity_level: str
    confidence: float
    duration_seconds: float
    model_version: str
    spectrogram_image: Optional[bytes]
    audio_features: Dict[str, Any]
    attention_weights: Optional[List[float]]
    created_at: datetime
    metadata: Dict[str, Any]


@dataclass
class VoiceAnalysisStats:
    """Statistics for voice analysis service."""
    total_analyses: int
    analyses_by_severity: Dict[str, int]
    average_confidence: float
    average_duration: float
    model_version: str
    service_uptime: float


class VoiceAnalysisService:
    """
    Comprehensive voice analysis service for depression detection.
    
    Integrates audio preprocessing, CNN-LSTM model inference, and result storage
    to provide complete voice-based depression analysis capabilities.
    """
    
    def __init__(
        self,
        model_path: Optional[str] = None,
        model_config: Optional[VoiceModelConfig] = None,
        audio_service: Optional[AudioPreprocessingService] = None,
        device: str = "auto"
    ):
        self.model_path = model_path
        self.model_config = model_config or VoiceModelConfig()
        self.audio_service = audio_service or get_audio_preprocessing_service()
        
        # Device selection
        if device == "auto":
            self.device = torch.device("cuda" if torch.cuda.is_available() and settings.USE_GPU else "cpu")
        else:
            self.device = torch.device(device)
        
        # Model and version tracking
        self.model: Optional[CNNLSTMVoiceModel] = None
        self.model_version: str = "1.0.0"
        self.model_loaded_at: Optional[datetime] = None
        
        # Service statistics
        self.service_started_at = datetime.utcnow()
        self.analysis_count = 0
        
        # Load model if path provided
        if model_path:
            self.load_model(model_path)
        else:
            self.model = create_voice_model(self.model_config)
            self.model.to(self.device)
            self.model_loaded_at = datetime.utcnow()
        
        logger.info(
            "Voice analysis service initialized",
            device=str(self.device),
            model_version=self.model_version,
            model_loaded=self.model is not None
        )
    
    def load_model(self, model_path: str) -> None:
        """
        Load a trained voice model from file.
        
        Args:
            model_path: Path to the saved model
            
        Raises:
            ModelLoadError: If model loading fails
        """
        try:
            if not Path(model_path).exists():
                raise ModelLoadError(f"Model file not found: {model_path}")
            
            self.model = load_voice_model(model_path, self.model_config)
            self.model.to(self.device)
            self.model.eval()
            
            # Extract model version from checkpoint if available
            try:
                checkpoint = torch.load(model_path, map_location='cpu')
                if 'model_info' in checkpoint and 'version' in checkpoint['model_info']:
                    self.model_version = checkpoint['model_info']['version']
                elif 'epoch' in checkpoint:
                    self.model_version = f"epoch_{checkpoint['epoch']}"
            except Exception:
                pass  # Use default version if extraction fails
            
            self.model_path = model_path
            self.model_loaded_at = datetime.utcnow()
            
            logger.info(
                "Voice model loaded successfully",
                model_path=model_path,
                model_version=self.model_version,
                device=str(self.device)
            )
            
        except Exception as e:
            logger.error("Failed to load voice model", model_path=model_path, error=str(e))
            raise ModelLoadError(f"Failed to load model: {str(e)}")
    
    def validate_request(self, request: VoiceAnalysisRequest) -> None:
        """
        Validate voice analysis request.
        
        Args:
            request: Voice analysis request
            
        Raises:
            VoiceAnalysisError: If request validation fails
        """
        if not request.audio_data:
            raise VoiceAnalysisError("Audio data is required")
        
        if len(request.audio_data) == 0:
            raise VoiceAnalysisError("Audio data is empty")
        
        if len(request.audio_data) > 50 * 1024 * 1024:  # 50MB limit
            raise VoiceAnalysisError("Audio file too large (maximum 50MB)")
        
        try:
            uuid.UUID(request.patient_id)
        except ValueError:
            raise VoiceAnalysisError("Invalid patient ID format")
        
        try:
            uuid.UUID(request.user_id)
        except ValueError:
            raise VoiceAnalysisError("Invalid user ID format")
        
        if request.audio_format not in ["wav", "mp3", "flac", "ogg", "m4a"]:
            logger.warning("Unsupported audio format", format=request.audio_format)
    
    def preprocess_audio(self, audio_data: bytes) -> PreprocessedAudio:
        """
        Preprocess audio data for model input.
        
        Args:
            audio_data: Raw audio bytes
            
        Returns:
            PreprocessedAudio: Preprocessed audio with features
            
        Raises:
            VoiceAnalysisError: If preprocessing fails
        """
        try:
            return self.audio_service.preprocess_audio_from_bytes(
                audio_data, 
                generate_image=True
            )
        except (AudioValidationError, AudioPreprocessingError) as e:
            logger.error("Audio preprocessing failed", error=str(e))
            raise VoiceAnalysisError(f"Audio preprocessing failed: {str(e)}")
        except Exception as e:
            logger.error("Unexpected error during audio preprocessing", error=str(e))
            raise VoiceAnalysisError(f"Audio preprocessing error: {str(e)}")
    
    def prepare_model_input(self, preprocessed_audio: PreprocessedAudio) -> torch.Tensor:
        """
        Prepare preprocessed audio for model input.
        
        Args:
            preprocessed_audio: Preprocessed audio features
            
        Returns:
            torch.Tensor: Model input tensor
        """
        try:
            # Use spectrogram for CNN input
            spectrogram = preprocessed_audio.features.spectrogram
            
            # Pad or truncate to match model's expected time steps
            max_time_steps = self.model_config.max_time_steps
            
            if spectrogram.shape[1] > max_time_steps:
                spectrogram = spectrogram[:, :max_time_steps]
            elif spectrogram.shape[1] < max_time_steps:
                padding = max_time_steps - spectrogram.shape[1]
                spectrogram = np.pad(spectrogram, ((0, 0), (0, padding)), mode='constant')
            
            # Convert to tensor and add batch dimension
            # Shape: (batch_size=1, channels=1, height=n_mels, width=time_steps)
            input_tensor = torch.FloatTensor(spectrogram).unsqueeze(0).unsqueeze(0)
            
            return input_tensor.to(self.device)
            
        except Exception as e:
            logger.error("Failed to prepare model input", error=str(e))
            raise VoiceAnalysisError(f"Model input preparation failed: {str(e)}")
    
    def run_inference(self, input_tensor: torch.Tensor) -> VoiceModelOutput:
        """
        Run model inference on input tensor.
        
        Args:
            input_tensor: Model input tensor
            
        Returns:
            VoiceModelOutput: Model prediction results
            
        Raises:
            VoiceAnalysisError: If inference fails
        """
        if self.model is None:
            raise VoiceAnalysisError("Model not loaded")
        
        try:
            self.model.eval()
            
            with torch.no_grad():
                results = self.model.predict(input_tensor)
                
                if not results or len(results) == 0:
                    raise VoiceAnalysisError("Model returned no results")
                
                return results[0]  # Return first result (batch_size=1)
                
        except Exception as e:
            logger.error("Model inference failed", error=str(e))
            raise VoiceAnalysisError(f"Model inference failed: {str(e)}")
    
    def store_analysis_result(
        self, 
        request: VoiceAnalysisRequest,
        model_output: VoiceModelOutput,
        preprocessed_audio: PreprocessedAudio,
        db: Session
    ) -> str:
        """
        Store analysis result in database.
        
        Args:
            request: Original analysis request
            model_output: Model prediction results
            preprocessed_audio: Preprocessed audio data
            db: Database session
            
        Returns:
            str: Analysis ID
            
        Raises:
            VoiceAnalysisError: If storage fails
        """
        try:
            analysis_id = str(uuid.uuid4())
            
            # Skip database storage if models not available
            if VoiceAnalysis is None:
                logger.warning("Database models not available, skipping storage")
                return analysis_id
            
            # Prepare audio features for storage (exclude raw audio)
            audio_features = {
                'mfcc_shape': preprocessed_audio.features.mfcc.shape,
                'spectrogram_shape': preprocessed_audio.features.spectrogram.shape,
                'duration': preprocessed_audio.processed_duration,
                'sample_rate': preprocessed_audio.sample_rate,
                'preprocessing_metadata': preprocessed_audio.metadata
            }
            
            # Store spectrogram image if available
            spectrogram_path = None
            if preprocessed_audio.spectrogram_image:
                # In production, save to object storage
                # For now, store as base64 in database
                spectrogram_path = f"spectrograms/{analysis_id}.png"
            
            # Create database record
            voice_analysis = VoiceAnalysis(
                id=analysis_id,
                patient_id=request.patient_id,
                user_id=request.user_id,
                audio_features=audio_features,
                duration_seconds=preprocessed_audio.processed_duration,
                depression_score=model_output.depression_score,
                severity_level=model_output.severity_level.value,
                confidence_score=model_output.confidence,
                model_version=self.model_version,
                spectrogram_path=spectrogram_path,
                created_at=datetime.utcnow()
            )
            
            db.add(voice_analysis)
            db.commit()
            
            logger.info(
                "Voice analysis result stored",
                analysis_id=analysis_id,
                patient_id=request.patient_id,
                depression_score=model_output.depression_score,
                severity=model_output.severity_level.value
            )
            
            return analysis_id
            
        except Exception as e:
            db.rollback()
            logger.error("Failed to store analysis result", error=str(e))
            raise VoiceAnalysisError(f"Failed to store result: {str(e)}")
    
    async def analyze_voice(
        self, 
        request: VoiceAnalysisRequest,
        db: Optional[Session] = None,
        use_cache: bool = True
    ) -> VoiceAnalysisResult:
        """
        Perform complete voice analysis with performance monitoring.
        
        Args:
            request: Voice analysis request
            db: Database session (optional)
            use_cache: Whether to use performance caching
            
        Returns:
            VoiceAnalysisResult: Complete analysis results
            
        Raises:
            VoiceAnalysisError: If analysis fails
        """
        # Define the inference function
        def inference_func(input_data):
            return self._perform_voice_inference(input_data, db)
        
        # Use performance monitoring
        result, metrics = await monitor_model_inference(
            model_type="voice",
            inference_func=inference_func,
            input_data=request,
            use_cache=use_cache,
            use_batch=False
        )
        
        # Add performance metrics to result
        if hasattr(result, 'metadata'):
            result.metadata.update({
                'inference_time_seconds': metrics.inference_time,
                'cache_hit': metrics.cache_hit,
                'gpu_memory_used_gb': metrics.gpu_memory_used,
                'cpu_usage_percent': metrics.cpu_usage
            })
        
        # Log performance metrics
        logger.info(
            "Voice analysis completed with performance monitoring",
            analysis_id=result.analysis_id,
            patient_id=result.patient_id,
            depression_score=result.depression_score,
            severity_level=result.severity_level,
            inference_time=metrics.inference_time,
            cache_hit=metrics.cache_hit,
            sla_compliant=metrics.inference_time <= 10.0
        )
        
        return result
    
    def _perform_voice_inference(
        self, 
        request: VoiceAnalysisRequest,
        db: Optional[Session] = None
    ) -> VoiceAnalysisResult:
        """
        Perform voice inference without performance monitoring (internal method).
        
        Args:
            request: Voice analysis request
            db: Database session (optional)
            
        Returns:
            VoiceAnalysisResult: Complete analysis results
            
        Raises:
            VoiceAnalysisError: If analysis fails
        """
        start_time = datetime.utcnow()
        
        try:
            # Validate request
            self.validate_request(request)
            
            # Preprocess audio
            logger.info("Starting audio preprocessing", patient_id=request.patient_id)
            preprocessed_audio = self.preprocess_audio(request.audio_data)
            
            # Prepare model input
            logger.info("Preparing model input", patient_id=request.patient_id)
            input_tensor = self.prepare_model_input(preprocessed_audio)
            
            # Run inference
            logger.info("Running model inference", patient_id=request.patient_id)
            model_output = self.run_inference(input_tensor)
            
            # Store results if requested
            analysis_id = str(uuid.uuid4())
            if request.store_results and db is not None:
                analysis_id = self.store_analysis_result(
                    request, model_output, preprocessed_audio, db
                )
            
            # Update service statistics
            self.analysis_count += 1
            
            # Create result
            result = VoiceAnalysisResult(
                analysis_id=analysis_id,
                patient_id=request.patient_id,
                user_id=request.user_id,
                depression_score=model_output.depression_score,
                severity_level=model_output.severity_level.value,
                confidence=model_output.confidence,
                duration_seconds=preprocessed_audio.processed_duration,
                model_version=self.model_version,
                spectrogram_image=preprocessed_audio.spectrogram_image,
                audio_features={
                    'mfcc_shape': preprocessed_audio.features.mfcc.shape,
                    'spectrogram_shape': preprocessed_audio.features.spectrogram.shape,
                    'sample_rate': preprocessed_audio.sample_rate
                },
                attention_weights=model_output.attention_weights.tolist() if model_output.attention_weights is not None else None,
                created_at=start_time,
                metadata={
                    'processing_time_seconds': (datetime.utcnow() - start_time).total_seconds(),
                    'model_device': str(self.device),
                    'audio_validation_warnings': preprocessed_audio.validation.warnings
                }
            )
            
            logger.info(
                "Voice analysis completed successfully",
                analysis_id=analysis_id,
                patient_id=request.patient_id,
                depression_score=model_output.depression_score,
                severity=model_output.severity_level.value,
                confidence=model_output.confidence,
                processing_time=(datetime.utcnow() - start_time).total_seconds()
            )
            
            return result
            
        except VoiceAnalysisError:
            raise
        except Exception as e:
            logger.error("Unexpected error during voice analysis", error=str(e))
            raise VoiceAnalysisError(f"Voice analysis failed: {str(e)}")
    
    def get_analysis_by_id(self, analysis_id: str, db: Session) -> Optional[VoiceAnalysisResult]:
        """
        Retrieve analysis result by ID.
        
        Args:
            analysis_id: Analysis ID
            db: Database session
            
        Returns:
            VoiceAnalysisResult: Analysis result or None if not found
        """
        try:
            if VoiceAnalysis is None:
                logger.warning("Database models not available")
                return None
                
            analysis = db.query(VoiceAnalysis).filter(
                VoiceAnalysis.id == analysis_id
            ).first()
            
            if not analysis:
                return None
            
            # Load spectrogram image if available
            spectrogram_image = None
            if analysis.spectrogram_path:
                # In production, load from object storage
                # For now, assume it's stored as base64
                pass
            
            return VoiceAnalysisResult(
                analysis_id=analysis.id,
                patient_id=analysis.patient_id,
                user_id=analysis.user_id,
                depression_score=float(analysis.depression_score),
                severity_level=analysis.severity_level,
                confidence=float(analysis.confidence_score) if analysis.confidence_score else 0.0,
                duration_seconds=float(analysis.duration_seconds),
                model_version=analysis.model_version,
                spectrogram_image=spectrogram_image,
                audio_features=analysis.audio_features,
                attention_weights=None,  # Not stored in database
                created_at=analysis.created_at,
                metadata={}
            )
            
        except Exception as e:
            logger.error("Failed to retrieve analysis", analysis_id=analysis_id, error=str(e))
            return None
    
    def get_patient_analyses(
        self, 
        patient_id: str, 
        db: Session,
        limit: int = 50,
        offset: int = 0
    ) -> List[VoiceAnalysisResult]:
        """
        Get voice analyses for a patient.
        
        Args:
            patient_id: Patient ID
            db: Database session
            limit: Maximum number of results
            offset: Offset for pagination
            
        Returns:
            List[VoiceAnalysisResult]: List of analysis results
        """
        try:
            if VoiceAnalysis is None:
                logger.warning("Database models not available")
                return []
                
            analyses = db.query(VoiceAnalysis).filter(
                VoiceAnalysis.patient_id == patient_id
            ).order_by(desc(VoiceAnalysis.created_at)).limit(limit).offset(offset).all()
            
            results = []
            for analysis in analyses:
                result = VoiceAnalysisResult(
                    analysis_id=analysis.id,
                    patient_id=analysis.patient_id,
                    user_id=analysis.user_id,
                    depression_score=float(analysis.depression_score),
                    severity_level=analysis.severity_level,
                    confidence=float(analysis.confidence_score) if analysis.confidence_score else 0.0,
                    duration_seconds=float(analysis.duration_seconds),
                    model_version=analysis.model_version,
                    spectrogram_image=None,  # Don't load images for list view
                    audio_features=analysis.audio_features,
                    attention_weights=None,
                    created_at=analysis.created_at,
                    metadata={}
                )
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error("Failed to retrieve patient analyses", patient_id=patient_id, error=str(e))
            return []
    
    def get_service_stats(self, db: Session) -> VoiceAnalysisStats:
        """
        Get voice analysis service statistics.
        
        Args:
            db: Database session
            
        Returns:
            VoiceAnalysisStats: Service statistics
        """
        try:
            # Get total analyses count
            total_analyses = db.query(VoiceAnalysis).count()
            
            # Get analyses by severity
            severity_counts = {}
            for severity in ['normal', 'mild', 'moderate', 'severe']:
                count = db.query(VoiceAnalysis).filter(
                    VoiceAnalysis.severity_level == severity
                ).count()
                severity_counts[severity] = count
            
            # Calculate average confidence
            avg_confidence_result = db.query(
                db.func.avg(VoiceAnalysis.confidence_score)
            ).scalar()
            avg_confidence = float(avg_confidence_result) if avg_confidence_result else 0.0
            
            # Calculate average duration
            avg_duration_result = db.query(
                db.func.avg(VoiceAnalysis.duration_seconds)
            ).scalar()
            avg_duration = float(avg_duration_result) if avg_duration_result else 0.0
            
            # Service uptime
            uptime = (datetime.utcnow() - self.service_started_at).total_seconds()
            
            return VoiceAnalysisStats(
                total_analyses=total_analyses,
                analyses_by_severity=severity_counts,
                average_confidence=avg_confidence,
                average_duration=avg_duration,
                model_version=self.model_version,
                service_uptime=uptime
            )
            
        except Exception as e:
            logger.error("Failed to get service stats", error=str(e))
            return VoiceAnalysisStats(
                total_analyses=0,
                analyses_by_severity={},
                average_confidence=0.0,
                average_duration=0.0,
                model_version=self.model_version,
                service_uptime=0.0
            )
    
    def get_spectrogram_image(self, analysis_id: str, db: Session) -> Optional[bytes]:
        """
        Get spectrogram image for an analysis.
        
        Args:
            analysis_id: Analysis ID
            db: Database session
            
        Returns:
            bytes: Spectrogram image data or None if not found
        """
        try:
            analysis = db.query(VoiceAnalysis).filter(
                VoiceAnalysis.id == analysis_id
            ).first()
            
            if not analysis or not analysis.spectrogram_path:
                return None
            
            # In production, load from object storage
            # For now, return None as we don't have persistent storage
            return None
            
        except Exception as e:
            logger.error("Failed to get spectrogram image", analysis_id=analysis_id, error=str(e))
            return None
    
    def health_check(self) -> Dict[str, Any]:
        """
        Perform health check of the voice analysis service.
        
        Returns:
            Dict[str, Any]: Health check results
        """
        health_status = {
            'service': 'voice_analysis',
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat(),
            'model_loaded': self.model is not None,
            'model_version': self.model_version,
            'device': str(self.device),
            'analyses_processed': self.analysis_count,
            'uptime_seconds': (datetime.utcnow() - self.service_started_at).total_seconds()
        }
        
        # Check model health
        if self.model is None:
            health_status['status'] = 'unhealthy'
            health_status['error'] = 'Model not loaded'
        else:
            try:
                # Test model with dummy input
                dummy_input = torch.randn(1, 1, self.model_config.n_mels, self.model_config.max_time_steps)
                dummy_input = dummy_input.to(self.device)
                
                with torch.no_grad():
                    self.model.eval()
                    outputs = self.model(dummy_input)
                    
                    if 'predictions' not in outputs:
                        health_status['status'] = 'unhealthy'
                        health_status['error'] = 'Model output invalid'
                    
            except Exception as e:
                health_status['status'] = 'unhealthy'
                health_status['error'] = f'Model test failed: {str(e)}'
        
        # Check audio service health
        try:
            audio_stats = self.audio_service.get_preprocessing_stats()
            health_status['audio_service'] = 'healthy'
            health_status['audio_config'] = audio_stats
        except Exception as e:
            health_status['audio_service'] = 'unhealthy'
            health_status['audio_error'] = str(e)
        
        return health_status


# Global service instance
_voice_analysis_service: Optional[VoiceAnalysisService] = None


def get_voice_analysis_service() -> VoiceAnalysisService:
    """Get or create the global voice analysis service instance."""
    global _voice_analysis_service
    
    if _voice_analysis_service is None:
        _voice_analysis_service = VoiceAnalysisService()
    
    return _voice_analysis_service


def initialize_voice_analysis_service(
    model_path: Optional[str] = None,
    model_config: Optional[VoiceModelConfig] = None,
    device: str = "auto"
) -> VoiceAnalysisService:
    """Initialize the voice analysis service with custom parameters."""
    global _voice_analysis_service
    _voice_analysis_service = VoiceAnalysisService(
        model_path=model_path,
        model_config=model_config,
        device=device
    )
    return _voice_analysis_service