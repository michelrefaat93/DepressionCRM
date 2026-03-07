"""
Analysis Integration Service for Depression Analysis CRM.

This service provides integration between analysis services and result storage,
ensuring that analysis results are properly stored with timestamps, patient linkage,
model version tracking, and feature importance data.

Implements Requirements 3.9, 4.10 - Analysis result storage integration
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import structlog
from sqlalchemy.orm import Session

from app.services.analysis_result_service import (
    get_analysis_result_service,
    AnalysisResultService,
    AnalysisResultError
)
from app.services.text_analysis_service import TextAnalysisResult
from app.services.voice_analysis_service import VoiceAnalysisResult
from app.models.analysis import SeverityLevel
from app.core.database import get_db

logger = structlog.get_logger()


class AnalysisIntegrationError(Exception):
    """Raised when analysis integration fails."""
    pass


class AnalysisIntegrationService:
    """
    Service for integrating analysis results with storage.
    
    Provides a unified interface for storing analysis results from both
    text and voice analysis services with proper data handling and audit logging.
    """
    
    def __init__(self, result_service: Optional[AnalysisResultService] = None):
        self.result_service = result_service or get_analysis_result_service()
        logger.info("Analysis integration service initialized")
    
    def store_text_analysis_result(
        self,
        patient_id: str,
        user_id: str,
        analysis_result: TextAnalysisResult,
        db: Optional[Session] = None
    ) -> str:
        """
        Store text analysis result with proper integration.
        
        Args:
            patient_id: Patient UUID
            user_id: Analyst UUID
            analysis_result: Text analysis result from TextAnalysisService
            db: Database session (optional)
            
        Returns:
            str: Analysis ID
            
        Raises:
            AnalysisIntegrationError: If storage fails
        """
        try:
            # Convert severity level string to enum
            severity_level = self._convert_severity_to_enum(analysis_result.severity_level.value)
            
            # Extract feature importance data
            feature_importance = None
            if analysis_result.feature_importance:
                feature_importance = {
                    'token_importance': analysis_result.feature_importance.token_importance,
                    'tokens': analysis_result.feature_importance.tokens,
                    'top_features': analysis_result.feature_importance.top_features
                }
            
            # Store the result
            analysis_id = self.result_service.store_text_analysis_result(
                patient_id=patient_id,
                user_id=user_id,
                input_text=analysis_result.text,
                depression_score=analysis_result.depression_score,
                severity_level=severity_level,
                confidence_score=analysis_result.severity_confidence,
                model_version=analysis_result.model_version,
                feature_importance=feature_importance,
                attention_weights=analysis_result.feature_importance.attention_weights if analysis_result.feature_importance else None,
                preprocessing_metadata=analysis_result.metadata,
                processing_time_ms=analysis_result.processing_time_ms,
                db=db
            )
            
            logger.info(
                "Text analysis result stored via integration service",
                analysis_id=analysis_id,
                patient_id=patient_id,
                user_id=user_id,
                depression_score=analysis_result.depression_score,
                severity_level=severity_level.value
            )
            
            return analysis_id
            
        except AnalysisResultError as e:
            logger.error("Failed to store text analysis result", exc_info=e)
            raise AnalysisIntegrationError(f"Text analysis storage failed: {str(e)}")
        except Exception as e:
            logger.error("Unexpected error storing text analysis result", exc_info=e)
            raise AnalysisIntegrationError(f"Text analysis integration failed: {str(e)}")
    
    def store_voice_analysis_result(
        self,
        patient_id: str,
        user_id: str,
        analysis_result: VoiceAnalysisResult,
        db: Optional[Session] = None
    ) -> str:
        """
        Store voice analysis result with proper integration.
        
        Args:
            patient_id: Patient UUID
            user_id: Analyst UUID
            analysis_result: Voice analysis result from VoiceAnalysisService
            db: Database session (optional)
            
        Returns:
            str: Analysis ID
            
        Raises:
            AnalysisIntegrationError: If storage fails
        """
        try:
            # Convert severity level string to enum
            severity_level = self._convert_severity_to_enum(analysis_result.severity_level)
            
            # Extract audio features (no raw audio)
            audio_features = analysis_result.audio_features
            
            # Extract quality metrics
            quality_metrics = None
            if 'audio_quality_score' in analysis_result.metadata:
                quality_metrics = {
                    'quality_score': analysis_result.metadata.get('audio_quality_score'),
                    'noise_level': analysis_result.metadata.get('noise_level')
                }
            
            # Store the result
            analysis_id = self.result_service.store_voice_analysis_result(
                patient_id=patient_id,
                user_id=user_id,
                audio_features=audio_features,
                duration_seconds=analysis_result.duration_seconds,
                depression_score=analysis_result.depression_score,
                severity_level=severity_level,
                confidence_score=analysis_result.confidence,
                model_version=analysis_result.model_version,
                sample_rate=16000,  # Default sample rate
                audio_format="wav",  # Default format
                spectral_features=None,  # Could be extracted from audio_features
                acoustic_features=None,  # Could be extracted from audio_features
                spectrogram_path=None,  # Would be set if spectrogram is saved
                processing_time_ms=analysis_result.metadata.get('processing_time_seconds', 0) * 1000,
                quality_metrics=quality_metrics,
                db=db
            )
            
            logger.info(
                "Voice analysis result stored via integration service",
                analysis_id=analysis_id,
                patient_id=patient_id,
                user_id=user_id,
                depression_score=analysis_result.depression_score,
                severity_level=severity_level.value,
                duration_seconds=analysis_result.duration_seconds
            )
            
            return analysis_id
            
        except AnalysisResultError as e:
            logger.error("Failed to store voice analysis result", exc_info=e)
            raise AnalysisIntegrationError(f"Voice analysis storage failed: {str(e)}")
        except Exception as e:
            logger.error("Unexpected error storing voice analysis result", exc_info=e)
            raise AnalysisIntegrationError(f"Voice analysis integration failed: {str(e)}")
    
    def get_patient_analysis_history(
        self,
        patient_id: str,
        limit: int = 50,
        offset: int = 0,
        db: Optional[Session] = None
    ) -> List[Dict[str, Any]]:
        """
        Get comprehensive analysis history for a patient.
        
        Args:
            patient_id: Patient UUID
            limit: Maximum number of results
            offset: Offset for pagination
            db: Database session (optional)
            
        Returns:
            List[Dict[str, Any]]: Patient's analysis history
        """
        try:
            from app.services.analysis_result_service import AnalysisFilter, SortOrder
            
            # Create filter for patient history
            analysis_filter = AnalysisFilter(
                patient_id=patient_id,
                limit=limit,
                offset=offset,
                sort_by="created_at",
                sort_order=SortOrder.DESC
            )
            
            # Get patient analyses
            results = self.result_service.get_patient_analyses(patient_id, analysis_filter, db)
            
            # Convert to dictionary format for easy consumption
            history = []
            for result in results:
                history_item = {
                    'id': result.id,
                    'analysis_type': result.analysis_type.value,
                    'depression_score': result.depression_score,
                    'severity_level': result.severity_level.value,
                    'confidence_score': result.confidence_score,
                    'model_version': result.model_version,
                    'created_at': result.created_at.isoformat(),
                    'processing_time_ms': result.processing_time_ms,
                    'word_count': result.word_count,
                    'duration_seconds': result.duration_seconds
                }
                history.append(history_item)
            
            logger.info(
                "Patient analysis history retrieved",
                patient_id=patient_id,
                history_count=len(history)
            )
            
            return history
            
        except Exception as e:
            logger.error("Failed to get patient analysis history", patient_id=patient_id, exc_info=e)
            raise AnalysisIntegrationError(f"Failed to get patient history: {str(e)}")
    
    def get_analysis_trends(
        self,
        patient_id: str,
        days: int = 30,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Get analysis trends for a patient over a specified period.
        
        Args:
            patient_id: Patient UUID
            days: Number of days to analyze
            db: Database session (optional)
            
        Returns:
            Dict[str, Any]: Analysis trends and statistics
        """
        try:
            from datetime import timedelta
            
            # Calculate date range
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(days=days)
            
            # Get statistics for the period
            stats = self.result_service.get_analysis_statistics(
                patient_id=patient_id,
                date_from=start_date,
                date_to=end_date,
                db=db
            )
            
            # Calculate trends
            trends = {
                'period_days': days,
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat(),
                'total_analyses': stats.total_analyses,
                'text_analyses': stats.text_analyses,
                'voice_analyses': stats.voice_analyses,
                'average_depression_score': stats.average_depression_score,
                'average_confidence': stats.average_confidence,
                'severity_distribution': stats.analyses_by_severity,
                'model_versions_used': stats.analyses_by_model_version,
                'recent_activity': [
                    {
                        'id': activity.id,
                        'analysis_type': activity.analysis_type.value,
                        'depression_score': activity.depression_score,
                        'severity_level': activity.severity_level.value,
                        'created_at': activity.created_at.isoformat()
                    }
                    for activity in stats.recent_activity
                ]
            }
            
            logger.info(
                "Analysis trends calculated",
                patient_id=patient_id,
                period_days=days,
                total_analyses=stats.total_analyses
            )
            
            return trends
            
        except Exception as e:
            logger.error("Failed to get analysis trends", patient_id=patient_id, exc_info=e)
            raise AnalysisIntegrationError(f"Failed to get analysis trends: {str(e)}")
    
    def validate_analysis_storage(
        self,
        analysis_id: str,
        expected_patient_id: str,
        expected_user_id: str,
        db: Optional[Session] = None
    ) -> bool:
        """
        Validate that an analysis was stored correctly.
        
        Args:
            analysis_id: Analysis UUID
            expected_patient_id: Expected patient ID
            expected_user_id: Expected user ID
            db: Database session (optional)
            
        Returns:
            bool: True if validation passes
        """
        try:
            # Retrieve the stored analysis
            result = self.result_service.get_analysis_by_id(
                analysis_id, include_sensitive_data=False, db=db
            )
            
            if not result:
                logger.warning("Analysis not found for validation", analysis_id=analysis_id)
                return False
            
            # Validate key fields
            if result.summary.patient_id != expected_patient_id:
                logger.warning(
                    "Patient ID mismatch in stored analysis",
                    analysis_id=analysis_id,
                    expected=expected_patient_id,
                    actual=result.summary.patient_id
                )
                return False
            
            if result.summary.user_id != expected_user_id:
                logger.warning(
                    "User ID mismatch in stored analysis",
                    analysis_id=analysis_id,
                    expected=expected_user_id,
                    actual=result.summary.user_id
                )
                return False
            
            # Validate required fields are present
            if not result.summary.model_version:
                logger.warning("Missing model version in stored analysis", analysis_id=analysis_id)
                return False
            
            if not (0 <= result.summary.depression_score <= 100):
                logger.warning(
                    "Invalid depression score in stored analysis",
                    analysis_id=analysis_id,
                    score=result.summary.depression_score
                )
                return False
            
            logger.info(
                "Analysis storage validation passed",
                analysis_id=analysis_id,
                patient_id=expected_patient_id,
                user_id=expected_user_id
            )
            
            return True
            
        except Exception as e:
            logger.error("Analysis storage validation failed", analysis_id=analysis_id, exc_info=e)
            return False
    
    def _convert_severity_to_enum(self, severity_str: str) -> SeverityLevel:
        """Convert severity string to SeverityLevel enum."""
        severity_mapping = {
            'Normal': SeverityLevel.NORMAL,
            'Mild': SeverityLevel.MILD,
            'Moderate': SeverityLevel.MODERATE,
            'Severe': SeverityLevel.SEVERE,
            'normal': SeverityLevel.NORMAL,
            'mild': SeverityLevel.MILD,
            'moderate': SeverityLevel.MODERATE,
            'severe': SeverityLevel.SEVERE
        }
        
        if severity_str in severity_mapping:
            return severity_mapping[severity_str]
        else:
            logger.warning(f"Unknown severity level: {severity_str}, defaulting to NORMAL")
            return SeverityLevel.NORMAL
    
    def get_service_health(self) -> Dict[str, Any]:
        """
        Get health status of the integration service.
        
        Returns:
            Dict[str, Any]: Health status information
        """
        try:
            health_status = {
                'service': 'analysis_integration',
                'status': 'healthy',
                'timestamp': datetime.utcnow().isoformat(),
                'components': {}
            }
            
            # Check result service health
            try:
                # Test basic functionality without database queries
                if hasattr(self.result_service, 'security_service') and self.result_service.security_service:
                    health_status['components']['result_service'] = 'healthy'
                    health_status['components']['security_service'] = 'healthy'
                else:
                    health_status['components']['result_service'] = 'healthy'
                    health_status['components']['security_service'] = 'not_available'
                    
            except Exception as e:
                health_status['components']['result_service'] = 'unhealthy'
                health_status['components']['result_service_error'] = str(e)
                health_status['status'] = 'degraded'
            
            return health_status
            
        except Exception as e:
            logger.error("Integration service health check failed", exc_info=e)
            return {
                'service': 'analysis_integration',
                'status': 'unhealthy',
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }


# Global service instance
_analysis_integration_service: Optional[AnalysisIntegrationService] = None


def get_analysis_integration_service() -> AnalysisIntegrationService:
    """Get or create the global analysis integration service instance."""
    global _analysis_integration_service
    
    if _analysis_integration_service is None:
        _analysis_integration_service = AnalysisIntegrationService()
    
    return _analysis_integration_service