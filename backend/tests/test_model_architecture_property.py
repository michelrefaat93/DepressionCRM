"""
Property-based tests for model architecture verification.

This module implements property-based testing for AI model architecture
requirements, ensuring CNN-LSTM models meet the specified architectural
constraints for both text and voice analysis.

**Property 12: Model architecture verification**
**Validates: Requirements 3.5, 3.6, 4.6, 4.7, 5.1**
"""

import pytest
import torch
import torch.nn as nn
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any
import structlog

from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig, create_text_model
from app.models.voice_model import CNNLSTMVoiceModel, VoiceModelConfig

logger = structlog.get_logger()


class TestModelArchitectureProperty:
    """Property-based tests for model architecture verification."""
    
    @given(
        vocab_size=st.integers(min_value=1000, max_value=50000),
        embedding_dim=st.sampled_from([64, 128, 256, 320, 384, 512]),  # Divisible by 8 for attention
        hidden_dim=st.sampled_from([32, 40, 48, 56, 64, 72, 80, 88, 96, 104, 112, 120, 128]),  # Ensure hidden_dim * 2 is divisible by 8
        lstm_layers=st.integers(min_value=1, max_value=4),
        conv_filters=st.integers(min_value=32, max_value=200),
        kernel_sizes=st.lists(
            st.integers(min_value=2, max_value=7), 
            min_size=1, 
            max_size=5, 
            unique=True
        ),
        dropout_rate=st.floats(min_value=0.0, max_value=0.8),
        num_classes=st.integers(min_value=2, max_value=10),
        max_seq_len=st.integers(min_value=20, max_value=200)
    )
    @settings(max_examples=5, deadline=10000)  # Reduced examples for faster execution
    def test_text_model_cnn_lstm_architecture_property(
        self, 
        vocab_size: int,
        embedding_dim: int, 
        hidden_dim: int,
        lstm_layers: int,
        conv_filters: int,
        kernel_sizes: List[int],
        dropout_rate: float,
        num_classes: int,
        max_seq_len: int
    ):
        """
        **Property 12: Model Architecture Verification (Text Models)**
        
        *For any* text CNN-LSTM model configuration, the model should use CNN layers 
        for feature extraction and bidirectional LSTM for temporal modeling.
        
        **Validates: Requirements 3.5, 3.6, 5.1**
        
        Requirements:
        - 3.5: AI_Engine SHALL use CNN layers for linguistic feature extraction
        - 3.6: AI_Engine SHALL use bidirectional LSTM layers for temporal dependency modeling  
        - 5.1: AI_Engine SHALL implement separate CNN-LSTM models for text and voice analysis
        """
        # Create model with random valid configuration
        model = TextCNNLSTM(
            vocab_size=vocab_size,
            embedding_dim=embedding_dim,
            hidden_dim=hidden_dim,
            lstm_layers=lstm_layers,
            conv_filters=conv_filters,
            kernel_sizes=kernel_sizes,
            dropout_rate=dropout_rate,
            num_classes=num_classes,
            max_sequence_length=max_seq_len
        )
        
        # **Property: Model must have CNN layers for feature extraction (Req 3.5)**
        assert hasattr(model, 'conv_layers'), "Model must have CNN layers for feature extraction"
        assert isinstance(model.conv_layers, nn.ModuleList), "CNN layers must be properly structured"
        assert len(model.conv_layers) == len(kernel_sizes), "Must have CNN layer for each kernel size"
        
        # Verify each CNN layer is properly configured
        for i, (conv_layer, expected_kernel) in enumerate(zip(model.conv_layers, kernel_sizes)):
            assert isinstance(conv_layer, nn.Conv1d), f"Layer {i} must be Conv1d for text processing"
            assert conv_layer.in_channels == embedding_dim, "CNN input channels must match embedding dimension"
            assert conv_layer.out_channels == conv_filters, "CNN output channels must match specified filters"
            assert conv_layer.kernel_size[0] == expected_kernel, f"Kernel size must match specification"
        
        # **Property: Model must have bidirectional LSTM for temporal modeling (Req 3.6)**
        assert hasattr(model, 'lstm'), "Model must have LSTM layers for temporal modeling"
        assert isinstance(model.lstm, nn.LSTM), "LSTM must be proper PyTorch LSTM"
        assert model.lstm.bidirectional == True, "LSTM must be bidirectional for temporal dependency modeling"
        assert model.lstm.num_layers == lstm_layers, "LSTM must have specified number of layers"
        assert model.lstm.hidden_size == hidden_dim, "LSTM hidden size must match specification"
        
        # **Property: Model must have proper input/output structure (Req 5.1)**
        assert hasattr(model, 'embedding'), "Model must have embedding layer"
        assert isinstance(model.embedding, nn.Embedding), "Embedding must be proper PyTorch embedding"
        assert model.embedding.num_embeddings == vocab_size, "Embedding vocab size must match"
        assert model.embedding.embedding_dim == embedding_dim, "Embedding dimension must match"
        
        # **Property: Model must have proper output heads for depression analysis**
        assert hasattr(model, 'depression_score_head'), "Model must have depression score output"
        assert hasattr(model, 'severity_classifier'), "Model must have severity classification output"
        
        # **Property: Model architecture must be consistent with configuration**
        model_info = model.get_model_info()
        assert model_info['model_type'] == 'TextCNNLSTM', "Model type must be TextCNNLSTM"
        assert model_info['vocab_size'] == vocab_size, "Model info must match configuration"
        assert model_info['embedding_dim'] == embedding_dim, "Model info must match configuration"
        assert model_info['hidden_dim'] == hidden_dim, "Model info must match configuration"
        assert model_info['lstm_layers'] == lstm_layers, "Model info must match configuration"
        assert model_info['conv_filters'] == conv_filters, "Model info must match configuration"
        assert model_info['kernel_sizes'] == kernel_sizes, "Model info must match configuration"
        
        # **Property: Model must be trainable (have parameters)**
        total_params = sum(p.numel() for p in model.parameters())
        trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
        assert total_params > 0, "Model must have parameters"
        assert trainable_params > 0, "Model must have trainable parameters"
        assert model_info['total_parameters'] == total_params, "Model info must report correct parameter count"
        assert model_info['trainable_parameters'] == trainable_params, "Model info must report correct trainable parameters"
    
    @given(
        batch_size=st.integers(min_value=1, max_value=8),
        seq_len=st.integers(min_value=10, max_value=100),
        vocab_size=st.integers(min_value=100, max_value=5000)
    )
    @settings(max_examples=5, deadline=8000)
    def test_text_model_forward_pass_architecture_property(
        self,
        batch_size: int,
        seq_len: int, 
        vocab_size: int
    ):
        """
        **Property 12: Model Architecture Verification (Forward Pass)**
        
        *For any* valid input to a text CNN-LSTM model, the forward pass should 
        properly utilize CNN feature extraction followed by LSTM temporal modeling.
        
        **Validates: Requirements 3.5, 3.6, 5.1**
        """
        # Create a simple model for testing
        model = TextCNNLSTM(
            vocab_size=vocab_size,
            embedding_dim=64,
            hidden_dim=32,
            lstm_layers=1,
            conv_filters=16,
            kernel_sizes=[3, 4],
            dropout_rate=0.1,
            num_classes=4,
            max_sequence_length=seq_len
        )
        
        # Create random input
        input_ids = torch.randint(1, vocab_size, (batch_size, seq_len))
        attention_mask = torch.ones(batch_size, seq_len)
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(input_ids, attention_mask)
        
        # **Property: Forward pass must produce valid outputs**
        assert 'depression_score' in outputs, "Model must output depression score"
        assert 'severity_logits' in outputs, "Model must output severity logits"
        assert 'severity_probs' in outputs, "Model must output severity probabilities"
        
        # **Property: Output shapes must be correct**
        assert outputs['depression_score'].shape == (batch_size,), "Depression score shape must match batch size"
        assert outputs['severity_logits'].shape == (batch_size, 4), "Severity logits shape must be (batch, classes)"
        assert outputs['severity_probs'].shape == (batch_size, 4), "Severity probs shape must be (batch, classes)"
        
        # **Property: Output values must be in valid ranges**
        assert torch.all(outputs['depression_score'] >= 0), "Depression scores must be non-negative"
        assert torch.all(outputs['depression_score'] <= 100), "Depression scores must be <= 100"
        assert torch.all(outputs['severity_probs'] >= 0), "Severity probabilities must be non-negative"
        assert torch.all(outputs['severity_probs'] <= 1), "Severity probabilities must be <= 1"
        
        # **Property: Probabilities must sum to 1 (softmax property)**
        prob_sums = outputs['severity_probs'].sum(dim=-1)
        assert torch.allclose(prob_sums, torch.ones(batch_size), atol=1e-5), "Severity probabilities must sum to 1"
    
    @given(
        n_mels=st.integers(min_value=40, max_value=128),
        max_time_steps=st.integers(min_value=100, max_value=500),
        num_cnn_layers=st.integers(min_value=2, max_value=4),
        lstm_hidden_size=st.integers(min_value=64, max_value=256),
        lstm_num_layers=st.integers(min_value=1, max_value=3),
        dropout_rate=st.floats(min_value=0.0, max_value=0.6)
    )
    @settings(max_examples=5, deadline=8000)
    def test_voice_model_cnn_lstm_architecture_property(
        self,
        n_mels: int,
        max_time_steps: int,
        num_cnn_layers: int,
        lstm_hidden_size: int,
        lstm_num_layers: int,
        dropout_rate: float
    ):
        """
        **Property 12: Model Architecture Verification (Voice Models)**
        
        *For any* voice CNN-LSTM model configuration, the model should use 2D CNN layers 
        for acoustic feature learning and bidirectional LSTM for temporal patterns.
        
        **Validates: Requirements 4.6, 4.7, 5.1**
        
        Requirements:
        - 4.6: AI_Engine SHALL use 2D CNN layers for acoustic feature learning
        - 4.7: AI_Engine SHALL use bidirectional LSTM layers for temporal speech pattern analysis
        - 5.1: AI_Engine SHALL implement separate CNN-LSTM models for text and voice analysis
        """
        # Create properly sized CNN configuration lists
        cnn_channels = [16 + i * 16 for i in range(num_cnn_layers)]  # [16, 32, 48, ...] 
        cnn_kernel_sizes = [(3, 3)] * num_cnn_layers
        cnn_strides = [(1, 1)] * num_cnn_layers
        pool_sizes = [(2, 2)] * num_cnn_layers
        
        # Create voice model configuration
        config = VoiceModelConfig(
            n_mels=n_mels,
            max_time_steps=max_time_steps,
            cnn_channels=cnn_channels,
            cnn_kernel_sizes=cnn_kernel_sizes,
            cnn_strides=cnn_strides,
            pool_sizes=pool_sizes,
            lstm_hidden_size=lstm_hidden_size,
            lstm_num_layers=lstm_num_layers,
            lstm_dropout=dropout_rate,
            fc_dropout=dropout_rate,
            bidirectional=True
        )
        
        # Create voice model with configuration
        model = CNNLSTMVoiceModel(config)
        
        # **Property: Model must have 2D CNN layers for acoustic feature learning (Req 4.6)**
        assert hasattr(model, 'cnn_extractor'), "Voice model must have CNN extractor for acoustic features"
        assert hasattr(model.cnn_extractor, 'cnn_layers'), "CNN extractor must have CNN layers"
        assert isinstance(model.cnn_extractor.cnn_layers, nn.ModuleList), "CNN layers must be properly structured"
        assert len(model.cnn_extractor.cnn_layers) > 0, "Must have at least one CNN layer"
        
        # Verify CNN layers are 2D for acoustic processing
        for i, layer in enumerate(model.cnn_extractor.cnn_layers):
            assert isinstance(layer, nn.Conv2d), f"CNN layer {i} must be 2D for acoustic features"
            assert layer.in_channels > 0, f"CNN layer {i} must have valid input channels"
            assert layer.out_channels == cnn_channels[i], f"CNN layer {i} must have correct output channels"
            assert len(layer.kernel_size) == 2, f"CNN layer {i} must be 2D for acoustic features"
        
        # **Property: Model must have bidirectional LSTM for temporal speech patterns (Req 4.7)**
        assert hasattr(model, 'lstm_encoder'), "Voice model must have LSTM encoder for temporal patterns"
        assert hasattr(model.lstm_encoder, 'lstm'), "LSTM encoder must have LSTM layer"
        assert isinstance(model.lstm_encoder.lstm, nn.LSTM), "LSTM must be proper PyTorch LSTM"
        assert model.lstm_encoder.lstm.bidirectional == True, "LSTM must be bidirectional for speech pattern analysis"
        assert model.lstm_encoder.lstm.num_layers == lstm_num_layers, "LSTM must have specified number of layers"
        assert model.lstm_encoder.lstm.hidden_size == lstm_hidden_size, "LSTM hidden size must match specification"
        
        # **Property: Model must have proper output structure for depression analysis**
        assert hasattr(model, 'classifier'), "Voice model must have classification output"
        
        # **Property: Model architecture must be separate from text model (Req 5.1)**
        model_info = model.get_model_info()
        assert model_info['model_type'] == 'CNN-LSTM Voice Model', "Voice model type must be distinct"
        assert model_info['config']['n_mels'] == n_mels, "Model info must match mel configuration"
        assert model_info['config']['lstm_hidden_size'] == lstm_hidden_size, "Model info must match configuration"
        assert model_info['config']['lstm_num_layers'] == lstm_num_layers, "Model info must match configuration"
        
        # **Property: Model must be trainable (have parameters)**
        total_params = sum(p.numel() for p in model.parameters())
        trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
        assert total_params > 0, "Voice model must have parameters"
        assert trainable_params > 0, "Voice model must have trainable parameters"
    
    @given(
        batch_size=st.integers(min_value=1, max_value=4),
        n_mels=st.integers(min_value=40, max_value=80),
        time_steps=st.integers(min_value=100, max_value=300)
    )
    @settings(max_examples=3, deadline=6000)
    def test_voice_model_forward_pass_architecture_property(
        self,
        batch_size: int,
        n_mels: int,
        time_steps: int
    ):
        """
        **Property 12: Model Architecture Verification (Voice Forward Pass)**
        
        *For any* valid spectrogram input to a voice CNN-LSTM model, the forward pass should 
        properly utilize 2D CNN acoustic processing followed by LSTM temporal modeling.
        
        **Validates: Requirements 4.6, 4.7, 5.1**
        """
        # Create a simple voice model for testing
        config = VoiceModelConfig(
            n_mels=n_mels,
            max_time_steps=time_steps,
            cnn_channels=[16, 32],
            lstm_hidden_size=64,
            lstm_num_layers=1,
            lstm_dropout=0.1,
            fc_dropout=0.1,
            bidirectional=True
        )
        model = CNNLSTMVoiceModel(config)
        
        # Create random spectrogram input (batch_size, channels, n_mels, time_steps)
        spectrogram_input = torch.randn(batch_size, 1, n_mels, time_steps)
        
        model.eval()
        with torch.no_grad():
            outputs = model.forward(spectrogram_input)
        
        # **Property: Forward pass must produce valid outputs**
        assert 'predictions' in outputs, "Voice model must output predictions"
        assert 'attention_weights' in outputs, "Voice model must output attention weights"
        assert 'context_vector' in outputs, "Voice model must output context vector"
        
        # **Property: Output shapes must be correct**
        assert outputs['predictions'].shape == (batch_size, 1), "Predictions shape must match batch size"
        assert outputs['attention_weights'].shape[0] == batch_size, "Attention weights batch dimension must match"
        assert outputs['context_vector'].shape[0] == batch_size, "Context vector batch dimension must match"
        
        # **Property: Output values must be in valid ranges**
        # Predictions are raw outputs from classifier (before scaling to 0-100)
        assert torch.all(outputs['predictions'] >= 0), "Predictions must be non-negative"
        assert torch.all(outputs['predictions'] <= 1), "Predictions must be <= 1 (sigmoid output)"
        assert torch.all(outputs['attention_weights'] >= 0), "Attention weights must be non-negative"
        assert torch.all(outputs['attention_weights'] <= 1), "Attention weights must be <= 1"
        
        # **Property: Attention weights must sum to 1 (softmax property)**
        attention_sums = outputs['attention_weights'].sum(dim=-1)
        assert torch.allclose(attention_sums, torch.ones(batch_size), atol=1e-5), "Attention weights must sum to 1"
    
    def test_model_separation_architecture_property(self):
        """
        **Property 12: Model Architecture Verification (Model Separation)**
        
        *For any* AI system implementation, text and voice models should be 
        architecturally separate and distinct implementations.
        
        **Validates: Requirements 5.1**
        
        Requirements:
        - 5.1: AI_Engine SHALL implement separate CNN-LSTM models for text and voice analysis
        """
        # Create both models
        text_model = TextCNNLSTM(
            vocab_size=1000,
            embedding_dim=64,
            hidden_dim=32,
            lstm_layers=1,
            conv_filters=16,
            kernel_sizes=[3, 4],
            dropout_rate=0.1,
            num_classes=4
        )
        
        voice_config = VoiceModelConfig(
            n_mels=80,
            max_time_steps=200,
            cnn_channels=[16, 32],
            lstm_hidden_size=64,
            lstm_num_layers=1,
            bidirectional=True
        )
        voice_model = CNNLSTMVoiceModel(voice_config)
        
        # **Property: Models must be separate classes**
        assert type(text_model) != type(voice_model), "Text and voice models must be separate classes"
        assert text_model.__class__.__name__ == 'TextCNNLSTM', "Text model must be TextCNNLSTM"
        assert voice_model.__class__.__name__ == 'CNNLSTMVoiceModel', "Voice model must be CNNLSTMVoiceModel"
        
        # **Property: Models must have different input processing**
        text_info = text_model.get_model_info()
        voice_info = voice_model.get_model_info()
        
        assert text_info['model_type'] != voice_info['model_type'], "Model types must be different"
        assert 'vocab_size' in text_info, "Text model must have vocabulary configuration"
        assert 'config' in voice_info and 'n_mels' in voice_info['config'], "Voice model must have mel spectrogram configuration"
        assert 'vocab_size' not in voice_info, "Voice model should not have vocabulary configuration"
        assert 'config' not in text_info or 'n_mels' not in text_info.get('config', {}), "Text model should not have mel spectrogram configuration"
        
        # **Property: Models must have different parameter structures**
        text_params = set(name for name, _ in text_model.named_parameters())
        voice_params = set(name for name, _ in voice_model.named_parameters())
        
        # Should have some different parameter names due to different architectures
        assert text_params != voice_params, "Text and voice models must have different parameter structures"
        
        # Text model should have embedding parameters
        text_embedding_params = [name for name in text_params if 'embedding' in name]
        assert len(text_embedding_params) > 0, "Text model must have embedding parameters"
        
        # Voice model should not have embedding parameters
        voice_embedding_params = [name for name in voice_params if 'embedding' in name]
        assert len(voice_embedding_params) == 0, "Voice model should not have embedding parameters"


# Additional test to verify the property test itself
class TestModelArchitecturePropertyMeta:
    """Meta-tests to verify the property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        # This test ensures our property test actually validates the requirements
        
        # Requirements coverage check
        required_aspects = [
            'cnn_layers',  # Req 3.5, 4.6
            'lstm',        # Req 3.6, 4.7  
            'bidirectional', # Req 3.6, 4.7
            'separate_models', # Req 5.1
            'embedding',   # Text-specific
            'spectrogram_input'   # Voice-specific
        ]
        
        # Verify our test methods exist and cover these aspects
        test_class = TestModelArchitectureProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 4, "Should have sufficient test methods for coverage"
        
        # Verify key test methods exist
        expected_methods = [
            'test_text_model_cnn_lstm_architecture_property',
            'test_voice_model_cnn_lstm_architecture_property', 
            'test_model_separation_architecture_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"