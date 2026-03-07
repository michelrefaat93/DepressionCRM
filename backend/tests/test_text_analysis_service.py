"""
Comprehensive tests for TextAnalysisService.

This module tests the text analysis service functionality including
depression scoring, severity classification, feature importance,
and integration with the CNN-LSTM model.
"""

import pytest
import torch
import numpy as np
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
from typing import Dict, Any, List

from app.services.text_analysis_service import (
    TextAnalysisService,
    TextAnalysisResult,
    SeverityLevel,
    FeatureImportance,
    TextAnalysisError,
    get_text_analysis_service
)
from app.services.text_preprocessing_service import TextPreprocessingService, PreprocessedText, TextValidationResult
from app.services.model_service import ModelService
from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig


class TestTextAnalysisService:
    """Test cases for TextAnalysisService."""
    
    @pytest.fixture
    def mock_preprocessing_service(self):
        """Create mock preprocessing service."""
        service = Mock(spec=TextPreprocessingService)
        service.vocab_size = 20000
        service.max_sequence_length = 150
        service.PAD_TOKEN = "<PAD>"
        service.vocabulary = {"<PAD>": 0, "hello": 1, "world": 2, "sad": 3, "happy": 4}
        
        # Mock validation result
        validation_result = TextValidationResult(
            is_valid=True,
            word_count=25,
            char_count=120,
            errors=[],
            warnings=[]
        )
        service.validate_text_input.return_value = validation_result
        
        # Mock preprocessed text
        preprocessed = PreprocessedText(
            original_text="I feel sad and depressed today",
            cleaned_text="feel sad depressed today",
            tokens=["feel", "sad", "depressed", "today"],
            lemmatized_tokens=["feel", "sad", "depress", "today"],
            filtered_tokens=["feel", "sad", "depressed", "today"],
            padded_sequence=[1, 3, 5, 6] + [0] * 146,  # Padded to 150
            word_count=4,
            vocabulary_indices={"feel": 1, "sad": 3, "depressed": 5, "today": 6},
            metadata={"processing_time": 0.1}
        )
        service.preprocess_text.return_value = preprocessed
        
        return service
    
    @pytest.fixture
    def mock_model_service(self):
        """Create mock model service."""
        service = Mock(spec=ModelService)
        service.list_models.return_value = []
        return service
    
    @pytest.fixture
    def mock_model(self):
        """Create mock CNN-LSTM model."""
        model = Mock(spec=TextCNNLSTM)
        model.eval.return_value = None
        
        # Mock parameters method to avoid iteration error
        mock_param = Mock()
        mock_param.numel.return_value = 1000
        model.parameters.return_value = [mock_param, mock_param, mock_param]  # 3 parameters
        
        # Mock model outputs
        outputs = {
            'depression_score': torch.tensor([65.5]),
            'severity_probs': torch.tensor([[0.1, 0.2, 0.6, 0.1]]),  # Moderate severity
            'attention_weights': torch.randn(1, 4, 4)  # Mock attention weights
        }
        model.forward.return_value = outputs
        
        # Mock feature importance
        importance_data = {
            'token_importance': torch.tensor([[0.8, 0.9, 0.7, 0.3]]),
            'attention_weights': torch.randn(1, 4, 4)
        }
        model.get_feature_importance.return_value = importance_data
        
        # Mock model info
        model.get_model_info.return_value = {
            'architecture': 'CNN-LSTM',
            'parameters': 1000000,
            'embedding_dim': 300,
            'hidden_dim': 128
        }
        
        return model
    
    @pytest.fixture
    def text_analysis_service(self, mock_preprocessing_service, mock_model_service):
        """Create TextAnalysisService instance with mocked dependencies."""
        service = TextAnalysisService(
            model_service=mock_model_service,
            preprocessing_service=mock_preprocessing_service
        )
        return service
    
    def test_initialization(self, text_analysis_service, mock_preprocessing_service):
        """Test service initialization."""
        assert text_analysis_service.preprocessing_service == mock_preprocessing_service
        assert text_analysis_service.model_config.vocab_size == 20000
        assert text_analysis_service.model_config.max_sequence_length == 150
        assert text_analysis_service.current_model is None
        assert text_analysis_service.current_model_version is None
        
        # Check severity thresholds
        expected_thresholds = {
            SeverityLevel.NORMAL: (0, 25),
            SeverityLevel.MILD: (25, 50),
            SeverityLevel.MODERATE: (50, 75),
            SeverityLevel.SEVERE: (75, 100)
        }
        assert text_analysis_service.severity_thresholds == expected_thresholds
    
    @patch('app.services.text_analysis_service.create_text_model')
    def test_load_model_default(self, mock_create_model, text_analysis_service, mock_model):
        """Test loading default model when none exists."""
        mock_create_model.return_value = mock_model
        
        result = text_analysis_service.load_model()
        
        assert result is True
        assert text_analysis_service.current_model == mock_model
        assert text_analysis_service.current_model_version == "default_v1.0"
        mock_model.eval.assert_called_once()
        mock_create_model.assert_called_once()
    
    @patch('torch.load')
    def test_load_model_from_path(self, mock_torch_load, text_analysis_service, mock_model):
        """Test loading model from specific path."""
        mock_torch_load.return_value = mock_model
        
        result = text_analysis_service.load_model(model_path="/path/to/model.pth")
        
        assert result is True
        assert text_analysis_service.current_model == mock_model
        assert "custom_" in text_analysis_service.current_model_version
        mock_model.eval.assert_called_once()
        mock_torch_load.assert_called_once()
    
    def test_load_model_failure(self, text_analysis_service):
        """Test model loading failure."""
        text_analysis_service.model_service.list_models.side_effect = Exception("Model loading failed")
        
        with pytest.raises(TextAnalysisError, match="Failed to load model"):
            text_analysis_service.load_model()
    
    def test_analyze_text_success(self, text_analysis_service, mock_model):
        """Test successful text analysis."""
        # Set up model
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        result = text_analysis_service.analyze_text(
            text="I feel sad and depressed today",
            include_feature_importance=True,
            return_attention=True
        )
        
        # Verify result structure
        assert isinstance(result, TextAnalysisResult)
        assert result.text == "I feel sad and depressed today"
        assert result.depression_score == 65.5
        assert result.severity_level == SeverityLevel.MODERATE
        assert result.severity_confidence > 0
        assert result.model_version == "test_v1.0"
        assert result.feature_importance is not None
        assert result.processing_time_ms > 0
        
        # Verify severity probabilities
        assert len(result.severity_probabilities) == 4
        assert all(0 <= prob <= 1 for prob in result.severity_probabilities.values())
        
        # Verify feature importance
        assert len(result.feature_importance.tokens) == 4
        assert len(result.feature_importance.token_importance) == 4
        assert result.feature_importance.top_features is not None
        
        # Verify model was called correctly
        mock_model.forward.assert_called_once()
        mock_model.get_feature_importance.assert_called_once()
    
    def test_analyze_text_without_feature_importance(self, text_analysis_service, mock_model):
        """Test text analysis without feature importance."""
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        result = text_analysis_service.analyze_text(
            text="I feel sad and depressed today",
            include_feature_importance=False,
            return_attention=False
        )
        
        assert result.feature_importance is None
        mock_model.forward.assert_called_once()
        mock_model.get_feature_importance.assert_not_called()
    
    def test_analyze_text_no_model_loaded(self, text_analysis_service):
        """Test text analysis when no model is loaded."""
        with patch.object(text_analysis_service, 'load_model', return_value=False):
            with pytest.raises(TextAnalysisError, match="No model available for analysis"):
                text_analysis_service.analyze_text("Test text")
    
    def test_analyze_text_validation_failure(self, text_analysis_service, mock_model):
        """Test text analysis with validation failure."""
        text_analysis_service.current_model = mock_model
        
        # Mock validation failure
        validation_result = TextValidationResult(
            is_valid=False,
            word_count=5,
            char_count=20,
            errors=["Text too short"],
            warnings=[]
        )
        text_analysis_service.preprocessing_service.validate_text_input.return_value = validation_result
        
        with pytest.raises(TextAnalysisError, match="Text validation failed"):
            text_analysis_service.analyze_text("Short")
    
    def test_analyze_text_model_inference_failure(self, text_analysis_service, mock_model):
        """Test text analysis with model inference failure."""
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        # Mock model failure
        mock_model.forward.side_effect = Exception("Model inference failed")
        
        with pytest.raises(TextAnalysisError, match="Analysis failed"):
            text_analysis_service.analyze_text("I feel sad and depressed today")
    
    def test_calculate_feature_importance_success(self, text_analysis_service, mock_model):
        """Test feature importance calculation."""
        text_analysis_service.current_model = mock_model
        
        input_tensor = torch.tensor([[1, 3, 5, 6]])
        tokens = ["feel", "sad", "depressed", "today"]
        
        result = text_analysis_service._calculate_feature_importance(
            input_tensor, tokens, include_attention=True
        )
        
        assert isinstance(result, FeatureImportance)
        assert len(result.tokens) == 4
        assert len(result.token_importance) == 4
        assert result.top_features is not None
        assert len(result.top_features) <= 10
        assert result.attention_weights is not None
    
    def test_calculate_feature_importance_failure(self, text_analysis_service, mock_model):
        """Test feature importance calculation with model failure."""
        text_analysis_service.current_model = mock_model
        mock_model.get_feature_importance.side_effect = Exception("Feature importance failed")
        
        input_tensor = torch.tensor([[1, 3, 5, 6]])
        tokens = ["feel", "sad", "depressed", "today"]
        
        result = text_analysis_service._calculate_feature_importance(
            input_tensor, tokens, include_attention=False
        )
        
        # Should return default values on failure
        assert isinstance(result, FeatureImportance)
        assert len(result.tokens) == 4
        assert all(importance == 0.0 for importance in result.token_importance)
        assert result.top_features == []
        assert result.attention_weights is None
    
    def test_batch_analyze_texts_success(self, text_analysis_service, mock_model):
        """Test successful batch text analysis."""
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        texts = [
            "I feel sad and depressed today",
            "I am happy and excited about life",
            "Everything seems meaningless and dark"
        ]
        
        results = text_analysis_service.batch_analyze_texts(
            texts=texts,
            include_feature_importance=False
        )
        
        assert len(results) == 3
        for result in results:
            assert isinstance(result, TextAnalysisResult)
            assert result.depression_score == 65.5  # Mock value
            assert result.severity_level == SeverityLevel.MODERATE
            assert result.model_version == "test_v1.0"
    
    def test_batch_analyze_texts_with_failures(self, text_analysis_service, mock_model):
        """Test batch analysis with some failures."""
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        # Mock validation to fail for second text
        def mock_validation(text):
            if "happy" in text:
                return TextValidationResult(False, 0, 0, ["Invalid text"], [])
            return TextValidationResult(True, 25, 120, [], [])
        
        text_analysis_service.preprocessing_service.validate_text_input.side_effect = mock_validation
        
        texts = [
            "I feel sad and depressed today",
            "I am happy and excited about life",  # This will fail validation
            "Everything seems meaningless and dark"
        ]
        
        results = text_analysis_service.batch_analyze_texts(texts)
        
        assert len(results) == 3
        
        # First and third should succeed
        assert 'error' not in results[0].metadata
        assert 'error' not in results[2].metadata
        
        # Second should have error
        assert 'error' in results[1].metadata
    
    def test_get_model_info_no_model(self, text_analysis_service):
        """Test getting model info when no model is loaded."""
        result = text_analysis_service.get_model_info()
        
        assert result == {'status': 'no_model_loaded'}
    
    def test_get_model_info_with_model(self, text_analysis_service, mock_model):
        """Test getting model info with loaded model."""
        text_analysis_service.current_model = mock_model
        text_analysis_service.current_model_version = "test_v1.0"
        
        result = text_analysis_service.get_model_info()
        
        assert result['version'] == "test_v1.0"
        assert result['architecture'] == 'CNN-LSTM'
        assert result['parameters'] == 1000000
        assert 'severity_thresholds' in result
        assert 'preprocessing_config' in result
        assert result['preprocessing_config']['vocab_size'] == 20000
    
    def test_update_severity_thresholds_success(self, text_analysis_service):
        """Test successful threshold update."""
        new_thresholds = {
            "Normal": (0, 30),
            "Mild": (30, 55),
            "Moderate": (55, 80),
            "Severe": (80, 100)
        }
        
        text_analysis_service.update_severity_thresholds(new_thresholds)
        
        # Verify thresholds were updated
        assert text_analysis_service.severity_thresholds[SeverityLevel.NORMAL] == (0, 30)
        assert text_analysis_service.severity_thresholds[SeverityLevel.MILD] == (30, 55)
        assert text_analysis_service.severity_thresholds[SeverityLevel.MODERATE] == (55, 80)
        assert text_analysis_service.severity_thresholds[SeverityLevel.SEVERE] == (80, 100)
    
    def test_update_severity_thresholds_invalid_values(self, text_analysis_service):
        """Test threshold update with invalid values."""
        invalid_thresholds = {
            "Normal": (-10, 25),  # Negative min value
            "Mild": (25, 50),
            "Moderate": (50, 75),
            "Severe": (75, 110)  # Max value > 100
        }
        
        with pytest.raises(TextAnalysisError, match="Failed to update thresholds"):
            text_analysis_service.update_severity_thresholds(invalid_thresholds)
    
    def test_update_severity_thresholds_invalid_range(self, text_analysis_service):
        """Test threshold update with invalid range (min >= max)."""
        invalid_thresholds = {
            "Normal": (0, 25),
            "Mild": (50, 25),  # min > max
            "Moderate": (50, 75),
            "Severe": (75, 100)
        }
        
        with pytest.raises(TextAnalysisError, match="Failed to update thresholds"):
            text_analysis_service.update_severity_thresholds(invalid_thresholds)
    
    def test_update_severity_thresholds_invalid_level(self, text_analysis_service):
        """Test threshold update with invalid severity level."""
        invalid_thresholds = {
            "Normal": (0, 25),
            "InvalidLevel": (25, 50),  # Invalid level name
            "Moderate": (50, 75),
            "Severe": (75, 100)
        }
        
        with pytest.raises(TextAnalysisError, match="Failed to update thresholds"):
            text_analysis_service.update_severity_thresholds(invalid_thresholds)


class TestSeverityLevel:
    """Test cases for SeverityLevel enum."""
    
    def test_severity_level_values(self):
        """Test severity level enum values."""
        assert SeverityLevel.NORMAL.value == "Normal"
        assert SeverityLevel.MILD.value == "Mild"
        assert SeverityLevel.MODERATE.value == "Moderate"
        assert SeverityLevel.SEVERE.value == "Severe"
    
    def test_severity_level_creation(self):
        """Test creating severity levels from strings."""
        assert SeverityLevel("Normal") == SeverityLevel.NORMAL
        assert SeverityLevel("Mild") == SeverityLevel.MILD
        assert SeverityLevel("Moderate") == SeverityLevel.MODERATE
        assert SeverityLevel("Severe") == SeverityLevel.SEVERE


class TestFeatureImportance:
    """Test cases for FeatureImportance dataclass."""
    
    def test_feature_importance_creation(self):
        """Test creating FeatureImportance instance."""
        importance = FeatureImportance(
            token_importance=[0.8, 0.6, 0.4, 0.2],
            tokens=["sad", "depressed", "feel", "today"],
            attention_weights=[[0.1, 0.2, 0.3, 0.4]],
            top_features=[("sad", 0.8), ("depressed", 0.6)]
        )
        
        assert len(importance.token_importance) == 4
        assert len(importance.tokens) == 4
        assert importance.attention_weights is not None
        assert len(importance.top_features) == 2
        assert importance.top_features[0][0] == "sad"
        assert importance.top_features[0][1] == 0.8


class TestTextAnalysisResult:
    """Test cases for TextAnalysisResult dataclass."""
    
    def test_text_analysis_result_creation(self):
        """Test creating TextAnalysisResult instance."""
        feature_importance = FeatureImportance(
            token_importance=[0.8, 0.6],
            tokens=["sad", "depressed"],
            top_features=[("sad", 0.8)]
        )
        
        result = TextAnalysisResult(
            text="I feel sad and depressed",
            depression_score=65.5,
            severity_level=SeverityLevel.MODERATE,
            severity_confidence=0.85,
            severity_probabilities={"Normal": 0.1, "Mild": 0.2, "Moderate": 0.6, "Severe": 0.1},
            feature_importance=feature_importance,
            model_version="test_v1.0",
            analysis_timestamp=datetime.now(),
            processing_time_ms=150.5,
            metadata={"word_count": 5}
        )
        
        assert result.text == "I feel sad and depressed"
        assert result.depression_score == 65.5
        assert result.severity_level == SeverityLevel.MODERATE
        assert result.severity_confidence == 0.85
        assert result.model_version == "test_v1.0"
        assert result.feature_importance == feature_importance
        assert result.metadata["word_count"] == 5


class TestGlobalServiceInstance:
    """Test cases for global service instance management."""
    
    def test_get_text_analysis_service_singleton(self):
        """Test that get_text_analysis_service returns singleton instance."""
        # Clear any existing instance
        import app.services.text_analysis_service
        app.services.text_analysis_service._text_analysis_service = None
        
        service1 = get_text_analysis_service()
        service2 = get_text_analysis_service()
        
        assert service1 is service2
        assert isinstance(service1, TextAnalysisService)
    
    def test_get_text_analysis_service_creates_instance(self):
        """Test that get_text_analysis_service creates instance if none exists."""
        # Clear any existing instance
        import app.services.text_analysis_service
        app.services.text_analysis_service._text_analysis_service = None
        
        service = get_text_analysis_service()
        
        assert isinstance(service, TextAnalysisService)
        assert service.preprocessing_service is not None
        assert service.model_service is not None


class TestIntegrationScenarios:
    """Integration test scenarios for text analysis service."""
    
    @pytest.fixture
    def integration_service(self):
        """Create service for integration testing."""
        # Use real preprocessing service but mock model components
        preprocessing_service = TextPreprocessingService()
        model_service = Mock(spec=ModelService)
        model_service.list_models.return_value = []
        
        service = TextAnalysisService(
            model_service=model_service,
            preprocessing_service=preprocessing_service
        )
        return service
    
    @patch('app.services.text_analysis_service.create_text_model')
    def test_end_to_end_analysis_flow(self, mock_create_model, integration_service):
        """Test complete end-to-end analysis flow."""
        # Create mock model with realistic behavior
        mock_model = Mock(spec=TextCNNLSTM)
        mock_model.eval.return_value = None
        
        # Mock parameters method to avoid iteration error
        mock_param = Mock()
        mock_param.numel.return_value = 500000
        mock_model.parameters.return_value = [mock_param, mock_param, mock_param]  # 3 parameters
        
        # Mock realistic model outputs
        outputs = {
            'depression_score': torch.tensor([72.3]),
            'severity_probs': torch.tensor([[0.05, 0.15, 0.25, 0.55]]),  # Severe
            'attention_weights': torch.randn(1, 20, 20)
        }
        mock_model.forward.return_value = outputs
        
        # Mock feature importance
        importance_data = {
            'token_importance': torch.tensor([[0.9, 0.8, 0.7, 0.6, 0.5] + [0.1] * 15]),
            'attention_weights': torch.randn(1, 20, 20)
        }
        mock_model.get_feature_importance.return_value = importance_data
        
        mock_model.get_model_info.return_value = {
            'architecture': 'CNN-LSTM',
            'parameters': 1500000
        }
        
        mock_create_model.return_value = mock_model
        
        # Test the complete flow
        text = "I feel completely hopeless and worthless. Nothing matters anymore and I can't see any point in continuing. Every day is a struggle and I have no energy or motivation to do anything."
        
        # Load model
        assert integration_service.load_model() is True
        
        # Analyze text
        result = integration_service.analyze_text(
            text=text,
            include_feature_importance=True,
            return_attention=True
        )
        
        # Verify comprehensive result
        assert isinstance(result, TextAnalysisResult)
        assert result.text == text
        assert abs(result.depression_score - 72.3) < 0.01  # Allow for floating point precision
        assert result.severity_level == SeverityLevel.SEVERE
        assert result.severity_confidence > 0.5
        assert result.feature_importance is not None
        assert len(result.feature_importance.tokens) > 0
        assert result.processing_time_ms > 0
        
        # Verify model was used correctly
        mock_model.forward.assert_called_once()
        mock_model.get_feature_importance.assert_called_once()
    
    def test_multiple_analysis_consistency(self, integration_service):
        """Test that multiple analyses of same text are consistent."""
        # This test would verify that the service produces consistent results
        # for the same input text across multiple calls
        pass  # Implementation would require more complex mocking
    
    def test_concurrent_analysis_safety(self, integration_service):
        """Test thread safety of concurrent analyses."""
        # This test would verify that concurrent analysis requests
        # don't interfere with each other
        pass  # Implementation would require threading test setup


if __name__ == "__main__":
    pytest.main([__file__])