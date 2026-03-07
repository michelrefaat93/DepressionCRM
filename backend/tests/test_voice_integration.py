"""
Integration tests for voice model with audio preprocessing.

This module tests the integration between the audio preprocessing service
and the CNN-LSTM voice model to ensure they work together correctly.
"""

import pytest
import torch
import numpy as np
from typing import Dict, Any

from app.models.voice_model import (
    CNNLSTMVoiceModel,
    VoiceModelConfig,
    create_voice_model
)
from app.services.audio_preprocessing_service import (
    AudioPreprocessingService,
    get_audio_preprocessing_service
)


class TestVoiceModelIntegration:
    """Test integration between voice model and audio preprocessing."""
    
    def test_model_with_preprocessed_features(self):
        """Test that voice model can process features from audio preprocessing service."""
        # Create audio preprocessing service
        audio_service = AudioPreprocessingService(
            target_sample_rate=16000,
            n_mfcc=13,
            n_mels=128,
            max_duration=30.0,
            min_duration=5.0
        )
        
        # Create voice model with matching configuration
        config = VoiceModelConfig(
            n_mels=128,
            n_mfcc=13,
            max_time_steps=200
        )
        model = create_voice_model(config)
        
        # Generate synthetic audio data (10 seconds at 16kHz)
        duration = 10.0
        sample_rate = 16000
        num_samples = int(duration * sample_rate)
        
        # Create realistic audio signal with speech-like characteristics
        t = np.linspace(0, duration, num_samples)
        # Fundamental frequency around 150 Hz (typical for speech)
        f0 = 150
        # Add harmonics and noise to simulate speech
        audio_data = (
            0.3 * np.sin(2 * np.pi * f0 * t) +
            0.2 * np.sin(2 * np.pi * 2 * f0 * t) +
            0.1 * np.sin(2 * np.pi * 3 * f0 * t) +
            0.05 * np.random.randn(num_samples)  # Add noise
        )
        
        # Apply amplitude modulation to simulate speech envelope
        envelope = 0.5 * (1 + np.sin(2 * np.pi * 5 * t))  # 5 Hz modulation
        audio_data = audio_data * envelope
        
        # Preprocess audio
        preprocessed = audio_service.preprocess_audio(audio_data, sample_rate)
        
        # Verify preprocessing worked
        assert preprocessed.features.spectrogram.shape[0] == 128  # n_mels
        assert preprocessed.features.mfcc.shape[0] == 13  # n_mfcc
        
        # Prepare input for model (batch_size=1, channels=1, height=n_mels, width=time_steps)
        spectrogram = preprocessed.features.spectrogram
        
        # Pad or truncate to match model's expected time steps
        if spectrogram.shape[1] > config.max_time_steps:
            spectrogram = spectrogram[:, :config.max_time_steps]
        elif spectrogram.shape[1] < config.max_time_steps:
            padding = config.max_time_steps - spectrogram.shape[1]
            spectrogram = np.pad(spectrogram, ((0, 0), (0, padding)), mode='constant')
        
        # Convert to tensor and add batch dimension
        input_tensor = torch.FloatTensor(spectrogram).unsqueeze(0).unsqueeze(0)
        
        # Test model forward pass
        model.eval()
        with torch.no_grad():
            outputs = model(input_tensor)
            
            # Verify outputs
            assert 'predictions' in outputs
            assert 'attention_weights' in outputs
            assert 'context_vector' in outputs
            
            predictions = outputs['predictions']
            assert predictions.shape == (1, 1)  # batch_size=1, output_dim=1
            assert 0 <= predictions.item() <= 1  # Sigmoid output
        
        # Test model predict method
        results = model.predict(input_tensor)
        
        assert len(results) == 1
        result = results[0]
        
        assert 0 <= result.depression_score <= 100
        assert 0 <= result.confidence <= 1
        assert result.attention_weights is not None
        assert len(result.attention_weights) > 0
    
    def test_model_with_different_audio_lengths(self):
        """Test model with different audio lengths."""
        audio_service = AudioPreprocessingService()
        config = VoiceModelConfig()
        model = create_voice_model(config)
        
        # Test with different audio durations
        durations = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0]
        sample_rate = 16000
        
        for duration in durations:
            num_samples = int(duration * sample_rate)
            
            # Generate synthetic audio
            t = np.linspace(0, duration, num_samples)
            audio_data = 0.5 * np.sin(2 * np.pi * 200 * t) + 0.1 * np.random.randn(num_samples)
            
            # Preprocess
            preprocessed = audio_service.preprocess_audio(audio_data, sample_rate)
            
            # Prepare input
            spectrogram = preprocessed.features.spectrogram
            if spectrogram.shape[1] > config.max_time_steps:
                spectrogram = spectrogram[:, :config.max_time_steps]
            elif spectrogram.shape[1] < config.max_time_steps:
                padding = config.max_time_steps - spectrogram.shape[1]
                spectrogram = np.pad(spectrogram, ((0, 0), (0, padding)), mode='constant')
            
            input_tensor = torch.FloatTensor(spectrogram).unsqueeze(0).unsqueeze(0)
            
            # Test prediction
            results = model.predict(input_tensor)
            
            assert len(results) == 1
            assert 0 <= results[0].depression_score <= 100
            assert 0 <= results[0].confidence <= 1
    
    def test_batch_processing(self):
        """Test model with batch processing."""
        audio_service = AudioPreprocessingService()
        config = VoiceModelConfig()
        model = create_voice_model(config)
        
        batch_size = 3
        duration = 10.0
        sample_rate = 16000
        num_samples = int(duration * sample_rate)
        
        # Generate batch of synthetic audio samples
        batch_spectrograms = []
        
        for i in range(batch_size):
            # Generate different audio for each sample
            t = np.linspace(0, duration, num_samples)
            freq = 150 + i * 50  # Different frequencies
            audio_data = 0.5 * np.sin(2 * np.pi * freq * t) + 0.1 * np.random.randn(num_samples)
            
            # Preprocess
            preprocessed = audio_service.preprocess_audio(audio_data, sample_rate)
            spectrogram = preprocessed.features.spectrogram
            
            # Pad/truncate to match model input size
            if spectrogram.shape[1] > config.max_time_steps:
                spectrogram = spectrogram[:, :config.max_time_steps]
            elif spectrogram.shape[1] < config.max_time_steps:
                padding = config.max_time_steps - spectrogram.shape[1]
                spectrogram = np.pad(spectrogram, ((0, 0), (0, padding)), mode='constant')
            
            batch_spectrograms.append(spectrogram)
        
        # Create batch tensor
        batch_tensor = torch.FloatTensor(np.stack(batch_spectrograms)).unsqueeze(1)
        
        # Test batch prediction
        results = model.predict(batch_tensor)
        
        assert len(results) == batch_size
        
        for result in results:
            assert 0 <= result.depression_score <= 100
            assert 0 <= result.confidence <= 1
            assert result.attention_weights is not None
    
    def test_model_architecture_requirements(self):
        """Test that model meets all architecture requirements."""
        config = VoiceModelConfig()
        model = create_voice_model(config)
        
        # Test CNN layers requirement (Requirements 4.6, 4.7)
        cnn_layers = [layer for layer in model.cnn_extractor.cnn_layers]
        assert len(cnn_layers) > 0
        
        for layer in cnn_layers:
            assert isinstance(layer, torch.nn.Conv2d)  # 2D CNN layers
        
        # Test batch normalization requirement
        bn_layers = [layer for layer in model.cnn_extractor.batch_norm_layers]
        assert len(bn_layers) > 0
        
        for layer in bn_layers:
            assert isinstance(layer, torch.nn.BatchNorm2d)
        
        # Test max pooling requirement
        pool_layers = [layer for layer in model.cnn_extractor.pool_layers]
        assert len(pool_layers) > 0
        
        for layer in pool_layers:
            assert isinstance(layer, torch.nn.MaxPool2d)
        
        # Test bidirectional LSTM requirement (Requirement 5.1)
        assert isinstance(model.lstm_encoder.lstm, torch.nn.LSTM)
        assert model.lstm_encoder.lstm.bidirectional is True
        
        # Test fully connected layers with dropout
        classifier_layers = list(model.classifier.classifier)
        linear_layers = [layer for layer in classifier_layers if isinstance(layer, torch.nn.Linear)]
        dropout_layers = [layer for layer in classifier_layers if isinstance(layer, torch.nn.Dropout)]
        
        assert len(linear_layers) > 0
        assert len(dropout_layers) > 0
        
        # Test output for depression classification
        # Final linear layer should output 1 value (depression score)
        final_linear = linear_layers[-1]
        assert final_linear.out_features == 1
    
    def test_model_performance_requirements(self):
        """Test model performance characteristics."""
        config = VoiceModelConfig()
        model = create_voice_model(config)
        
        # Test model size (should be reasonable for deployment)
        total_params = sum(p.numel() for p in model.parameters())
        trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
        
        # Model should have reasonable number of parameters (not too large)
        assert total_params > 1000  # Should have meaningful complexity
        assert total_params < 50_000_000  # Should not be too large for deployment
        assert trainable_params == total_params  # All parameters should be trainable by default
        
        # Test inference time (should be reasonable)
        import time
        
        batch_size = 1
        input_tensor = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps)
        
        model.eval()
        
        # Warm up
        with torch.no_grad():
            _ = model(input_tensor)
        
        # Time inference
        start_time = time.time()
        with torch.no_grad():
            outputs = model(input_tensor)
        end_time = time.time()
        
        inference_time = end_time - start_time
        
        # Should complete inference quickly (requirement: 10s for voice)
        # In practice, should be much faster than 10s
        assert inference_time < 5.0  # Should be under 5 seconds on CPU
        
        # Verify output format
        assert 'predictions' in outputs
        predictions = outputs['predictions']
        assert predictions.shape == (batch_size, 1)


if __name__ == "__main__":
    pytest.main([__file__])