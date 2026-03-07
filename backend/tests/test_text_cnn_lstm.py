"""
Tests for Text CNN-LSTM Model.

This module tests the TextCNNLSTM model architecture including
forward pass, prediction, feature importance, and model configuration.
"""

import pytest
import torch
import torch.nn as nn
from unittest.mock import Mock, patch
import numpy as np

from app.models.text_cnn_lstm import (
    TextCNNLSTM, TextModelConfig, create_text_model
)


@pytest.fixture
def model_config():
    """Create a test model configuration."""
    return TextModelConfig(
        vocab_size=1000,
        embedding_dim=100,
        hidden_dim=64,
        lstm_layers=1,
        conv_filters=50,
        kernel_sizes=[3, 4, 5],
        dropout_rate=0.3,
        num_classes=4,
        max_sequence_length=50,
        learning_rate=0.001,
        batch_size=16
    )


@pytest.fixture
def text_model(model_config):
    """Create a test text CNN-LSTM model."""
    return TextCNNLSTM(
        vocab_size=model_config.vocab_size,
        embedding_dim=model_config.embedding_dim,
        hidden_dim=model_config.hidden_dim,
        lstm_layers=model_config.lstm_layers,
        conv_filters=model_config.conv_filters,
        kernel_sizes=model_config.kernel_sizes,
        dropout_rate=model_config.dropout_rate,
        num_classes=model_config.num_classes,
        max_sequence_length=model_config.max_sequence_length
    )


@pytest.fixture
def sample_input():
    """Create sample input data."""
    batch_size = 4
    seq_len = 30
    vocab_size = 1000
    
    # Generate random token IDs
    input_ids = torch.randint(1, vocab_size, (batch_size, seq_len))
    
    # Create attention mask (1 for real tokens, 0 for padding)
    attention_mask = torch.ones(batch_size, seq_len)
    # Simulate some padding
    attention_mask[0, 25:] = 0
    attention_mask[1, 28:] = 0
    
    return {
        'input_ids': input_ids,
        'attention_mask': attention_mask
    }


class TestTextCNNLSTM:
    """Test cases for TextCNNLSTM model."""
    
    def test_model_initialization(self, text_model, model_config):
        """Test model initialization."""
        assert text_model.vocab_size == model_config.vocab_size
        assert text_model.embedding_dim == model_config.embedding_dim
        assert text_model.hidden_dim == model_config.hidden_dim
        assert text_model.lstm_layers == model_config.lstm_layers
        assert text_model.conv_filters == model_config.conv_filters
        assert text_model.kernel_sizes == model_config.kernel_sizes
        assert text_model.dropout_rate == model_config.dropout_rate
        assert text_model.num_classes == model_config.num_classes
        
        # Check layer initialization
        assert isinstance(text_model.embedding, nn.Embedding)
        assert len(text_model.conv_layers) == len(model_config.kernel_sizes)
        assert isinstance(text_model.lstm, nn.LSTM)
        assert isinstance(text_model.attention, nn.MultiheadAttention)
        
        # Check output heads
        assert text_model.depression_score_head is not None
        assert text_model.severity_classifier is not None
    
    def test_forward_pass(self, text_model, sample_input):
        """Test forward pass through the model."""
        text_model.eval()
        
        with torch.no_grad():
            outputs = text_model.forward(
                sample_input['input_ids'],
                sample_input['attention_mask']
            )
        
        # Check output structure
        assert 'depression_score' in outputs
        assert 'severity_logits' in outputs
        assert 'severity_probs' in outputs
        
        # Check output shapes
        batch_size = sample_input['input_ids'].shape[0]
        assert outputs['depression_score'].shape == (batch_size,)
        assert outputs['severity_logits'].shape == (batch_size, text_model.num_classes)
        assert outputs['severity_probs'].shape == (batch_size, text_model.num_classes)
        
        # Check output ranges
        assert torch.all(outputs['depression_score'] >= 0)
        assert torch.all(outputs['depression_score'] <= 100)
        assert torch.allclose(outputs['severity_probs'].sum(dim=-1), torch.ones(batch_size))
    
    def test_forward_pass_with_attention(self, text_model, sample_input):
        """Test forward pass with attention weights."""
        text_model.eval()
        
        with torch.no_grad():
            outputs = text_model.forward(
                sample_input['input_ids'],
                sample_input['attention_mask'],
                return_attention=True
            )
        
        assert 'attention_weights' in outputs
        assert outputs['attention_weights'] is not None
        
        # Check attention weights shape
        batch_size, seq_len = sample_input['input_ids'].shape
        attention_shape = outputs['attention_weights'].shape
        assert attention_shape[0] == batch_size
        assert attention_shape[1] == seq_len
        assert attention_shape[2] == seq_len
    
    def test_forward_pass_without_attention_mask(self, text_model, sample_input):
        """Test forward pass without attention mask."""
        text_model.eval()
        
        with torch.no_grad():
            outputs = text_model.forward(sample_input['input_ids'])
        
        # Should still work without attention mask
        assert 'depression_score' in outputs
        assert 'severity_logits' in outputs
        assert 'severity_probs' in outputs
        
        batch_size = sample_input['input_ids'].shape[0]
        assert outputs['depression_score'].shape == (batch_size,)
    
    def test_predict_depression(self, text_model, sample_input):
        """Test depression prediction functionality."""
        text_model.eval()
        
        predictions = text_model.predict_depression(
            sample_input['input_ids'],
            sample_input['attention_mask']
        )
        
        assert 'predictions' in predictions
        assert 'attention_weights' in predictions
        
        batch_predictions = predictions['predictions']
        batch_size = sample_input['input_ids'].shape[0]
        assert len(batch_predictions) == batch_size
        
        # Check each prediction
        for pred in batch_predictions:
            assert 'depression_score' in pred
            assert 'severity_class' in pred
            assert 'severity_label' in pred
            assert 'severity_confidence' in pred
            assert 'severity_probabilities' in pred
            
            # Check ranges and types
            assert 0 <= pred['depression_score'] <= 100
            assert 0 <= pred['severity_class'] < text_model.num_classes
            assert pred['severity_label'] in ['Normal', 'Mild', 'Moderate', 'Severe']
            assert 0 <= pred['severity_confidence'] <= 1
            
            # Check severity probabilities
            severity_probs = pred['severity_probabilities']
            assert len(severity_probs) == text_model.num_classes
            assert abs(sum(severity_probs.values()) - 1.0) < 1e-5
    
    def test_get_feature_importance(self, text_model, sample_input):
        """Test feature importance calculation."""
        text_model.eval()
        
        # Take only first sample for simplicity
        single_input = sample_input['input_ids'][:1]
        
        importance = text_model.get_feature_importance(single_input)
        
        assert 'token_importance' in importance
        assert 'embedding_importance' in importance
        
        # Check shapes
        seq_len = single_input.shape[1]
        assert importance['token_importance'].shape == (1, seq_len)
        assert importance['embedding_importance'].shape == (1, seq_len)
        
        # Check that importance scores are non-negative
        assert torch.all(importance['token_importance'] >= 0)
        assert torch.all(importance['embedding_importance'] >= 0)
    
    def test_get_model_info(self, text_model, model_config):
        """Test model information retrieval."""
        info = text_model.get_model_info()
        
        assert info['model_type'] == 'TextCNNLSTM'
        assert info['vocab_size'] == model_config.vocab_size
        assert info['embedding_dim'] == model_config.embedding_dim
        assert info['hidden_dim'] == model_config.hidden_dim
        assert info['lstm_layers'] == model_config.lstm_layers
        assert info['conv_filters'] == model_config.conv_filters
        assert info['kernel_sizes'] == model_config.kernel_sizes
        assert info['dropout_rate'] == model_config.dropout_rate
        assert info['num_classes'] == model_config.num_classes
        assert info['max_sequence_length'] == model_config.max_sequence_length
        
        # Check parameter counts
        assert 'total_parameters' in info
        assert 'trainable_parameters' in info
        assert 'model_size_mb' in info
        assert info['total_parameters'] > 0
        assert info['trainable_parameters'] > 0
        assert info['model_size_mb'] > 0
    
    def test_pretrained_embeddings(self, model_config):
        """Test model with pretrained embeddings."""
        # Create fake pretrained embeddings
        pretrained_embeddings = torch.randn(model_config.vocab_size, model_config.embedding_dim)
        
        model = TextCNNLSTM(
            vocab_size=model_config.vocab_size,
            embedding_dim=model_config.embedding_dim,
            hidden_dim=model_config.hidden_dim,
            pretrained_embeddings=pretrained_embeddings,
            freeze_embeddings=True
        )
        
        # Check that embeddings are frozen
        assert not model.embedding.weight.requires_grad
        
        # Check that embeddings match
        assert torch.allclose(model.embedding.weight, pretrained_embeddings)
    
    def test_different_kernel_sizes(self, model_config):
        """Test model with different kernel sizes."""
        custom_kernel_sizes = [2, 3, 4, 5, 6]
        
        model = TextCNNLSTM(
            vocab_size=model_config.vocab_size,
            embedding_dim=model_config.embedding_dim,
            hidden_dim=model_config.hidden_dim,
            kernel_sizes=custom_kernel_sizes
        )
        
        assert len(model.conv_layers) == len(custom_kernel_sizes)
        assert len(model.conv_batch_norms) == len(custom_kernel_sizes)
        
        # Test forward pass
        input_ids = torch.randint(1, model_config.vocab_size, (2, 20))
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(input_ids)
        
        assert outputs['depression_score'].shape == (2,)
    
    def test_model_training_mode(self, text_model, sample_input):
        """Test model in training mode."""
        text_model.train()
        
        # Forward pass in training mode
        outputs = text_model.forward(
            sample_input['input_ids'],
            sample_input['attention_mask']
        )
        
        # Check that gradients can be computed
        loss = outputs['depression_score'].mean()
        loss.backward()
        
        # Check that gradients exist
        params_with_gradients = 0
        total_trainable_params = 0
        
        for param in text_model.parameters():
            if param.requires_grad:
                total_trainable_params += 1
                if param.grad is not None:
                    params_with_gradients += 1
        
        # At least 80% of parameters should have gradients
        gradient_ratio = params_with_gradients / total_trainable_params
        assert gradient_ratio >= 0.8, f"Only {params_with_gradients}/{total_trainable_params} parameters have gradients"
    
    def test_batch_size_variations(self, text_model):
        """Test model with different batch sizes."""
        vocab_size = text_model.vocab_size
        seq_len = 25
        
        # Test different batch sizes
        for batch_size in [1, 3, 8, 16]:
            input_ids = torch.randint(1, vocab_size, (batch_size, seq_len))
            
            text_model.eval()
            with torch.no_grad():
                outputs = text_model.forward(input_ids)
            
            assert outputs['depression_score'].shape == (batch_size,)
            assert outputs['severity_logits'].shape == (batch_size, text_model.num_classes)
    
    def test_sequence_length_variations(self, text_model):
        """Test model with different sequence lengths."""
        vocab_size = text_model.vocab_size
        batch_size = 4
        
        # Test different sequence lengths
        for seq_len in [10, 25, 50, 100]:
            input_ids = torch.randint(1, vocab_size, (batch_size, seq_len))
            
            text_model.eval()
            with torch.no_grad():
                outputs = text_model.forward(input_ids)
            
            assert outputs['depression_score'].shape == (batch_size,)
            assert outputs['severity_logits'].shape == (batch_size, text_model.num_classes)


class TestTextModelConfig:
    """Test cases for TextModelConfig."""
    
    def test_config_initialization(self):
        """Test configuration initialization with defaults."""
        config = TextModelConfig()
        
        assert config.vocab_size == 20000
        assert config.embedding_dim == 300
        assert config.hidden_dim == 128
        assert config.lstm_layers == 2
        assert config.conv_filters == 100
        assert config.kernel_sizes == [3, 4, 5]
        assert config.dropout_rate == 0.5
        assert config.num_classes == 4
        assert config.max_sequence_length == 150
    
    def test_config_custom_values(self):
        """Test configuration with custom values."""
        config = TextModelConfig(
            vocab_size=5000,
            embedding_dim=200,
            hidden_dim=256,
            kernel_sizes=[2, 3, 4, 5, 6]
        )
        
        assert config.vocab_size == 5000
        assert config.embedding_dim == 200
        assert config.hidden_dim == 256
        assert config.kernel_sizes == [2, 3, 4, 5, 6]
    
    def test_config_to_dict(self):
        """Test configuration serialization to dictionary."""
        config = TextModelConfig(vocab_size=1000, embedding_dim=100)
        config_dict = config.to_dict()
        
        assert isinstance(config_dict, dict)
        assert config_dict['vocab_size'] == 1000
        assert config_dict['embedding_dim'] == 100
        assert 'hidden_dim' in config_dict
        assert 'kernel_sizes' in config_dict
    
    def test_config_from_dict(self):
        """Test configuration deserialization from dictionary."""
        config_dict = {
            'vocab_size': 2000,
            'embedding_dim': 150,
            'hidden_dim': 64,
            'lstm_layers': 1,
            'conv_filters': 75,
            'kernel_sizes': [3, 5],
            'dropout_rate': 0.3,
            'num_classes': 4,
            'max_sequence_length': 100,
            'learning_rate': 0.002,
            'batch_size': 64,
            'weight_decay': 1e-4,
            'gradient_clip_norm': 0.5,
            'use_pretrained_embeddings': True,
            'freeze_embeddings': False
        }
        
        config = TextModelConfig.from_dict(config_dict)
        
        assert config.vocab_size == 2000
        assert config.embedding_dim == 150
        assert config.hidden_dim == 64
        assert config.kernel_sizes == [3, 5]
        assert config.use_pretrained_embeddings == True


class TestCreateTextModel:
    """Test cases for create_text_model factory function."""
    
    def test_create_model_cpu(self, model_config):
        """Test model creation on CPU."""
        device = torch.device('cpu')
        model = create_text_model(model_config, device)
        
        assert isinstance(model, TextCNNLSTM)
        assert next(model.parameters()).device == device
        
        # Test that model works
        input_ids = torch.randint(1, model_config.vocab_size, (2, 20))
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(input_ids)
        
        assert outputs['depression_score'].shape == (2,)
    
    @pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
    def test_create_model_gpu(self, model_config):
        """Test model creation on GPU."""
        device = torch.device('cuda')
        model = create_text_model(model_config, device)
        
        assert isinstance(model, TextCNNLSTM)
        assert next(model.parameters()).device == device
        
        # Test that model works on GPU
        input_ids = torch.randint(1, model_config.vocab_size, (2, 20)).to(device)
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(input_ids)
        
        assert outputs['depression_score'].device == device


class TestModelPerformance:
    """Test cases for model performance and memory usage."""
    
    def test_model_memory_usage(self, text_model):
        """Test model memory usage is reasonable."""
        info = text_model.get_model_info()
        
        # Model should be less than 100MB for test configuration
        assert info['model_size_mb'] < 100
        
        # Should have reasonable number of parameters
        assert info['total_parameters'] < 10_000_000  # 10M parameters
    
    def test_inference_speed(self, text_model):
        """Test inference speed is reasonable."""
        import time
        
        batch_size = 32
        seq_len = 50
        input_ids = torch.randint(1, text_model.vocab_size, (batch_size, seq_len))
        
        text_model.eval()
        
        # Warm up
        with torch.no_grad():
            _ = text_model.forward(input_ids)
        
        # Time inference
        start_time = time.time()
        with torch.no_grad():
            for _ in range(10):
                _ = text_model.forward(input_ids)
        end_time = time.time()
        
        avg_time_per_batch = (end_time - start_time) / 10
        avg_time_per_sample = avg_time_per_batch / batch_size
        
        # Should be fast enough for real-time inference
        assert avg_time_per_sample < 0.1  # Less than 100ms per sample
    
    def test_gradient_flow(self, text_model, sample_input):
        """Test that gradients flow properly through the model."""
        text_model.train()
        
        outputs = text_model.forward(
            sample_input['input_ids'],
            sample_input['attention_mask']
        )
        
        # Create a simple loss
        loss = outputs['depression_score'].mean() + outputs['severity_logits'].mean()
        loss.backward()
        
        # Check that gradients exist and are reasonable
        gradient_norms = []
        for name, param in text_model.named_parameters():
            if param.requires_grad and param.grad is not None:
                grad_norm = param.grad.norm().item()
                gradient_norms.append(grad_norm)
                
                # Gradients should not be too large or too small
                assert 0 < grad_norm < 1000, f"Gradient norm for {name} is {grad_norm}"
        
        # Should have gradients for most parameters
        assert len(gradient_norms) > 10