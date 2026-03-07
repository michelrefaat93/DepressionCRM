"""
Text Analysis Service for Depression Analysis CRM.

This service provides comprehensive text analysis capabilities using the CNN-LSTM
model for depression detection, including score calculation, severity classification,
and feature importance visualization for clinical interpretation.
"""

import torch
import numpy as np
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import structlog

from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig, create_text_model
from app.services.text_preprocessing_service import TextPreprocessingService, PreprocessedText
from app.services.model_service import ModelService, ModelType
from app.services.model_performance_service import monitor_model_inference, get_performance_service
from app.core.config import settings

logger = structlog.get_logger()


class SeverityLevel(str, Enum):
    """Depression severity levels."""
    NORMAL = "Normal"
    MILD = "Mild"
    MODERATE = "Moderate"
    SEVERE = "Severe"


@dataclass
class FeatureImportance:
    """Feature importance data for model interpretability."""
    token_importance: List[float]
    tokens: List[str]
    attention_weights: Optional[List[List[float]]] = None
    top_features: Optional[List[Tuple[str, float]]] = None


@dataclass
class TextAnalysisResult:
    """Result of text analysis."""
    text: str
    depression_score: float
    severity_level: SeverityLevel
    severity_confidence: float
    severity_probabilities: Dict[str, float]
    feature_importance: Optional[FeatureImportance]
    model_version: str
    analysis_timestamp: datetime
    processing_time_ms: float
    metadata: Dict[str, Any]


class TextAnalysisError(Exception):
    """Raised when text analysis fails."""
    pass


class TextAnalysisService:
    """
    Comprehensive text analysis service for depression detection.
    
    Integrates CNN-LSTM model with text preprocessing to provide depression
    scoring, severity classification, and feature importance visualization.
    """
    
    def __init__(
        self,
        model_service: Optional[ModelService] = None,
        preprocessing_service: Optional[TextPreprocessingService] = None
    ):
        self.model_service = model_service or ModelService()
        self.preprocessing_service = preprocessing_service or TextPreprocessingService()
        
        # Model configuration
        self.model_config = TextModelConfig(
            vocab_size=self.preprocessing_service.vocab_size,
            max_sequence_length=self.preprocessing_service.max_sequence_length
        )
        
        # Current model
        self.current_model: Optional[TextCNNLSTM] = None
        self.current_model_version: Optional[str] = None
        self.device = torch.device('cuda' if torch.cuda.is_available() and settings.USE_GPU else 'cpu')
        
        # Severity thresholds (can be configured based on clinical validation)
        self.severity_thresholds = {
            SeverityLevel.NORMAL: (0, 25),
            SeverityLevel.MILD: (25, 50),
            SeverityLevel.MODERATE: (50, 75),
            SeverityLevel.SEVERE: (75, 100)
        }
        
        logger.info(
            "Text analysis service initialized",
            device=str(self.device),
            vocab_size=self.model_config.vocab_size,
            max_sequence_length=self.model_config.max_sequence_length
        )
    
    def load_model(self, model_path: Optional[str] = None, model_version: Optional[str] = None) -> bool:
        """
        Load CNN-LSTM model for text analysis.
        
        Args:
            model_path: Path to model file (optional)
            model_version: Specific model version to load (optional)
            
        Returns:
            bool: True if model loaded successfully
        """
        try:
            if model_path:
                # Load model from specific path
                self.current_model = torch.load(model_path, map_location=self.device)
                self.current_model_version = f"custom_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            else:
                # Try to load from model service
                models = self.model_service.list_models(model_type=ModelType.TEXT_ANALYSIS)
                
                if not models:
                    # Create default model if none exists
                    logger.info("No existing text model found, creating default model")
                    self.current_model = create_text_model(self.model_config, self.device)
                    self.current_model_version = "default_v1.0"
                else:
                    # Load the latest model or specific version
                    target_model = None
                    if model_version:
                        target_model = next((m for m in models if m.version == model_version), None)
                    else:
                        target_model = max(models, key=lambda m: m.created_at)
                    
                    if target_model:
                        model_data = self.model_service.load_model(target_model.model_id)
                        self.current_model = model_data['model']
                        self.current_model_version = target_model.version
                    else:
                        raise TextAnalysisError(f"Model version {model_version} not found")
            
            # Set model to evaluation mode
            self.current_model.eval()
            
            logger.info(
                "Text analysis model loaded successfully",
                model_version=self.current_model_version,
                device=str(self.device),
                model_params=sum(p.numel() for p in self.current_model.parameters())
            )
            
            return True
            
        except Exception as e:
            logger.error("Failed to load text analysis model", exc_info=e)
            raise TextAnalysisError(f"Failed to load model: {str(e)}")
    
    async def analyze_text(
        self,
        text: str,
        include_feature_importance: bool = True,
        return_attention: bool = True,
        use_cache: bool = True
    ) -> TextAnalysisResult:
        """
        Analyze text for depression indicators with performance monitoring.
        
        Args:
            text: Input text to analyze
            include_feature_importance: Whether to calculate feature importance
            return_attention: Whether to return attention weights
            use_cache: Whether to use performance caching
            
        Returns:
            TextAnalysisResult: Comprehensive analysis results
        """
        # Define the inference function
        def inference_func(input_data):
            return self._perform_text_inference(
                input_data, include_feature_importance, return_attention
            )
        
        # Use performance monitoring
        result, metrics = await monitor_model_inference(
            model_type="text",
            inference_func=inference_func,
            input_data=text,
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
            "Text analysis completed with performance monitoring",
            depression_score=result.depression_score,
            severity_level=result.severity_level.value,
            inference_time=metrics.inference_time,
            cache_hit=metrics.cache_hit,
            sla_compliant=metrics.inference_time <= 5.0
        )
        
        return result
    
    def _perform_text_inference(
        self,
        text: str,
        include_feature_importance: bool = True,
        return_attention: bool = True
    ) -> TextAnalysisResult:
        """
        Perform text inference without performance monitoring (internal method).
        
        Args:
            text: Input text to analyze
            include_feature_importance: Whether to calculate feature importance
            return_attention: Whether to return attention weights
            
        Returns:
            TextAnalysisResult: Comprehensive analysis results
        """
        start_time = datetime.now()
        
        try:
            # Validate model is loaded
            if self.current_model is None:
                if not self.load_model():
                    raise TextAnalysisError("No model available for analysis")
            
            # Validate and preprocess text
            validation_result = self.preprocessing_service.validate_text_input(text)
            if not validation_result.is_valid:
                raise TextAnalysisError(f"Text validation failed: {', '.join(validation_result.errors)}")
            
            # Preprocess text
            preprocessed = self.preprocessing_service.preprocess_text(text)
            
            # Convert to tensor
            input_tensor = torch.tensor([preprocessed.padded_sequence], dtype=torch.long, device=self.device)
            
            # Create attention mask (1 for real tokens, 0 for padding)
            attention_mask = torch.ones_like(input_tensor, dtype=torch.float, device=self.device)
            pad_token_id = self.preprocessing_service.vocabulary.get(self.preprocessing_service.PAD_TOKEN, 0)
            attention_mask[input_tensor == pad_token_id] = 0
            
            # Run inference
            with torch.no_grad():
                outputs = self.current_model.forward(
                    input_tensor,
                    attention_mask=attention_mask,
                    return_attention=return_attention
                )
            
            # Extract results
            depression_score = float(outputs['depression_score'][0])
            severity_probs = outputs['severity_probs'][0]
            severity_class = torch.argmax(severity_probs).item()
            severity_confidence = float(torch.max(severity_probs))
            
            # Map severity class to label
            severity_labels = [SeverityLevel.NORMAL, SeverityLevel.MILD, SeverityLevel.MODERATE, SeverityLevel.SEVERE]
            severity_level = severity_labels[severity_class]
            
            # Create severity probabilities dict
            severity_probabilities = {
                label.value: float(prob) 
                for label, prob in zip(severity_labels, severity_probs)
            }
            
            # Calculate feature importance if requested
            feature_importance = None
            if include_feature_importance:
                feature_importance = self._calculate_feature_importance(
                    input_tensor, 
                    preprocessed.filtered_tokens,
                    return_attention and 'attention_weights' in outputs
                )
            
            # Calculate processing time
            processing_time = (datetime.now() - start_time).total_seconds() * 1000
            
            # Create result
            result = TextAnalysisResult(
                text=text,
                depression_score=depression_score,
                severity_level=severity_level,
                severity_confidence=severity_confidence,
                severity_probabilities=severity_probabilities,
                feature_importance=feature_importance,
                model_version=self.current_model_version or "unknown",
                analysis_timestamp=datetime.now(),
                processing_time_ms=processing_time,
                metadata={
                    'word_count': preprocessed.word_count,
                    'token_count': len(preprocessed.filtered_tokens),
                    'sequence_length': len(preprocessed.padded_sequence),
                    'device': str(self.device),
                    'model_config': self.model_config.to_dict()
                }
            )
            
            logger.info(
                "Text analysis completed",
                depression_score=depression_score,
                severity_level=severity_level.value,
                processing_time_ms=processing_time,
                word_count=preprocessed.word_count
            )
            
            return result
            
        except Exception as e:
            logger.error("Text analysis failed", exc_info=e, text_length=len(text))
            raise TextAnalysisError(f"Analysis failed: {str(e)}")
    
    def _calculate_feature_importance(
        self,
        input_tensor: torch.Tensor,
        tokens: List[str],
        include_attention: bool = False
    ) -> FeatureImportance:
        """
        Calculate feature importance for model interpretability.
        
        Args:
            input_tensor: Model input tensor
            tokens: List of tokens corresponding to input
            include_attention: Whether to include attention weights
            
        Returns:
            FeatureImportance: Feature importance data
        """
        try:
            # Get feature importance from model
            importance_data = self.current_model.get_feature_importance(input_tensor)
            
            # Extract token importance (average over batch dimension)
            token_importance = importance_data['token_importance'][0].cpu().numpy()
            
            # Truncate to actual token length
            actual_length = min(len(tokens), len(token_importance))
            token_importance = token_importance[:actual_length].tolist()
            tokens = tokens[:actual_length]
            
            # Get top features
            token_importance_pairs = list(zip(tokens, token_importance))
            top_features = sorted(token_importance_pairs, key=lambda x: x[1], reverse=True)[:10]
            
            # Extract attention weights if available
            attention_weights = None
            if include_attention and importance_data.get('attention_weights') is not None:
                attention_weights = importance_data['attention_weights'][0].cpu().numpy().tolist()
            
            return FeatureImportance(
                token_importance=token_importance,
                tokens=tokens,
                attention_weights=attention_weights,
                top_features=top_features
            )
            
        except Exception as e:
            logger.warning("Failed to calculate feature importance", exc_info=e)
            return FeatureImportance(
                token_importance=[0.0] * len(tokens),
                tokens=tokens,
                attention_weights=None,
                top_features=[]
            )
    
    def batch_analyze_texts(
        self,
        texts: List[str],
        include_feature_importance: bool = False
    ) -> List[TextAnalysisResult]:
        """
        Analyze multiple texts in batch for efficiency.
        
        Args:
            texts: List of texts to analyze
            include_feature_importance: Whether to calculate feature importance
            
        Returns:
            List[TextAnalysisResult]: Analysis results for each text
        """
        results = []
        
        for i, text in enumerate(texts):
            try:
                result = self.analyze_text(
                    text,
                    include_feature_importance=include_feature_importance,
                    return_attention=False  # Skip attention for batch processing
                )
                results.append(result)
                
            except Exception as e:
                logger.error(f"Failed to analyze text {i}", exc_info=e)
                # Create error result
                error_result = TextAnalysisResult(
                    text=text,
                    depression_score=0.0,
                    severity_level=SeverityLevel.NORMAL,
                    severity_confidence=0.0,
                    severity_probabilities={level.value: 0.0 for level in SeverityLevel},
                    feature_importance=None,
                    model_version=self.current_model_version or "unknown",
                    analysis_timestamp=datetime.now(),
                    processing_time_ms=0.0,
                    metadata={'error': str(e)}
                )
                results.append(error_result)
        
        return results
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about the current model.
        
        Returns:
            Dict[str, Any]: Model information
        """
        if self.current_model is None:
            return {'status': 'no_model_loaded'}
        
        model_info = self.current_model.get_model_info()
        model_info.update({
            'version': self.current_model_version,
            'device': str(self.device),
            'severity_thresholds': {level.value: thresholds for level, thresholds in self.severity_thresholds.items()},
            'preprocessing_config': {
                'vocab_size': self.preprocessing_service.vocab_size,
                'max_sequence_length': self.preprocessing_service.max_sequence_length
            }
        })
        
        return model_info
    
    def update_severity_thresholds(self, thresholds: Dict[str, Tuple[float, float]]) -> None:
        """
        Update severity classification thresholds.
        
        Args:
            thresholds: New threshold values for each severity level
        """
        try:
            # Validate thresholds
            for level_name, (min_val, max_val) in thresholds.items():
                if not (0 <= min_val < max_val <= 100):
                    raise ValueError(f"Invalid threshold for {level_name}: ({min_val}, {max_val})")
                
                # Convert string to enum
                level = SeverityLevel(level_name)
                self.severity_thresholds[level] = (min_val, max_val)
            
            logger.info("Severity thresholds updated", thresholds=thresholds)
            
        except Exception as e:
            logger.error("Failed to update severity thresholds", exc_info=e)
            raise TextAnalysisError(f"Failed to update thresholds: {str(e)}")


# Global service instance
_text_analysis_service: Optional[TextAnalysisService] = None


def get_text_analysis_service() -> TextAnalysisService:
    """Get or create the global text analysis service instance."""
    global _text_analysis_service
    
    if _text_analysis_service is None:
        _text_analysis_service = TextAnalysisService()
    
    return _text_analysis_service