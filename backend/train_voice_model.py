"""
Training script for Voice CNN-LSTM Depression Analysis Model.

This script trains the hybrid CNN-LSTM model on voice/audio data for depression detection.
It includes audio preprocessing, spectrogram generation, training loop, validation, and model checkpointing.
"""

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, random_split
import numpy as np
import pandas as pd
import librosa
from pathlib import Path
import json
import argparse
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import structlog
from tqdm import tqdm

from app.models.voice_model import (
    CNNLSTMVoiceModel,
    VoiceModelConfig,
    create_voice_model,
    save_voice_model
)

logger = structlog.get_logger()


class VoiceDepressionDataset(Dataset):
    """Dataset for voice-based depression analysis."""
    
    def __init__(
        self,
        audio_paths: List[str],
        scores: List[float],
        n_mels: int = 128,
        max_time_steps: int = 200,
        sample_rate: int = 16000
    ):
        self.audio_paths = audio_paths
        self.scores = scores
        self.n_mels = n_mels
        self.max_time_steps = max_time_steps
        self.sample_rate = sample_rate
    
    def __len__(self) -> int:
        return len(self.audio_paths)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        audio_path = self.audio_paths[idx]
        score = self.scores[idx]
        
        # Load and process audio
        spectrogram = self._load_and_process_audio(audio_path)
        
        return {
            'spectrogram': torch.tensor(spectrogram, dtype=torch.float32),
            'depression_score': torch.tensor(score / 100.0, dtype=torch.float32)  # Normalize to 0-1
        }
    
    def _load_and_process_audio(self, audio_path: str) -> np.ndarray:
        """Load audio file and convert to mel spectrogram."""
        try:
            # Load audio
            audio, sr = librosa.load(audio_path, sr=self.sample_rate)
            
            # Generate mel spectrogram
            mel_spec = librosa.feature.melspectrogram(
                y=audio,
                sr=sr,
                n_mels=self.n_mels,
                n_fft=2048,
                hop_length=512
            )
            
            # Convert to log scale (dB)
            mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)
            
            # Normalize
            mel_spec_db = (mel_spec_db - mel_spec_db.mean()) / (mel_spec_db.std() + 1e-8)
            
            # Pad or truncate to fixed length
            if mel_spec_db.shape[1] < self.max_time_steps:
                pad_width = self.max_time_steps - mel_spec_db.shape[1]
                mel_spec_db = np.pad(mel_spec_db, ((0, 0), (0, pad_width)), mode='constant')
            else:
                mel_spec_db = mel_spec_db[:, :self.max_time_steps]
            
            # Add channel dimension: (1, n_mels, time_steps)
            mel_spec_db = mel_spec_db[np.newaxis, :, :]
            
            return mel_spec_db
            
        except Exception as e:
            logger.error(f"Error processing audio {audio_path}: {e}")
            # Return zeros if audio processing fails
            return np.zeros((1, self.n_mels, self.max_time_steps), dtype=np.float32)


def load_data(data_path: str) -> Tuple[List[str], List[float]]:
    """
    Load training data from CSV file.
    
    Expected CSV format:
    audio_path,depression_score
    /path/to/audio1.wav,65.5
    """
    df = pd.read_csv(data_path)
    
    audio_paths = df['audio_path'].tolist()
    scores = df['depression_score'].tolist()
    
    logger.info(f"Loaded {len(audio_paths)} samples from {data_path}")
    
    return audio_paths, scores


def create_sample_data(output_path: str, audio_dir: str, num_samples: int = 100):
    """Create sample training data manifest."""
    np.random.seed(42)
    
    audio_dir_path = Path(audio_dir)
    audio_files = list(audio_dir_path.glob('*.wav'))
    
    if not audio_files:
        logger.warning(f"No audio files found in {audio_dir}")
        # Create dummy data
        data = []
        for i in range(num_samples):
            data.append({
                'audio_path': f'dummy_audio_{i}.wav',
                'depression_score': np.random.uniform(0, 100)
            })
    else:
        data = []
        for i in range(min(num_samples, len(audio_files))):
            audio_file = audio_files[i % len(audio_files)]
            score = np.random.uniform(0, 100)
            data.append({
                'audio_path': str(audio_file),
                'depression_score': score
            })
    
    df = pd.DataFrame(data)
    df.to_csv(output_path, index=False)
    logger.info(f"Created sample data manifest with {len(data)} samples at {output_path}")


def train_epoch(
    model: CNNLSTMVoiceModel,
    dataloader: DataLoader,
    optimizer: optim.Optimizer,
    criterion: nn.Module,
    device: torch.device,
    epoch: int
) -> Dict[str, float]:
    """Train for one epoch."""
    model.train()
    
    total_loss = 0.0
    num_batches = 0
    
    progress_bar = tqdm(dataloader, desc=f"Epoch {epoch}")
    
    for batch in progress_bar:
        spectrograms = batch['spectrogram'].to(device)
        target_scores = batch['depression_score'].to(device)
        
        # Forward pass
        optimizer.zero_grad()
        outputs = model(spectrograms)
        
        # Get predictions (already normalized 0-1)
        pred_scores = outputs['predictions'].squeeze(-1)
        
        # Calculate loss
        loss = criterion(pred_scores, target_scores)
        
        # Backward pass
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()
        
        # Track metrics
        total_loss += loss.item()
        num_batches += 1
        
        progress_bar.set_postfix({'loss': f'{loss.item():.4f}'})
    
    return {
        'loss': total_loss / num_batches
    }


def validate(
    model: CNNLSTMVoiceModel,
    dataloader: DataLoader,
    criterion: nn.Module,
    device: torch.device
) -> Dict[str, float]:
    """Validate the model."""
    model.eval()
    
    total_loss = 0.0
    total_mae = 0.0
    num_batches = 0
    
    with torch.no_grad():
        for batch in dataloader:
            spectrograms = batch['spectrogram'].to(device)
            target_scores = batch['depression_score'].to(device)
            
            # Forward pass
            outputs = model(spectrograms)
            pred_scores = outputs['predictions'].squeeze(-1)
            
            # Calculate loss
            loss = criterion(pred_scores, target_scores)
            
            # Calculate MAE
            mae = torch.abs(pred_scores - target_scores).mean()
            
            # Track metrics
            total_loss += loss.item()
            total_mae += mae.item()
            num_batches += 1
    
    return {
        'loss': total_loss / num_batches,
        'mae': total_mae / num_batches
    }


def main():
    parser = argparse.ArgumentParser(description='Train Voice CNN-LSTM Model')
    parser.add_argument('--data_path', type=str, default='data/voice_training_data.csv',
                        help='Path to training data CSV manifest')
    parser.add_argument('--audio_dir', type=str, default='data/audio',
                        help='Directory containing audio files')
    parser.add_argument('--output_dir', type=str, default='models/voice',
                        help='Output directory for model checkpoints')
    parser.add_argument('--epochs', type=int, default=100,
                        help='Number of training epochs')
    parser.add_argument('--batch_size', type=int, default=16,
                        help='Batch size')
    parser.add_argument('--learning_rate', type=float, default=0.0001,
                        help='Learning rate')
    parser.add_argument('--val_split', type=float, default=0.2,
                        help='Validation split ratio')
    parser.add_argument('--n_mels', type=int, default=128,
                        help='Number of mel frequency bins')
    parser.add_argument('--max_time_steps', type=int, default=200,
                        help='Maximum time steps in spectrogram')
    parser.add_argument('--create_sample_data', action='store_true',
                        help='Create sample training data manifest')
    
    args = parser.parse_args()
    
    # Setup
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    logger.info(f"Using device: {device}")
    
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Create sample data if requested
    if args.create_sample_data:
        data_dir = Path(args.data_path).parent
        data_dir.mkdir(parents=True, exist_ok=True)
        create_sample_data(args.data_path, args.audio_dir, num_samples=100)
    
    # Load data
    audio_paths, scores = load_data(args.data_path)
    
    # Create dataset
    dataset = VoiceDepressionDataset(
        audio_paths,
        scores,
        n_mels=args.n_mels,
        max_time_steps=args.max_time_steps
    )
    
    # Split into train and validation
    val_size = int(len(dataset) * args.val_split)
    train_size = len(dataset) - val_size
    train_dataset, val_dataset = random_split(dataset, [train_size, val_size])
    
    # Create dataloaders
    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=0  # Set to 0 for Windows compatibility
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=0
    )
    
    logger.info(f"Train samples: {train_size}, Val samples: {val_size}")
    
    # Create model
    config = VoiceModelConfig(
        n_mels=args.n_mels,
        max_time_steps=args.max_time_steps,
        cnn_channels=[32, 64, 128],
        lstm_hidden_size=256,
        lstm_num_layers=2,
        lstm_dropout=0.3,
        bidirectional=True,
        fc_hidden_sizes=[512, 256, 128],
        fc_dropout=0.2
    )
    
    model = create_voice_model(config)
    model = model.to(device)
    
    logger.info(f"Model created with {sum(p.numel() for p in model.parameters())} parameters")
    
    # Loss function
    criterion = nn.MSELoss()
    
    # Optimizer
    optimizer = optim.Adam(model.parameters(), lr=args.learning_rate, weight_decay=1e-5)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(
        optimizer,
        mode='min',
        factor=0.5,
        patience=10,
        verbose=True
    )
    
    # Training loop
    best_val_loss = float('inf')
    training_history = []
    
    for epoch in range(1, args.epochs + 1):
        logger.info(f"\nEpoch {epoch}/{args.epochs}")
        
        # Train
        train_metrics = train_epoch(model, train_loader, optimizer, criterion, device, epoch)
        
        # Validate
        val_metrics = validate(model, val_loader, criterion, device)
        
        # Log metrics
        logger.info(
            f"Train Loss: {train_metrics['loss']:.4f}, "
            f"Val Loss: {val_metrics['loss']:.4f}, "
            f"Val MAE: {val_metrics['mae']:.4f}"
        )
        
        # Save history
        training_history.append({
            'epoch': epoch,
            'train': train_metrics,
            'val': val_metrics
        })
        
        # Learning rate scheduling
        scheduler.step(val_metrics['loss'])
        
        # Save best model
        if val_metrics['loss'] < best_val_loss:
            best_val_loss = val_metrics['loss']
            checkpoint_path = str(output_dir / 'best_model.pt')
            save_voice_model(
                model,
                checkpoint_path,
                epoch=epoch,
                metrics=val_metrics
            )
            logger.info(f"Saved best model to {checkpoint_path}")
        
        # Save checkpoint every 20 epochs
        if epoch % 20 == 0:
            checkpoint_path = str(output_dir / f'checkpoint_epoch_{epoch}.pt')
            save_voice_model(model, checkpoint_path, epoch=epoch, metrics=val_metrics)
    
    # Save training history
    history_path = output_dir / 'training_history.json'
    with open(history_path, 'w') as f:
        json.dump(training_history, f, indent=2)
    
    logger.info(f"\nTraining completed! Best validation loss: {best_val_loss:.4f}")
    logger.info(f"Model saved to {output_dir}")


if __name__ == '__main__':
    main()
