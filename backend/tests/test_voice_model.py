"""
Tests for CNN-LSTM Voice Model Architecture.

This module tests the voice model implementation to ensure it meets the
requirements for depression analysis from voice recordings.
"""

import pytest
import torch
import torch.nn as nn
import numpy as np
from typing import Dict, Any, List
import tempfile
import os

from app.models.voice_model import (
    CNNLSTMVoiceModel,
    VoiceModelConfig,
    VoiceModelOutput,
    SeverityLevel,
    CNNFeatureExtractor,
    LSTMTemporalEncoder,
    AttentionMechanism,
    ClassificationHead,
    create_voice_model,
    load_voice_model,
    save_voice_model
)


class TestVoiceModelConfig:
    """Test voice model configuration."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = VoiceModelConfig()
        
        assert config.n_mels == 128
        assert config.n_mfcc == 13
        assert config.max_time_steps == 200
        assert config.cnn_channels == [32, 64, 128]
        assert config.cnn_kernel_sizes == [(3, 3), (3, 3), (3, 3)]
        assert config.lstm_hidden_size == 256
        assert config.lstm_num_layers == 2
        assert config.bidirectional is True
        assert config.fc_hidden_sizes == [512, 256, 128]
    
    def test_custom_config(self):
        """Test custom configuration values."""
        config = VoiceModelConfig(
            n_mels=64,
            n_mfcc=26,
            max_time_steps=100,
            cnn_channels=[16, 32],
            lstm_hidden_size=128,
            bidirectional=False
        )
        
        assert config.n_mels == 64
        assert config.n_mfcc == 26
        assert config.max_time_steps == 100
        assert config.cnn_channels == [16, 32]
        assert config.lstm_hidden_size == 128
        assert config.bidirectional is False


class TestCNNFeatureExtractor:
    """Test CNN feature extractor component."""
    
    def test_cnn_initialization(self):
        """Test CNN feature extractor initialization."""
        config = VoiceModelConfig()
        cnn = CNNFeatureExtractor(config)
        
        assert len(cnn.cnn_layers) == len(config.cnn_channels)
        assert len(cnn.batch_norm_layers) == len(config.cnn_channels)
        assert len(cnn.pool_layers) == len(config.cnn_channels)
        assert hasattr(cnn, 'output_features')
        assert cnn.output_features > 0
    
    def test_cnn_forward_pass(self):
        """Test CNN forward pass with different input sizes."""
        config = VoiceModelConfig()
        cnn = CNNFeatureExtractor(config)
        
        # Test with default dimensions
        batch_size = 4
        input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
        
        output = cnn(input_tensor)
        
        assert output.dim() == 3  # (batch_size, time_steps, features)
        assert output.shape[0] == batch_size
        assert output.shape[2] == cnn.output_features
    
    def test_cnn_different_input_sizes(self):
        """Test CNN with different input sizes."""
        config = VoiceModelConfig(n_mels=64, max_time_steps=100)
        cnn = CNNFeatureExtractor(config)
        
        batch_size = 2
        input_tensor = torch.randn(batch_size, 1, 64, 100)
        
        output = cnn(input_tensor)
        
        assert output.shape[0] == batch_size
        assert output.shape[2] == cnn.output_features


class TestLSTMTemporalEncoder:
    """Test LSTM temporal encoder component."""
    
    def test_lstm_initialization(self):
        """Test LSTM temporal encoder initialization."""
        config = VoiceModelConfig()
        input_size = 256
        lstm = LSTMTemporalEncoder(input_size, config)
        
        assert lstm.input_size == input_size
        assert lstm.output_size == config.lstm_hidden_size * 2  # Bidirectional
        assert isinstance(lstm.lstm, nn.LSTM)
        assert lstm.lstm.bidirectional == config.bidirectional
    
    def test_lstm_forward_pass(self):
        """Test LSTM forward pass."""
        config = VoiceModelConfig()
        input_size = 256
        lstm = LSTMTemporalEncoder(input_size, config)
        
        batch_size = 4
        time_steps = 50
        input_tensor = torch.randn(batch_size, time_steps, input_size)
        
        lstm_output, final_hidden = lstm(input_tensor)
        
        assert lstm_output.shape == (batch_size, time_steps, lstm.output_size)
        assert final_hidden.shape == (batch_size, lstm.output_size)
    
    def test_lstm_unidirectional(self):
        """Test unidirectional LSTM."""
        config = VoiceModelConfig(bidirectional=False)
        input_size = 256
        lstm = LSTMTemporalEncoder(input_size, config)
        
        assert lstm.output_size == config.lstm_hidden_size  # Not bidirectional
        
        batch_size = 2
        time_steps = 30
        input_tensor = torch.randn(batch_size, time_steps, input_size)
        
        lstm_output, final_hidden = lstm(input_tensor)
        
        assert lstm_output.shape == (batch_size, time_steps, lstm.output_size)
        assert final_hidden.shape == (batch_size, lstm.output_size)


class TestAttentionMechanism:
    """Test attention mechanism component."""
    
    def test_attention_initialization(self):
        """Test attention mechanism initialization."""
        hidden_size = 512
        attention = AttentionMechanism(hidden_size)
        
        assert attention.hidden_size == hidden_size
        assert isinstance(attention.attention_linear, nn.Linear)
        assert isinstance(attention.context_vector, nn.Linear)
    
    def test_attention_forward_pass(self):
        """Test attention forward pass."""
        hidden_size = 512
        attention = AttentionMechanism(hidden_size)
        
        batch_size = 4
        time_steps = 50
        lstm_output = torch.randn(batch_size, time_steps, hidden_size)
        
        context_vector, attention_weights = attention(lstm_output)
        
        assert context_vector.shape == (batch_size, hidden_size)
        assert attention_weights.shape == (batch_size, time_steps)
        
        # Check that attention weights sum to 1
        assert torch.allclose(attention_weights.sum(dim=1), torch.ones(batch_size), atol=1e-6)


class TestClassificationHead:
    """Test classification head component."""
    
    def test_classification_head_initialization(self):
        """Test classification head initialization."""
        config = VoiceModelConfig()
        input_size = 512
        classifier = ClassificationHead(input_size, config)
        
        assert isinstance(classifier.classifier, nn.Sequential)
        
        # Check that the last layer outputs 1 value (depression score)
        last_linear = None
        for layer in classifier.classifier:
            if isinstance(layer, nn.Linear):
                last_linear = layer
        
        assert last_linear is not None
        assert last_linear.out_features == 1
    
    def test_classification_head_forward_pass(self):
        """Test classification head forward pass."""
        config = VoiceModelConfig()
        input_size = 512
        classifier = ClassificationHead(input_size, config)
        
        batch_size = 4
        input_tensor = torch.randn(batch_size, input_size)
        
        output = classifier(input_tensor)
        
        assert output.shape == (batch_size, 1)
        
        # Check output range for sigmoid activation
        if config.output_activation == "sigmoid":
            assert torch.all(output >= 0) and torch.all(output <= 1)


class TestCNNLSTMVoiceModel:
    """Test complete CNN-LSTM voice model."""
    
    def test_model_initialization(self):
        """Test model initialization."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        assert isinstance(model.cnn_extractor, CNNFeatureExtractor)
        assert isinstance(model.lstm_encoder, LSTMTemporalEncoder)
        assert isinstance(model.attention, AttentionMechanism)
        assert isinstance(model.classifier, ClassificationHead)
        
        # Check severity thresholds
        assert len(model.severity_thresholds) == 4
        assert SeverityLevel.NORMAL in model.severity_thresholds
        assert SeverityLevel.SEVERE in model.severity_thresholds
    
    def test_model_forward_pass(self):
        """Test complete model forward pass."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        batch_size = 4
        input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
        
        outputs = model(input_tensor)
        
        assert 'predictions' in outputs
        assert 'attention_weights' in outputs
        assert 'context_vector' in outputs
        assert 'lstm_output' in outputs
        assert 'cnn_features' in outputs
        
        predictions = outputs['predictions']
        assert predictions.shape == (batch_size, 1)
        
        attention_weights = outputs['attention_weights']
        assert attention_weights.shape[0] == batch_size
    
    def test_model_predict(self):
        """Test model prediction method."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        batch_size = 2
        input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
        
        results = model.predict(input_tensor)
        
        assert len(results) == batch_size
        
        for result in results:
            assert isinstance(result, VoiceModelOutput)
            assert 0 <= result.depression_score <= 100
            assert isinstance(result.severity_level, SeverityLevel)
            assert 0 <= result.confidence <= 1
            assert result.attention_weights is not None
    
    def test_severity_classification(self):
        """Test severity classification logic."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        # Test different score ranges
        assert model._classify_severity(10) == SeverityLevel.NORMAL
        assert model._classify_severity(35) == SeverityLevel.MILD
        assert model._classify_severity(60) == SeverityLevel.MODERATE
        assert model._classify_severity(85) == SeverityLevel.SEVERE
        
        # Test edge cases
        assert model._classify_severity(0) == SeverityLevel.NORMAL
        assert model._classify_severity(25) == SeverityLevel.MILD
        assert model._classify_severity(50) == SeverityLevel.MODERATE
        assert model._classify_severity(75) == SeverityLevel.SEVERE
        assert model._classify_severity(100) == SeverityLevel.SEVERE
    
    def test_confidence_calculation(self):
        """Test confidence calculation."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        # Test with different raw scores and attention patterns
        time_steps = 50
        
        # High confidence case (extreme score, focused attention)
        focused_attention = torch.zeros(time_steps)
        focused_attention[25] = 1.0  # All attention on one time step
        confidence_high = model._calculate_confidence(0.9, focused_attention)
        
        # Low confidence case (middle score, distributed attention)
        uniform_attention = torch.ones(time_steps) / time_steps
        confidence_low = model._calculate_confidence(0.5, uniform_attention)
        
        assert 0 <= confidence_high <= 1
        assert 0 <= confidence_low <= 1
        assert confidence_high > confidence_low
    
    def test_model_info(self):
        """Test model info retrieval."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        info = model.get_model_info()
        
        assert 'model_type' in info
        assert 'config' in info
        assert 'parameters' in info
        assert 'cnn_output_features' in info
        assert 'lstm_output_size' in info
        assert 'severity_thresholds' in info
        
        assert info['parameters']['total'] > 0
        assert info['parameters']['trainable'] > 0


class TestModelUtilities:
    """Test model utility functions."""
    
    def test_create_voice_model(self):
        """Test voice model creation."""
        # Test with default config
        model = create_voice_model()
        assert isinstance(model, CNNLSTMVoiceModel)
        
        # Test with custom config
        config = VoiceModelConfig(n_mels=64, lstm_hidden_size=128)
        model = create_voice_model(config)
        assert isinstance(model, CNNLSTMVoiceModel)
        assert model.config.n_mels == 64
        assert model.config.lstm_hidden_size == 128
    
    def test_save_and_load_model(self):
        """Test model saving and loading."""
        config = VoiceModelConfig()
        original_model = create_voice_model(config)
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(suffix='.pth', delete=False) as tmp_file:
            model_path = tmp_file.name
        
        try:
            # Save model
            epoch = 10
            metrics = {'accuracy': 0.85, 'loss': 0.25}
            save_voice_model(original_model, model_path, epoch, metrics)
            
            assert os.path.exists(model_path)
            
            # Load model
            loaded_model = load_voice_model(model_path, config)
            
            assert isinstance(loaded_model, CNNLSTMVoiceModel)
            
            # Test that loaded model produces same outputs
            batch_size = 2
            input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
            
            original_model.eval()
            loaded_model.eval()
            
            with torch.no_grad():
                original_output = original_model(input_tensor)
                loaded_output = loaded_model(input_tensor)
                
                # Check that outputs are close (allowing for small numerical differences)
                assert torch.allclose(
                    original_output['predictions'], 
                    loaded_output['predictions'], 
                    atol=1e-6
                )
        
        finally:
            # Clean up
            if os.path.exists(model_path):
                os.unlink(model_path)


class TestModelArchitectureRequirements:
    """Test that model meets architecture requirements."""
    
    def test_cnn_layers_requirement(self):
        """Test that model has 2D CNN layers for acoustic feature learning."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        # Check that CNN extractor has Conv2d layers
        conv_layers = [layer for layer in model.cnn_extractor.cnn_layers if isinstance(layer, nn.Conv2d)]
        assert len(conv_layers) > 0
        
        # Check that all conv layers are 2D
        for layer in conv_layers:
            assert isinstance(layer, nn.Conv2d)
    
    def test_batch_normalization_requirement(self):
        """Test that model has batch normalization layers."""
        config = VoiceModelConfig(batch_norm=True)
        model = CNNLSTMVoiceModel(config)
        
        # Check that CNN extractor has BatchNorm2d layers
        bn_layers = [layer for layer in model.cnn_extractor.batch_norm_layers if isinstance(layer, nn.BatchNorm2d)]
        assert len(bn_layers) > 0
    
    def test_max_pooling_requirement(self):
        """Test that model has max pooling layers."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        # Check that CNN extractor has MaxPool2d layers
        pool_layers = [layer for layer in model.cnn_extractor.pool_layers if isinstance(layer, nn.MaxPool2d)]
        assert len(pool_layers) > 0
    
    def test_bidirectional_lstm_requirement(self):
        """Test that model has bidirectional LSTM layers."""
        config = VoiceModelConfig(bidirectional=True)
        model = CNNLSTMVoiceModel(config)
        
        # Check that LSTM is bidirectional
        assert model.lstm_encoder.lstm.bidirectional is True
        
        # Check output size reflects bidirectional nature
        expected_output_size = config.lstm_hidden_size * 2
        assert model.lstm_encoder.output_size == expected_output_size
    
    def test_fully_connected_layers_requirement(self):
        """Test that model has fully connected layers with dropout."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        # Check that classifier has Linear layers
        linear_layers = []
        dropout_layers = []
        
        for layer in model.classifier.classifier:
            if isinstance(layer, nn.Linear):
                linear_layers.append(layer)
            elif isinstance(layer, nn.Dropout):
                dropout_layers.append(layer)
        
        assert len(linear_layers) > 0
        assert len(dropout_layers) > 0
    
    def test_depression_classification_output(self):
        """Test that model outputs depression classification."""
        config = VoiceModelConfig()
        model = CNNLSTMVoiceModel(config)
        
        batch_size = 2
        input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
        
        results = model.predict(input_tensor)
        
        for result in results:
            # Check depression score range
            assert 0 <= result.depression_score <= 100
            
            # Check severity classification
            assert isinstance(result.severity_level, SeverityLevel)
            
            # Check confidence score
            assert 0 <= result.confidence <= 1


if __name__ == "__main__":
    pytest.main([__file__])