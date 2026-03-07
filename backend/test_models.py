"""
Test script to verify CNN-LSTM models are working correctly.
"""

import torch
import numpy as np
from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig, create_text_model
from app.models.voice_model import CNNLSTMVoiceModel, VoiceModelConfig, create_voice_model


def test_text_model():
    """Test text CNN-LSTM model."""
    print("\n" + "="*60)
    print("Testing Text CNN-LSTM Model")
    print("="*60)
    
    try:
        # Create model configuration
        config = TextModelConfig(
            vocab_size=20000,
            embedding_dim=300,
            hidden_dim=128,
            lstm_layers=2,
            conv_filters=100,
            kernel_sizes=[3, 4, 5],
            dropout_rate=0.5,
            num_classes=4,
            max_sequence_length=150
        )
        
        # Create model
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        model = create_text_model(config, device)
        
        print(f"\n✓ Model created successfully")
        print(f"  Device: {device}")
        print(f"  Total parameters: {sum(p.numel() for p in model.parameters()):,}")
        print(f"  Trainable parameters: {sum(p.numel() for p in model.parameters() if p.requires_grad):,}")
        
        # Test forward pass
        batch_size = 4
        seq_len = 150
        dummy_input = torch.randint(0, config.vocab_size, (batch_size, seq_len)).to(device)
        
        model.eval()
        with torch.no_grad():
            outputs = model(dummy_input)
        
        print(f"\n✓ Forward pass successful")
        print(f"  Input shape: {dummy_input.shape}")
        print(f"  Depression score shape: {outputs['depression_score'].shape}")
        print(f"  Severity logits shape: {outputs['severity_logits'].shape}")
        print(f"  Severity probs shape: {outputs['severity_probs'].shape}")
        
        # Test prediction
        predictions = model.predict_depression(dummy_input)
        
        print(f"\n✓ Prediction successful")
        print(f"  Number of predictions: {len(predictions['predictions'])}")
        print(f"\n  Sample prediction:")
        sample = predictions['predictions'][0]
        print(f"    Depression score: {sample['depression_score']:.2f}")
        print(f"    Severity: {sample['severity_label']}")
        print(f"    Confidence: {sample['severity_confidence']:.2f}")
        
        print(f"\n✅ Text model test PASSED")
        return True
        
    except Exception as e:
        print(f"\n❌ Text model test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_voice_model():
    """Test voice CNN-LSTM model."""
    print("\n" + "="*60)
    print("Testing Voice CNN-LSTM Model")
    print("="*60)
    
    try:
        # Create model configuration
        config = VoiceModelConfig(
            n_mels=128,
            max_time_steps=200,
            cnn_channels=[32, 64, 128],
            lstm_hidden_size=256,
            lstm_num_layers=2,
            lstm_dropout=0.3,
            bidirectional=True,
            fc_hidden_sizes=[512, 256, 128],
            fc_dropout=0.2
        )
        
        # Create model
        model = create_voice_model(config)
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        model = model.to(device)
        
        print(f"\n✓ Model created successfully")
        print(f"  Device: {device}")
        print(f"  Total parameters: {sum(p.numel() for p in model.parameters()):,}")
        print(f"  Trainable parameters: {sum(p.numel() for p in model.parameters() if p.requires_grad):,}")
        
        # Test forward pass
        batch_size = 4
        dummy_input = torch.randn(batch_size, 1, config.n_mels, config.max_time_steps).to(device)
        
        model.eval()
        with torch.no_grad():
            outputs = model(dummy_input)
        
        print(f"\n✓ Forward pass successful")
        print(f"  Input shape: {dummy_input.shape}")
        print(f"  Predictions shape: {outputs['predictions'].shape}")
        print(f"  Attention weights shape: {outputs['attention_weights'].shape}")
        print(f"  Context vector shape: {outputs['context_vector'].shape}")
        
        # Test prediction
        results = model.predict(dummy_input)
        
        print(f"\n✓ Prediction successful")
        print(f"  Number of predictions: {len(results)}")
        print(f"\n  Sample prediction:")
        sample = results[0]
        print(f"    Depression score: {sample.depression_score:.2f}")
        print(f"    Severity: {sample.severity_level.value}")
        print(f"    Confidence: {sample.confidence:.2f}")
        
        # Test model info
        model_info = model.get_model_info()
        print(f"\n✓ Model info retrieved")
        print(f"  Model type: {model_info['model_type']}")
        print(f"  CNN output features: {model_info['cnn_output_features']}")
        print(f"  LSTM output size: {model_info['lstm_output_size']}")
        
        print(f"\n✅ Voice model test PASSED")
        return True
        
    except Exception as e:
        print(f"\n❌ Voice model test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all model tests."""
    print("\n" + "="*60)
    print("CNN-LSTM Model Testing Suite")
    print("="*60)
    
    # Check PyTorch
    print(f"\nPyTorch version: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"CUDA version: {torch.version.cuda}")
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    
    # Run tests
    results = []
    
    text_passed = test_text_model()
    results.append(("Text Model", text_passed))
    
    voice_passed = test_voice_model()
    results.append(("Voice Model", voice_passed))
    
    # Summary
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)
    
    for model_name, passed in results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{model_name}: {status}")
    
    all_passed = all(passed for _, passed in results)
    
    if all_passed:
        print("\n🎉 All tests passed! Models are ready for training.")
        print("\nNext steps:")
        print("  1. Run: python quick_train.py --quick")
        print("  2. Or see TRAINING_GUIDE.md for detailed instructions")
    else:
        print("\n⚠️  Some tests failed. Please check the errors above.")
        return 1
    
    return 0


if __name__ == '__main__':
    exit(main())
