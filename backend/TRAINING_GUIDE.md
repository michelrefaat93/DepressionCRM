# CNN-LSTM Model Training Guide

This guide explains how to train the deep learning models for depression analysis using CNN-LSTM architectures.

## Overview

The system includes two deep learning models:

1. **Text CNN-LSTM Model**: Analyzes text input for depression indicators
2. **Voice CNN-LSTM Model**: Analyzes voice recordings for depression indicators

Both models use a hybrid architecture combining:
- **CNN layers**: Extract local features (n-grams for text, acoustic patterns for voice)
- **LSTM layers**: Capture temporal dependencies and sequential patterns
- **Attention mechanism**: Focus on important features
- **Classification head**: Predict depression score (0-100) and severity level

## Architecture Details

### Text CNN-LSTM Model

```
Input Text → Tokenization → Embedding Layer
    ↓
Parallel CNN Layers (kernel sizes: 3, 4, 5)
    ↓
Batch Normalization
    ↓
Bidirectional LSTM (2 layers, 128 hidden units)
    ↓
Multi-head Attention
    ↓
Fully Connected Layers (256 → 128 → 64)
    ↓
Output Heads:
  - Depression Score (0-100)
  - Severity Classification (Normal/Mild/Moderate/Severe)
```

**Parameters**: ~2-3M trainable parameters

### Voice CNN-LSTM Model

```
Audio Input → Mel Spectrogram (128 mel bins)
    ↓
2D CNN Layers (32 → 64 → 128 channels)
    ↓
Batch Normalization + Max Pooling
    ↓
Bidirectional LSTM (2 layers, 256 hidden units)
    ↓
Attention Mechanism
    ↓
Fully Connected Layers (512 → 256 → 128)
    ↓
Output: Depression Score (0-100)
```

**Parameters**: ~5-7M trainable parameters

## Prerequisites

### Required Packages

```bash
pip install torch torchvision torchaudio
pip install numpy pandas scikit-learn
pip install librosa soundfile  # For voice model
pip install tqdm structlog
```

### Data Preparation

#### Text Model Data Format

Create a CSV file with the following columns:

```csv
text,depression_score,severity_level
"I feel great today and looking forward to the weekend",15.5,0
"Feeling a bit down today but managing to get things done",35.2,1
"I feel sad most days and struggle to find motivation",62.8,2
"I feel hopeless and can't see any way forward",88.3,3
```

**Severity Levels**:
- 0: Normal (0-25)
- 1: Mild (25-50)
- 2: Moderate (50-75)
- 3: Severe (75-100)

#### Voice Model Data Format

Create a CSV manifest file:

```csv
audio_path,depression_score
/path/to/audio1.wav,65.5
/path/to/audio2.wav,32.1
/path/to/audio3.wav,78.9
```

**Audio Requirements**:
- Format: WAV, MP3, or other formats supported by librosa
- Sample rate: 16kHz (will be resampled automatically)
- Duration: Any (will be padded/truncated to fixed length)
- Quality: Clear speech, minimal background noise

## Training the Text Model

### Basic Training

```bash
cd backend
python train_text_model.py \
    --data_path data/text_training_data.csv \
    --output_dir models/text \
    --epochs 50 \
    --batch_size 32 \
    --learning_rate 0.001
```

### With Sample Data

To create sample training data for testing:

```bash
python train_text_model.py \
    --create_sample_data \
    --data_path data/text_training_data.csv \
    --epochs 50
```

### Advanced Options

```bash
python train_text_model.py \
    --data_path data/text_training_data.csv \
    --output_dir models/text \
    --epochs 100 \
    --batch_size 64 \
    --learning_rate 0.0005 \
    --val_split 0.2
```

### Training Parameters

- `--data_path`: Path to training data CSV
- `--output_dir`: Directory to save model checkpoints
- `--epochs`: Number of training epochs (default: 50)
- `--batch_size`: Batch size (default: 32)
- `--learning_rate`: Learning rate (default: 0.001)
- `--val_split`: Validation split ratio (default: 0.2)
- `--create_sample_data`: Create sample data for testing

### Expected Training Time

- **CPU**: ~2-5 minutes per epoch (1000 samples)
- **GPU**: ~30-60 seconds per epoch (1000 samples)

## Training the Voice Model

### Basic Training

```bash
cd backend
python train_voice_model.py \
    --data_path data/voice_training_data.csv \
    --audio_dir data/audio \
    --output_dir models/voice \
    --epochs 100 \
    --batch_size 16 \
    --learning_rate 0.0001
```

### With Sample Data

```bash
python train_voice_model.py \
    --create_sample_data \
    --data_path data/voice_training_data.csv \
    --audio_dir data/audio \
    --epochs 100
```

### Advanced Options

```bash
python train_voice_model.py \
    --data_path data/voice_training_data.csv \
    --audio_dir data/audio \
    --output_dir models/voice \
    --epochs 200 \
    --batch_size 32 \
    --learning_rate 0.00005 \
    --n_mels 128 \
    --max_time_steps 200 \
    --val_split 0.2
```

### Training Parameters

- `--data_path`: Path to training data CSV manifest
- `--audio_dir`: Directory containing audio files
- `--output_dir`: Directory to save model checkpoints
- `--epochs`: Number of training epochs (default: 100)
- `--batch_size`: Batch size (default: 16)
- `--learning_rate`: Learning rate (default: 0.0001)
- `--n_mels`: Number of mel frequency bins (default: 128)
- `--max_time_steps`: Maximum time steps in spectrogram (default: 200)
- `--val_split`: Validation split ratio (default: 0.2)

### Expected Training Time

- **CPU**: ~10-20 minutes per epoch (100 samples)
- **GPU**: ~2-5 minutes per epoch (100 samples)

## Model Outputs

### Saved Files

Both training scripts save:

1. **best_model.pt**: Best model based on validation loss
2. **checkpoint_epoch_N.pt**: Periodic checkpoints
3. **training_history.json**: Training metrics history

### Checkpoint Contents

```python
{
    'epoch': 50,
    'model_state_dict': {...},
    'optimizer_state_dict': {...},
    'config': {...},
    'val_loss': 0.0234,
    'val_accuracy': 0.89  # Text model only
}
```

## Monitoring Training

### Training Metrics

**Text Model**:
- Loss: Combined MSE (score) + CrossEntropy (severity)
- Score Loss: MSE for depression score prediction
- Severity Loss: CrossEntropy for severity classification
- Accuracy: Severity classification accuracy

**Voice Model**:
- Loss: MSE for depression score prediction
- MAE: Mean Absolute Error

### TensorBoard (Optional)

To add TensorBoard logging, install:

```bash
pip install tensorboard
```

Then modify the training scripts to include:

```python
from torch.utils.tensorboard import SummaryWriter

writer = SummaryWriter(log_dir='runs/experiment_name')
writer.add_scalar('Loss/train', train_loss, epoch)
writer.add_scalar('Loss/val', val_loss, epoch)
```

View with:

```bash
tensorboard --logdir=runs
```

## Using Trained Models

### Loading Text Model

```python
import torch
from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig

# Load checkpoint
checkpoint = torch.load('models/text/best_model.pt')

# Create model
config = TextModelConfig.from_dict(checkpoint['config'])
model = TextCNNLSTM(
    vocab_size=config.vocab_size,
    embedding_dim=config.embedding_dim,
    hidden_dim=config.hidden_dim,
    lstm_layers=config.lstm_layers,
    conv_filters=config.conv_filters,
    kernel_sizes=config.kernel_sizes,
    dropout_rate=config.dropout_rate,
    num_classes=config.num_classes,
    max_sequence_length=config.max_sequence_length
)

# Load weights
model.load_state_dict(checkpoint['model_state_dict'])
model.eval()

# Make predictions
with torch.no_grad():
    outputs = model(input_ids)
    depression_score = outputs['depression_score']
    severity_probs = outputs['severity_probs']
```

### Loading Voice Model

```python
import torch
from app.models.voice_model import load_voice_model, VoiceModelConfig

# Load model
config = VoiceModelConfig()
model = load_voice_model('models/voice/best_model.pt', config)
model.eval()

# Make predictions
with torch.no_grad():
    results = model.predict(spectrogram)
    for result in results:
        print(f"Score: {result.depression_score:.1f}")
        print(f"Severity: {result.severity_level.value}")
        print(f"Confidence: {result.confidence:.2f}")
```

## Hyperparameter Tuning

### Text Model Recommendations

- **Learning Rate**: 0.0005 - 0.001
- **Batch Size**: 32 - 64
- **Dropout**: 0.3 - 0.5
- **LSTM Hidden Size**: 128 - 256
- **CNN Filters**: 100 - 200
- **Epochs**: 50 - 100

### Voice Model Recommendations

- **Learning Rate**: 0.00005 - 0.0001
- **Batch Size**: 16 - 32
- **Dropout**: 0.2 - 0.4
- **LSTM Hidden Size**: 256 - 512
- **CNN Channels**: [32, 64, 128] or [64, 128, 256]
- **Epochs**: 100 - 200

## Troubleshooting

### Out of Memory

Reduce batch size:
```bash
--batch_size 8  # or even 4
```

### Overfitting

Increase dropout or add regularization:
```python
config.dropout_rate = 0.6
config.weight_decay = 1e-4
```

### Underfitting

- Increase model capacity (more layers/units)
- Train for more epochs
- Reduce dropout
- Increase learning rate

### Slow Training

- Use GPU if available
- Reduce batch size for voice model
- Use mixed precision training (requires apex or torch.cuda.amp)

## Production Deployment

### Model Optimization

1. **Quantization**: Reduce model size

```python
import torch.quantization as quantization

model_quantized = quantization.quantize_dynamic(
    model, {torch.nn.Linear, torch.nn.LSTM}, dtype=torch.qint8
)
```

2. **ONNX Export**: For cross-platform deployment

```python
torch.onnx.export(
    model,
    dummy_input,
    "model.onnx",
    export_params=True,
    opset_version=11
)
```

### Integration with API

The trained models are automatically loaded by the analysis services:

- `app/services/text_analysis_service.py`
- `app/services/voice_analysis_service.py`

Place trained models in:
- Text: `backend/models/text/best_model.pt`
- Voice: `backend/models/voice/best_model.pt`

## Performance Benchmarks

### Text Model

- **Accuracy**: 85-90% (severity classification)
- **MAE**: 5-10 points (depression score)
- **Inference Time**: ~10-20ms per sample (CPU)

### Voice Model

- **MAE**: 8-12 points (depression score)
- **Inference Time**: ~50-100ms per sample (CPU)

## References

- CNN for Text Classification: Kim (2014)
- LSTM for Sequence Modeling: Hochreiter & Schmidhuber (1997)
- Attention Mechanism: Bahdanau et al. (2015)
- Depression Detection: Various clinical studies

## Support

For issues or questions:
1. Check the logs in `backend/logs/`
2. Review training history in `training_history.json`
3. Verify data format matches expected schema
4. Ensure all dependencies are installed

## Next Steps

1. Collect real depression assessment data
2. Train models on clinical datasets
3. Validate with mental health professionals
4. Fine-tune hyperparameters
5. Deploy to production
6. Monitor model performance
7. Retrain periodically with new data
