"""
Analysis Result Storage Service for Depression Analysis CRM.

This service provides comprehensive management of analysis results from both
text and voice analyses, including storage, retrieval, patient linkage,
model version tracking, and feature importance data management.

Implements Requirements 3.9, 4.10 - Analysis result storage
"""

import uuid
from typing import Dict, Any, Optional, List, Union, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from enum import Enum
import structlog
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, asc, and_, or_, func, text
from sqlalchemy.exc import SQLAlchemyError

from app.models.analysis import TextAnalysis, VoiceAnalysis, SeverityLevel
from app.models.patient import Patient
from app.models.user import User
from app.models.audit import ModelVersion
from app.core.database import get_db, TransactionManager, get_transaction
from app.core.security import security_manager
from app.core.config import settings

logger = structlog.get_logger()


class AnalysisType(str, Enum):
    """Types of analysis."""
    TEXT = "text"
    VOICE = "voice"
    ALL = "all"


class SortOrder(str, Enum):
    """Sort order options."""
    ASC = "asc"
    DESC = "desc"


class AnalysisResultError(Exception):
    """Raised when analysis result operations fail."""
    pass


@dataclass
class AnalysisFilter:
    """Filter criteria for analysis queries."""
    patient_id: Optional[str] = None
    user_id: Optional[str] = None
    analysis_type: AnalysisType = AnalysisType.ALL
    severity_levels: Optional[List[SeverityLevel]] = None
    model_versions: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    min_score: Optional[float] = None
    max_score: Optional[float] = None
    min_confidence: Optional[float] = None
    limit: int = 50
    offset: int = 0
    sort_by: str = "created_at"
    sort_order: SortOrder = SortOrder.DESC


@dataclass
class AnalysisResultSummary:
    """Summary of an analysis result."""
    id: str
    patient_id: str
    user_id: str
    analysis_type: AnalysisType
    depression_score: float
    severity_level: SeverityLevel
    confidence_score: Optional[float]
    model_version: str
    created_at: datetime
    processing_time_ms: Optional[float]
    
    # Type-specific fields
    word_count: Optional[int] = None  # Text analysis
    duration_seconds: Optional[float] = None  # Voice analysis


@dataclass
class AnalysisResultDetail:
    """Detailed analysis result with all data."""
    summary: AnalysisResultSummary
    input_data: Optional[str]  # Encrypted text or audio metadata
    feature_importance: Optional[Dict[str, Any]]
    attention_weights: Optional[List[float]]
    preprocessing_metadata: Optional[Dict[str, Any]]
    quality_metrics: Optional[Dict[str, Any]]
    patient_info: Optional[Dict[str, str]]
    analyst_info: Optional[Dict[str, str]]


@dataclass
class AnalysisStatistics:
    """Statistics for analysis results."""
    total_analyses: int
    text_analyses: int
    voice_analyses: int
    analyses_by_severity: Dict[str, int]
    analyses_by_model_version: Dict[str, int]
    average_depression_score: float
    average_confidence: float
    date_range: Tuple[Optional[datetime], Optional[datetime]]
    most_active_analysts: List[Dict[str, Any]]
    recent_activity: List[AnalysisResultSummary]


class AnalysisResultService:
    """
    Comprehensive service for managing analysis results.
    
    Provides storage, retrieval, querying, and statistical analysis
    of both text and voice analysis results with proper encryption,
    audit logging, and patient linkage.
    """
    
    def __init__(self, security_service=None):
        self.security_service = security_service or security_manager
        logger.info("Analysis result service initialized")
    
    def store_text_analysis_result(
        self,
        patient_id: str,
        user_id: str,
        input_text: str,
        depression_score: float,
        severity_level: SeverityLevel,
        confidence_score: Optional[float],
        model_version: str,
        feature_importance: Optional[Dict[str, Any]] = None,
        attention_weights: Optional[List[float]] = None,
        preprocessing_metadata: Optional[Dict[str, Any]] = None,
        processing_time_ms: Optional[float] = None,
        db: Optional[Session] = None
    ) -> str:
        """
        Store text analysis result with proper encryption and audit logging.
        
        Args:
            patient_id: Patient UUID
            user_id: Analyst UUID
            input_text: Original text input
            depression_score: Depression score (0-100)
            severity_level: Severity classification
            confidence_score: Model confidence
            model_version: Model version used
            feature_importance: Feature importance data
            attention_weights: Attention weights from model
            preprocessing_metadata: Text preprocessing metadata
            processing_time_ms: Processing time in milliseconds
            db: Database session (optional)
            
        Returns:
            str: Analysis ID
            
        Raises:
            AnalysisResultError: If storage fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            with get_transaction(db) as tx:
                # Validate inputs
                self._validate_analysis_inputs(
                    patient_id, user_id, depression_score, severity_level, model_version
                )
                
                # Encrypt sensitive data
                encrypted_text = self.security_service.encrypt_data(input_text)
                encrypted_word_count = self.security_service.encrypt_data(str(len(input_text.split())))
                
                # Encrypt feature importance if provided
                encrypted_feature_importance = None
                if feature_importance:
                    encrypted_feature_importance = self.security_service.encrypt_data(
                        str(feature_importance)
                    )
                
                # Encrypt attention weights if provided
                encrypted_attention_weights = None
                if attention_weights:
                    encrypted_attention_weights = self.security_service.encrypt_data(
                        str(attention_weights)
                    )
                
                # Create analysis record
                analysis = TextAnalysis(
                    patient_id=patient_id,
                    user_id=user_id,
                    input_text=encrypted_text,
                    word_count=encrypted_word_count,
                    depression_score=depression_score,
                    severity_level=severity_level,
                    confidence_score=confidence_score,
                    model_version=model_version,
                    feature_importance=encrypted_feature_importance,
                    attention_weights=encrypted_attention_weights,
                    preprocessing_steps=preprocessing_metadata,
                    inference_time_ms=processing_time_ms,
                    language_detected="en"  # Default to English
                )
                
                db.add(analysis)
                tx.commit()
                
                analysis_id = str(analysis.id)
                
                # Log audit event
                self._log_analysis_storage(
                    analysis_id, patient_id, user_id, AnalysisType.TEXT, db
                )
                
                logger.info(
                    "Text analysis result stored successfully",
                    analysis_id=analysis_id,
                    patient_id=patient_id,
                    user_id=user_id,
                    depression_score=depression_score,
                    severity_level=severity_level.value,
                    model_version=model_version
                )
                
                return analysis_id
                
        except Exception as e:
            logger.error("Failed to store text analysis result", exc_info=e)
            raise AnalysisResultError(f"Failed to store text analysis: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def store_voice_analysis_result(
        self,
        patient_id: str,
        user_id: str,
        audio_features: Dict[str, Any],
        duration_seconds: float,
        depression_score: float,
        severity_level: SeverityLevel,
        confidence_score: Optional[float],
        model_version: str,
        sample_rate: int = 16000,
        audio_format: str = "wav",
        spectral_features: Optional[Dict[str, Any]] = None,
        acoustic_features: Optional[Dict[str, Any]] = None,
        spectrogram_path: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        quality_metrics: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None
    ) -> str:
        """
        Store voice analysis result with proper encryption and audit logging.
        
        Args:
            patient_id: Patient UUID
            user_id: Analyst UUID
            audio_features: MFCC and other audio features (no raw audio)
            duration_seconds: Audio duration
            depression_score: Depression score (0-100)
            severity_level: Severity classification
            confidence_score: Model confidence
            model_version: Model version used
            sample_rate: Audio sample rate
            audio_format: Audio format
            spectral_features: Spectral analysis features
            acoustic_features: Acoustic analysis features
            spectrogram_path: Path to spectrogram visualization
            processing_time_ms: Processing time in milliseconds
            quality_metrics: Audio quality metrics
            db: Database session (optional)
            
        Returns:
            str: Analysis ID
            
        Raises:
            AnalysisResultError: If storage fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            with get_transaction(db) as tx:
                # Validate inputs
                self._validate_analysis_inputs(
                    patient_id, user_id, depression_score, severity_level, model_version
                )
                
                # Encrypt sensitive audio data
                encrypted_audio_features = self.security_service.encrypt_data(str(audio_features))
                encrypted_sample_rate = self.security_service.encrypt_data(str(sample_rate))
                
                # Encrypt MFCC features separately for better organization
                encrypted_mfcc_features = self.security_service.encrypt_data(
                    str(audio_features.get('mfcc', []))
                )
                
                # Encrypt spectral features if provided
                encrypted_spectral_features = None
                if spectral_features:
                    encrypted_spectral_features = self.security_service.encrypt_data(
                        str(spectral_features)
                    )
                
                # Encrypt acoustic analysis features
                encrypted_fundamental_frequency = None
                encrypted_pause_patterns = None
                if acoustic_features:
                    if 'fundamental_frequency' in acoustic_features:
                        encrypted_fundamental_frequency = self.security_service.encrypt_data(
                            str(acoustic_features['fundamental_frequency'])
                        )
                    if 'pause_patterns' in acoustic_features:
                        encrypted_pause_patterns = self.security_service.encrypt_data(
                            str(acoustic_features['pause_patterns'])
                        )
                
                # Create analysis record
                analysis = VoiceAnalysis(
                    patient_id=patient_id,
                    user_id=user_id,
                    audio_features=encrypted_audio_features,
                    mfcc_features=encrypted_mfcc_features,
                    spectral_features=encrypted_spectral_features,
                    duration_seconds=duration_seconds,
                    sample_rate=encrypted_sample_rate,
                    audio_format=audio_format,
                    depression_score=depression_score,
                    severity_level=severity_level,
                    confidence_score=confidence_score,
                    model_version=model_version,
                    fundamental_frequency=encrypted_fundamental_frequency,
                    pause_patterns=encrypted_pause_patterns,
                    spectrogram_path=spectrogram_path,
                    inference_time_ms=processing_time_ms,
                    audio_quality_score=quality_metrics.get('quality_score') if quality_metrics else None,
                    noise_level=quality_metrics.get('noise_level') if quality_metrics else None
                )
                
                db.add(analysis)
                tx.commit()
                
                analysis_id = str(analysis.id)
                
                # Log audit event
                self._log_analysis_storage(
                    analysis_id, patient_id, user_id, AnalysisType.VOICE, db
                )
                
                logger.info(
                    "Voice analysis result stored successfully",
                    analysis_id=analysis_id,
                    patient_id=patient_id,
                    user_id=user_id,
                    depression_score=depression_score,
                    severity_level=severity_level.value,
                    duration_seconds=duration_seconds,
                    model_version=model_version
                )
                
                return analysis_id
                
        except Exception as e:
            logger.error("Failed to store voice analysis result", exc_info=e)
            raise AnalysisResultError(f"Failed to store voice analysis: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def get_analysis_by_id(
        self,
        analysis_id: str,
        analysis_type: Optional[AnalysisType] = None,
        include_sensitive_data: bool = False,
        db: Optional[Session] = None
    ) -> Optional[AnalysisResultDetail]:
        """
        Retrieve analysis result by ID with optional decryption.
        
        Args:
            analysis_id: Analysis UUID
            analysis_type: Type of analysis (optional, will auto-detect)
            include_sensitive_data: Whether to decrypt sensitive data
            db: Database session (optional)
            
        Returns:
            AnalysisResultDetail: Detailed analysis result or None if not found
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Try to find in both tables if type not specified
            text_analysis = None
            voice_analysis = None
            
            if analysis_type in (AnalysisType.TEXT, None):
                text_analysis = db.query(TextAnalysis).options(
                    joinedload(TextAnalysis.patient),
                    joinedload(TextAnalysis.analyst)
                ).filter(TextAnalysis.id == analysis_id).first()
            
            if analysis_type in (AnalysisType.VOICE, None) and not text_analysis:
                voice_analysis = db.query(VoiceAnalysis).options(
                    joinedload(VoiceAnalysis.patient),
                    joinedload(VoiceAnalysis.analyst)
                ).filter(VoiceAnalysis.id == analysis_id).first()
            
            # Process the found analysis
            if text_analysis:
                return self._convert_text_analysis_to_detail(
                    text_analysis, include_sensitive_data
                )
            elif voice_analysis:
                return self._convert_voice_analysis_to_detail(
                    voice_analysis, include_sensitive_data
                )
            else:
                return None
                
        except Exception as e:
            logger.error("Failed to retrieve analysis by ID", analysis_id=analysis_id, exc_info=e)
            return None
        finally:
            if not use_external_db:
                db.close()
    
    def get_patient_analyses(
        self,
        patient_id: str,
        analysis_filter: Optional[AnalysisFilter] = None,
        db: Optional[Session] = None
    ) -> List[AnalysisResultSummary]:
        """
        Get all analyses for a specific patient with filtering and pagination.
        
        Args:
            patient_id: Patient UUID
            analysis_filter: Filter criteria
            db: Database session (optional)
            
        Returns:
            List[AnalysisResultSummary]: List of analysis summaries
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            if analysis_filter is None:
                analysis_filter = AnalysisFilter(patient_id=patient_id)
            else:
                analysis_filter.patient_id = patient_id
            
            return self._query_analyses(analysis_filter, db)
            
        except Exception as e:
            logger.error("Failed to retrieve patient analyses", patient_id=patient_id, exc_info=e)
            return []
        finally:
            if not use_external_db:
                db.close()
    
    def query_analyses(
        self,
        analysis_filter: AnalysisFilter,
        db: Optional[Session] = None
    ) -> List[AnalysisResultSummary]:
        """
        Query analyses with comprehensive filtering options.
        
        Args:
            analysis_filter: Filter criteria
            db: Database session (optional)
            
        Returns:
            List[AnalysisResultSummary]: Filtered analysis results
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            return self._query_analyses(analysis_filter, db)
        except Exception as e:
            logger.error("Failed to query analyses", exc_info=e)
            return []
        finally:
            if not use_external_db:
                db.close()
    
    def get_analysis_statistics(
        self,
        patient_id: Optional[str] = None,
        user_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        db: Optional[Session] = None
    ) -> AnalysisStatistics:
        """
        Get comprehensive statistics for analysis results.
        
        Args:
            patient_id: Filter by patient (optional)
            user_id: Filter by analyst (optional)
            date_from: Start date filter (optional)
            date_to: End date filter (optional)
            db: Database session (optional)
            
        Returns:
            AnalysisStatistics: Comprehensive statistics
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Build base filters
            text_filters = []
            voice_filters = []
            
            if patient_id:
                text_filters.append(TextAnalysis.patient_id == patient_id)
                voice_filters.append(VoiceAnalysis.patient_id == patient_id)
            
            if user_id:
                text_filters.append(TextAnalysis.user_id == user_id)
                voice_filters.append(VoiceAnalysis.user_id == user_id)
            
            if date_from:
                text_filters.append(TextAnalysis.created_at >= date_from)
                voice_filters.append(VoiceAnalysis.created_at >= date_from)
            
            if date_to:
                text_filters.append(TextAnalysis.created_at <= date_to)
                voice_filters.append(VoiceAnalysis.created_at <= date_to)
            
            # Get counts
            text_query = db.query(TextAnalysis)
            voice_query = db.query(VoiceAnalysis)
            
            if text_filters:
                text_query = text_query.filter(and_(*text_filters))
            if voice_filters:
                voice_query = voice_query.filter(and_(*voice_filters))
            
            text_count = text_query.count()
            voice_count = voice_query.count()
            total_count = text_count + voice_count
            
            # Get severity distribution
            severity_counts = {}
            for severity in SeverityLevel:
                text_sev_count = text_query.filter(TextAnalysis.severity_level == severity).count()
                voice_sev_count = voice_query.filter(VoiceAnalysis.severity_level == severity).count()
                severity_counts[severity.value] = text_sev_count + voice_sev_count
            
            # Get model version distribution
            model_versions = {}
            
            # Text model versions
            text_versions = db.query(
                TextAnalysis.model_version,
                func.count(TextAnalysis.id)
            ).filter(and_(*text_filters) if text_filters else text("1=1")).group_by(
                TextAnalysis.model_version
            ).all()
            
            for version, count in text_versions:
                model_versions[f"text_{version}"] = count
            
            # Voice model versions
            voice_versions = db.query(
                VoiceAnalysis.model_version,
                func.count(VoiceAnalysis.id)
            ).filter(and_(*voice_filters) if voice_filters else text("1=1")).group_by(
                VoiceAnalysis.model_version
            ).all()
            
            for version, count in voice_versions:
                model_versions[f"voice_{version}"] = count
            
            # Calculate averages
            text_avg_score = db.query(func.avg(TextAnalysis.depression_score)).filter(
                and_(*text_filters) if text_filters else text("1=1")
            ).scalar() or 0.0
            
            voice_avg_score = db.query(func.avg(VoiceAnalysis.depression_score)).filter(
                and_(*voice_filters) if voice_filters else text("1=1")
            ).scalar() or 0.0
            
            # Weighted average
            if total_count > 0:
                avg_depression_score = (
                    (text_avg_score * text_count + voice_avg_score * voice_count) / total_count
                )
            else:
                avg_depression_score = 0.0
            
            # Average confidence
            text_avg_conf = db.query(func.avg(TextAnalysis.confidence_score)).filter(
                and_(*text_filters) if text_filters else text("1=1")
            ).scalar() or 0.0
            
            voice_avg_conf = db.query(func.avg(VoiceAnalysis.confidence_score)).filter(
                and_(*voice_filters) if voice_filters else text("1=1")
            ).scalar() or 0.0
            
            if total_count > 0:
                avg_confidence = (
                    (text_avg_conf * text_count + voice_avg_conf * voice_count) / total_count
                )
            else:
                avg_confidence = 0.0
            
            # Date range
            text_date_range = db.query(
                func.min(TextAnalysis.created_at),
                func.max(TextAnalysis.created_at)
            ).filter(and_(*text_filters) if text_filters else text("1=1")).first()
            
            voice_date_range = db.query(
                func.min(VoiceAnalysis.created_at),
                func.max(VoiceAnalysis.created_at)
            ).filter(and_(*voice_filters) if voice_filters else text("1=1")).first()
            
            min_date = None
            max_date = None
            
            if text_date_range[0] and voice_date_range[0]:
                min_date = min(text_date_range[0], voice_date_range[0])
            elif text_date_range[0]:
                min_date = text_date_range[0]
            elif voice_date_range[0]:
                min_date = voice_date_range[0]
            
            if text_date_range[1] and voice_date_range[1]:
                max_date = max(text_date_range[1], voice_date_range[1])
            elif text_date_range[1]:
                max_date = text_date_range[1]
            elif voice_date_range[1]:
                max_date = voice_date_range[1]
            
            # Most active analysts
            text_analysts = db.query(
                TextAnalysis.user_id,
                func.count(TextAnalysis.id).label('count')
            ).filter(and_(*text_filters) if text_filters else text("1=1")).group_by(
                TextAnalysis.user_id
            ).subquery()
            
            voice_analysts = db.query(
                VoiceAnalysis.user_id,
                func.count(VoiceAnalysis.id).label('count')
            ).filter(and_(*voice_filters) if voice_filters else text("1=1")).group_by(
                VoiceAnalysis.user_id
            ).subquery()
            
            # Combine analyst counts (simplified for now)
            most_active_analysts = []
            
            # Recent activity (last 10 analyses)
            recent_filter = AnalysisFilter(
                patient_id=patient_id,
                user_id=user_id,
                date_from=date_from,
                date_to=date_to,
                limit=10,
                offset=0,
                sort_by="created_at",
                sort_order=SortOrder.DESC
            )
            recent_activity = self._query_analyses(recent_filter, db)
            
            return AnalysisStatistics(
                total_analyses=total_count,
                text_analyses=text_count,
                voice_analyses=voice_count,
                analyses_by_severity=severity_counts,
                analyses_by_model_version=model_versions,
                average_depression_score=float(avg_depression_score),
                average_confidence=float(avg_confidence),
                date_range=(min_date, max_date),
                most_active_analysts=most_active_analysts,
                recent_activity=recent_activity
            )
            
        except Exception as e:
            logger.error("Failed to get analysis statistics", exc_info=e)
            return AnalysisStatistics(
                total_analyses=0,
                text_analyses=0,
                voice_analyses=0,
                analyses_by_severity={},
                analyses_by_model_version={},
                average_depression_score=0.0,
                average_confidence=0.0,
                date_range=(None, None),
                most_active_analysts=[],
                recent_activity=[]
            )
        finally:
            if not use_external_db:
                db.close()
    
    def delete_analysis(
        self,
        analysis_id: str,
        analysis_type: Optional[AnalysisType] = None,
        user_id: str = None,
        db: Optional[Session] = None
    ) -> bool:
        """
        Delete an analysis result with proper audit logging.
        
        Args:
            analysis_id: Analysis UUID
            analysis_type: Type of analysis (optional, will auto-detect)
            user_id: User performing deletion (for audit)
            db: Database session (optional)
            
        Returns:
            bool: True if deleted successfully
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            with get_transaction(db) as tx:
                deleted = False
                
                # Try to delete from text analyses
                if analysis_type in (AnalysisType.TEXT, None):
                    text_analysis = db.query(TextAnalysis).filter(
                        TextAnalysis.id == analysis_id
                    ).first()
                    
                    if text_analysis:
                        db.delete(text_analysis)
                        deleted = True
                        analysis_type = AnalysisType.TEXT
                
                # Try to delete from voice analyses if not found in text
                if not deleted and analysis_type in (AnalysisType.VOICE, None):
                    voice_analysis = db.query(VoiceAnalysis).filter(
                        VoiceAnalysis.id == analysis_id
                    ).first()
                    
                    if voice_analysis:
                        db.delete(voice_analysis)
                        deleted = True
                        analysis_type = AnalysisType.VOICE
                
                if deleted:
                    tx.commit()
                    
                    # Log audit event
                    if user_id:
                        self._log_analysis_deletion(analysis_id, user_id, analysis_type, db)
                    
                    logger.info(
                        "Analysis result deleted",
                        analysis_id=analysis_id,
                        analysis_type=analysis_type.value if analysis_type else "unknown",
                        deleted_by=user_id
                    )
                
                return deleted
                
        except Exception as e:
            logger.error("Failed to delete analysis", analysis_id=analysis_id, exc_info=e)
            return False
        finally:
            if not use_external_db:
                db.close()
    
    def _validate_analysis_inputs(
        self,
        patient_id: str,
        user_id: str,
        depression_score: float,
        severity_level: SeverityLevel,
        model_version: str
    ) -> None:
        """Validate analysis input parameters."""
        try:
            uuid.UUID(patient_id)
        except ValueError:
            raise AnalysisResultError("Invalid patient ID format")
        
        try:
            uuid.UUID(user_id)
        except ValueError:
            raise AnalysisResultError("Invalid user ID format")
        
        if not (0 <= depression_score <= 100):
            raise AnalysisResultError("Depression score must be between 0 and 100")
        
        if not isinstance(severity_level, SeverityLevel):
            raise AnalysisResultError("Invalid severity level")
        
        if not model_version or len(model_version.strip()) == 0:
            raise AnalysisResultError("Model version is required")
    
    def _query_analyses(
        self,
        analysis_filter: AnalysisFilter,
        db: Session
    ) -> List[AnalysisResultSummary]:
        """Internal method to query analyses with filters."""
        results = []
        
        # Query text analyses
        if analysis_filter.analysis_type in (AnalysisType.TEXT, AnalysisType.ALL):
            text_query = db.query(TextAnalysis)
            
            # Apply filters
            if analysis_filter.patient_id:
                text_query = text_query.filter(TextAnalysis.patient_id == analysis_filter.patient_id)
            
            if analysis_filter.user_id:
                text_query = text_query.filter(TextAnalysis.user_id == analysis_filter.user_id)
            
            if analysis_filter.severity_levels:
                text_query = text_query.filter(TextAnalysis.severity_level.in_(analysis_filter.severity_levels))
            
            if analysis_filter.model_versions:
                text_query = text_query.filter(TextAnalysis.model_version.in_(analysis_filter.model_versions))
            
            if analysis_filter.date_from:
                text_query = text_query.filter(TextAnalysis.created_at >= analysis_filter.date_from)
            
            if analysis_filter.date_to:
                text_query = text_query.filter(TextAnalysis.created_at <= analysis_filter.date_to)
            
            if analysis_filter.min_score is not None:
                text_query = text_query.filter(TextAnalysis.depression_score >= analysis_filter.min_score)
            
            if analysis_filter.max_score is not None:
                text_query = text_query.filter(TextAnalysis.depression_score <= analysis_filter.max_score)
            
            if analysis_filter.min_confidence is not None:
                text_query = text_query.filter(TextAnalysis.confidence_score >= analysis_filter.min_confidence)
            
            # Apply sorting
            if analysis_filter.sort_by == "created_at":
                if analysis_filter.sort_order == SortOrder.DESC:
                    text_query = text_query.order_by(desc(TextAnalysis.created_at))
                else:
                    text_query = text_query.order_by(asc(TextAnalysis.created_at))
            elif analysis_filter.sort_by == "depression_score":
                if analysis_filter.sort_order == SortOrder.DESC:
                    text_query = text_query.order_by(desc(TextAnalysis.depression_score))
                else:
                    text_query = text_query.order_by(asc(TextAnalysis.depression_score))
            
            # Apply pagination
            text_analyses = text_query.limit(analysis_filter.limit).offset(analysis_filter.offset).all()
            
            # Convert to summaries
            for analysis in text_analyses:
                # Decrypt word count if needed
                word_count = None
                if analysis.word_count:
                    try:
                        word_count = int(self.security_service.decrypt_data(analysis.word_count))
                    except Exception:
                        word_count = None
                
                summary = AnalysisResultSummary(
                    id=str(analysis.id),
                    patient_id=str(analysis.patient_id),
                    user_id=str(analysis.user_id),
                    analysis_type=AnalysisType.TEXT,
                    depression_score=float(analysis.depression_score),
                    severity_level=analysis.severity_level,
                    confidence_score=float(analysis.confidence_score) if analysis.confidence_score else None,
                    model_version=analysis.model_version,
                    created_at=analysis.created_at,
                    processing_time_ms=float(analysis.inference_time_ms) if analysis.inference_time_ms else None,
                    word_count=word_count
                )
                results.append(summary)
        
        # Query voice analyses
        if analysis_filter.analysis_type in (AnalysisType.VOICE, AnalysisType.ALL):
            voice_query = db.query(VoiceAnalysis)
            
            # Apply filters (similar to text)
            if analysis_filter.patient_id:
                voice_query = voice_query.filter(VoiceAnalysis.patient_id == analysis_filter.patient_id)
            
            if analysis_filter.user_id:
                voice_query = voice_query.filter(VoiceAnalysis.user_id == analysis_filter.user_id)
            
            if analysis_filter.severity_levels:
                voice_query = voice_query.filter(VoiceAnalysis.severity_level.in_(analysis_filter.severity_levels))
            
            if analysis_filter.model_versions:
                voice_query = voice_query.filter(VoiceAnalysis.model_version.in_(analysis_filter.model_versions))
            
            if analysis_filter.date_from:
                voice_query = voice_query.filter(VoiceAnalysis.created_at >= analysis_filter.date_from)
            
            if analysis_filter.date_to:
                voice_query = voice_query.filter(VoiceAnalysis.created_at <= analysis_filter.date_to)
            
            if analysis_filter.min_score is not None:
                voice_query = voice_query.filter(VoiceAnalysis.depression_score >= analysis_filter.min_score)
            
            if analysis_filter.max_score is not None:
                voice_query = voice_query.filter(VoiceAnalysis.depression_score <= analysis_filter.max_score)
            
            if analysis_filter.min_confidence is not None:
                voice_query = voice_query.filter(VoiceAnalysis.confidence_score >= analysis_filter.min_confidence)
            
            # Apply sorting
            if analysis_filter.sort_by == "created_at":
                if analysis_filter.sort_order == SortOrder.DESC:
                    voice_query = voice_query.order_by(desc(VoiceAnalysis.created_at))
                else:
                    voice_query = voice_query.order_by(asc(VoiceAnalysis.created_at))
            elif analysis_filter.sort_by == "depression_score":
                if analysis_filter.sort_order == SortOrder.DESC:
                    voice_query = voice_query.order_by(desc(VoiceAnalysis.depression_score))
                else:
                    voice_query = voice_query.order_by(asc(VoiceAnalysis.depression_score))
            
            # Apply pagination (adjust for combined results)
            remaining_limit = analysis_filter.limit - len(results)
            if remaining_limit > 0:
                voice_analyses = voice_query.limit(remaining_limit).offset(analysis_filter.offset).all()
                
                # Convert to summaries
                for analysis in voice_analyses:
                    summary = AnalysisResultSummary(
                        id=str(analysis.id),
                        patient_id=str(analysis.patient_id),
                        user_id=str(analysis.user_id),
                        analysis_type=AnalysisType.VOICE,
                        depression_score=float(analysis.depression_score),
                        severity_level=analysis.severity_level,
                        confidence_score=float(analysis.confidence_score) if analysis.confidence_score else None,
                        model_version=analysis.model_version,
                        created_at=analysis.created_at,
                        processing_time_ms=float(analysis.inference_time_ms) if analysis.inference_time_ms else None,
                        duration_seconds=float(analysis.duration_seconds)
                    )
                    results.append(summary)
        
        # Sort combined results if needed
        if analysis_filter.analysis_type == AnalysisType.ALL and len(results) > 1:
            if analysis_filter.sort_by == "created_at":
                results.sort(
                    key=lambda x: x.created_at,
                    reverse=(analysis_filter.sort_order == SortOrder.DESC)
                )
            elif analysis_filter.sort_by == "depression_score":
                results.sort(
                    key=lambda x: x.depression_score,
                    reverse=(analysis_filter.sort_order == SortOrder.DESC)
                )
        
        return results
    
    def _convert_text_analysis_to_detail(
        self,
        analysis: TextAnalysis,
        include_sensitive_data: bool
    ) -> AnalysisResultDetail:
        """Convert TextAnalysis model to AnalysisResultDetail."""
        # Decrypt word count
        word_count = None
        if analysis.word_count:
            try:
                word_count = int(self.security_service.decrypt_data(analysis.word_count))
            except Exception:
                word_count = None
        
        # Create summary
        summary = AnalysisResultSummary(
            id=str(analysis.id),
            patient_id=str(analysis.patient_id),
            user_id=str(analysis.user_id),
            analysis_type=AnalysisType.TEXT,
            depression_score=float(analysis.depression_score),
            severity_level=analysis.severity_level,
            confidence_score=float(analysis.confidence_score) if analysis.confidence_score else None,
            model_version=analysis.model_version,
            created_at=analysis.created_at,
            processing_time_ms=float(analysis.inference_time_ms) if analysis.inference_time_ms else None,
            word_count=word_count
        )
        
        # Decrypt sensitive data if requested
        input_data = None
        feature_importance = None
        attention_weights = None
        
        if include_sensitive_data:
            try:
                if analysis.input_text:
                    input_data = self.security_service.decrypt_data(analysis.input_text)
                
                if analysis.feature_importance:
                    feature_importance_str = self.security_service.decrypt_data(analysis.feature_importance)
                    feature_importance = eval(feature_importance_str)  # Note: In production, use json.loads
                
                if analysis.attention_weights:
                    attention_weights_str = self.security_service.decrypt_data(analysis.attention_weights)
                    attention_weights = eval(attention_weights_str)  # Note: In production, use json.loads
                    
            except Exception as e:
                logger.warning("Failed to decrypt sensitive data", analysis_id=str(analysis.id), error=str(e))
        
        # Get patient and analyst info
        patient_info = None
        analyst_info = None
        
        if hasattr(analysis, 'patient') and analysis.patient:
            patient_info = {
                'id': str(analysis.patient.id),
                'full_name': '[ENCRYPTED]'  # Don't decrypt in this context
            }
        
        if hasattr(analysis, 'analyst') and analysis.analyst:
            analyst_info = {
                'id': str(analysis.analyst.id),
                'email': analysis.analyst.email,
                'role': analysis.analyst.role.value if hasattr(analysis.analyst.role, 'value') else str(analysis.analyst.role)
            }
        
        return AnalysisResultDetail(
            summary=summary,
            input_data=input_data,
            feature_importance=feature_importance,
            attention_weights=attention_weights,
            preprocessing_metadata=analysis.preprocessing_steps,
            quality_metrics={
                'text_quality_score': float(analysis.text_quality_score) if analysis.text_quality_score else None,
                'language_detected': analysis.language_detected
            },
            patient_info=patient_info,
            analyst_info=analyst_info
        )
    
    def _convert_voice_analysis_to_detail(
        self,
        analysis: VoiceAnalysis,
        include_sensitive_data: bool
    ) -> AnalysisResultDetail:
        """Convert VoiceAnalysis model to AnalysisResultDetail."""
        # Create summary
        summary = AnalysisResultSummary(
            id=str(analysis.id),
            patient_id=str(analysis.patient_id),
            user_id=str(analysis.user_id),
            analysis_type=AnalysisType.VOICE,
            depression_score=float(analysis.depression_score),
            severity_level=analysis.severity_level,
            confidence_score=float(analysis.confidence_score) if analysis.confidence_score else None,
            model_version=analysis.model_version,
            created_at=analysis.created_at,
            processing_time_ms=float(analysis.inference_time_ms) if analysis.inference_time_ms else None,
            duration_seconds=float(analysis.duration_seconds)
        )
        
        # Decrypt sensitive data if requested
        input_data = None
        feature_importance = None
        
        if include_sensitive_data:
            try:
                if analysis.audio_features:
                    audio_features_str = self.security_service.decrypt_data(analysis.audio_features)
                    input_data = f"Audio features: {audio_features_str[:100]}..."  # Truncated for display
                
                if analysis.mfcc_features:
                    mfcc_str = self.security_service.decrypt_data(analysis.mfcc_features)
                    feature_importance = {'mfcc_features': mfcc_str[:100] + '...'}  # Truncated
                    
            except Exception as e:
                logger.warning("Failed to decrypt sensitive data", analysis_id=str(analysis.id), error=str(e))
        
        # Get patient and analyst info
        patient_info = None
        analyst_info = None
        
        if hasattr(analysis, 'patient') and analysis.patient:
            patient_info = {
                'id': str(analysis.patient.id),
                'full_name': '[ENCRYPTED]'  # Don't decrypt in this context
            }
        
        if hasattr(analysis, 'analyst') and analysis.analyst:
            analyst_info = {
                'id': str(analysis.analyst.id),
                'email': analysis.analyst.email,
                'role': analysis.analyst.role.value if hasattr(analysis.analyst.role, 'value') else str(analysis.analyst.role)
            }
        
        return AnalysisResultDetail(
            summary=summary,
            input_data=input_data,
            feature_importance=feature_importance,
            attention_weights=None,  # Voice attention weights not stored separately
            preprocessing_metadata=analysis.preprocessing_steps,
            quality_metrics={
                'audio_quality_score': float(analysis.audio_quality_score) if analysis.audio_quality_score else None,
                'noise_level': float(analysis.noise_level) if analysis.noise_level else None,
                'sample_rate': self.security_service.decrypt_data(analysis.sample_rate) if analysis.sample_rate else None
            },
            patient_info=patient_info,
            analyst_info=analyst_info
        )
    
    def _log_analysis_storage(
        self,
        analysis_id: str,
        patient_id: str,
        user_id: str,
        analysis_type: AnalysisType,
        db: Session
    ) -> None:
        """Log analysis storage event for audit."""
        try:
            from app.services.audit_service import get_audit_service
            audit_service = get_audit_service()
            
            audit_service.log_event(
                user_id=user_id,
                action="analysis_stored",
                resource_type=f"{analysis_type.value}_analysis",
                resource_id=analysis_id,
                details={
                    'patient_id': patient_id,
                    'analysis_type': analysis_type.value
                },
                db=db
            )
        except Exception as e:
            logger.warning("Failed to log analysis storage audit event", error=str(e))
    
    def _log_analysis_deletion(
        self,
        analysis_id: str,
        user_id: str,
        analysis_type: AnalysisType,
        db: Session
    ) -> None:
        """Log analysis deletion event for audit."""
        try:
            from app.services.audit_service import get_audit_service
            audit_service = get_audit_service()
            
            audit_service.log_event(
                user_id=user_id,
                action="analysis_deleted",
                resource_type=f"{analysis_type.value}_analysis",
                resource_id=analysis_id,
                details={
                    'analysis_type': analysis_type.value
                },
                db=db
            )
        except Exception as e:
            logger.warning("Failed to log analysis deletion audit event", error=str(e))


# Global service instance
_analysis_result_service: Optional[AnalysisResultService] = None


def get_analysis_result_service() -> AnalysisResultService:
    """Get or create the global analysis result service instance."""
    global _analysis_result_service
    
    if _analysis_result_service is None:
        _analysis_result_service = AnalysisResultService()
    
    return _analysis_result_service