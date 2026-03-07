"""
Training script for Text CNN-LSTM Depression Analysis Model.

This script trains the hybrid CNN-LSTM model on text data for depression detection.
It includes data loading, preprocessing, training loop, validation, and model checkpointing.
"""

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, random_split
import numpy as np
import pandas as pd
from pathlib import Path
import json
import argparse
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import structlog
from tqdm import tqdm

from app.models.text_cnn_lstm import TextCNNLSTM, TextModelConfig, create_text_model

logger = structlog.get_logger()


class DepressionTextDataset(Dataset):
    """Dataset for depression text analysis."""
    
    def __init__(
        self,
        texts: List[str],
        scores: List[float],
        severities: List[int],
        tokenizer,
        max_length: int = 150
    ):
        self.texts = texts
        self.scores = scores
        self.severities = severities
        self.tokenizer = tokenizer
        self.max_length = max_length
    
    def __len__(self) -> int:
        return len(self.texts)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        text = self.texts[idx]
        score = self.scores[idx]
        severity = self.severities[idx]
        
        # Tokenize text
        tokens = self.tokenizer(text, self.max_length)
        
        return {
            'input_ids': torch.tensor(tokens, dtype=torch.long),
            'depression_score': torch.tensor(score / 100.0, dtype=torch.float32),  # Normalize to 0-1
            'severity_label': torch.tensor(severity, dtype=torch.long)
        }


class SimpleTokenizer:
    """Simple word-level tokenizer."""
    
    def __init__(self, vocab_size: int = 20000):
        self.vocab_size = vocab_size
        self.word2idx = {'<PAD>': 0, '<UNK>': 1}
        self.idx2word = {0: '<PAD>',  1: '<UNK>'}
        self.word_counts = {}
    
    def build_vocab(self, texts: List[str]):
        """Build vocabulary from texts."""
        for text in texts:
            words = text.lower().split()
            for word in words:
                self.word_counts[word] = self.word_counts.get(word, 0) + 1
        
        # Sort by frequency and take top vocab_size - 2 (excluding PAD and UNK)
        sorted_words = sorted(self.word_counts.items(), key=lambda x: x[1], reverse=True)
        top_words = sorted_words[:self.vocab_size - 2]
        
        for idx, (word, _) in enumerate(top_words, start=2):
            self.word2idx[word] = idx
            self.idx2word[idx] = word
        
        logger.info(f"Vocabulary built with {len(self.word2idx)} words")
    
    def __call__(self, text: str, max_length: int) -> List[int]:
        """Tokenize text to indices."""
        words = text.lower().split()
        tokens = [self.word2idx.get(word, 1) for word in words]  # 1 is <UNK>
        
        # Pad or truncate
        if len(tokens) < max_length:
            tokens += [0] * (max_length - len(tokens))
        else:
            tokens = tokens[:max_length]
        
        return tokens


def load_data(data_path: str) -> Tuple[List[str], List[float], List[int]]:
    """
    Load training data from CSV file.
    
    Expected CSV format:
    text,depression_score,severity_level
    "I feel sad...",65,2
    
    Severity levels: 0=Normal, 1=Mild, 2=Moderate, 3=Severe
    """
    df = pd.read_csv(data_path)
    
    texts = df['text'].tolist()
    scores = df['depression_score'].tolist()
    severities = df['severity_level'].tolist()
    
    logger.info(f"Loaded {len(texts)} samples from {data_path}")
    
    return texts, scores, severities


def create_sample_data(output_path: str, num_samples: int = 1000):
    """Create sample training data for demonstration."""
    np.random.seed(42)
    
    # Sample texts with different depression indicators
    normal_texts = [
        "I feel great today and looking forward to the weekend",
        "Had a productive day at work and enjoyed dinner with friends",
        "Excited about my new project and feeling motivated",
    ]
    
    mild_texts = [
        "Feeling a bit down today but managing to get things done",
        "Sometimes I feel tired but I'm okay overall",
        "Had some sad moments but also good ones",
    ]
    
    moderate_texts = [
        "I feel sad most days and struggle to find motivation",
        "Everything feels difficult and I'm tired all the time",
        "I don't enjoy things like I used to and feel empty",
    ]
    
    severe_texts = [
        "I feel hopeless and can't see any way forward",
        "Nothing matters anymore and I feel completely worthless",
        "I can't function and everything feels overwhelming and dark",
    ]
    
    data = []
    
    for _ in range(num_samples):
        severity = np.random.choice([0, 1, 2, 3], p=[0.4, 0.3, 0.2, 0.1])
        
        if severity == 0:
            text = np.random.choice(normal_texts)
            score = np.random.uniform(0, 25)
        elif severity == 1:
            text = np.random.choice(mild_texts)
            score = np.random.uniform(25, 50)
        elif severity == 2:
            text = np.random.choice(moderate_texts)
            score = np.random.uniform(50, 75)
        else:
            text = np.random.choice(severe_texts)
            score = np.random.uniform(75, 100)
        
        data.append({
            'text': text,
            'depression_score': score,
            'severity_level': severity
        })
    
    df = pd.DataFrame(data)
    df.to_csv(output_path, index=False)
    logger.info(f"Created sample data with {num_samples} samples at {output_path}")


def train_epoch(
    model: TextCNNLSTM,
    dataloader: DataLoader,
    optimizer: optim.Optimizer,
    criterion_score: nn.Module,
    criterion_severity: nn.Module,
    device: torch.device,
    epoch: int
) -> Dict[str, float]:
    """Train for one epoch."""
    model.train()
    
    total_loss = 0.0
    total_score_loss = 0.0
    total_severity_loss = 0.0
    num_batches = 0
    
    progress_bar = tqdm(dataloader, desc=f"Epoch {epoch}")
    
    for batch in progress_bar:
        input_ids = batch['input_ids'].to(device)
        target_scores = batch['depression_score'].to(device)
        target_severities = batch['severity_label'].to(device)
        
        # Forward pass
        optimizer.zero_grad()
        outputs = model(input_ids)
        
        # Calculate losses
        pred_scores = outputs['depression_score'] / 100.0  # Normalize to 0-1
        score_loss = criterion_score(pred_scores, target_scores)
        
        severity_loss = criterion_severity(outputs['severity_logits'], target_severities)
        
        # Combined loss
        loss = score_loss + severity_loss
        
        # Backward pass
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()
        
        # Track metrics
        total_loss += loss.item()
        total_score_loss += score_loss.item()
        total_severity_loss += severity_loss.item()
        num_batches += 1
        
        progress_bar.set_postfix({
            'loss': f'{loss.item():.4f}',
            'score_loss': f'{score_loss.item():.4f}',
            'sev_loss': f'{severity_loss.item():.4f}'
        })
    
    return {
        'loss': total_loss / num_batches,
        'score_loss': total_score_loss / num_batches,
        'severity_loss': total_severity_loss / num_batches
    }


def validate(
    model: TextCNNLSTM,
    dataloader: DataLoader,
    criterion_score: nn.Module,
    criterion_severity: nn.Module,
    device: torch.device
) -> Dict[str, float]:
    """Validate the model."""
    model.eval()
    
    total_loss = 0.0
    total_score_loss = 0.0
    total_severity_loss = 0.0
    correct_severity = 0
    total_samples = 0
    
    with torch.no_grad():
        for batch in dataloader:
            input_ids = batch['input_ids'].to(device)
            target_scores = batch['depression_score'].to(device)
            target_severities = batch['severity_label'].to(device)
            
            # Forward pass
            outputs = model(input_ids)
            
            # Calculate losses
            pred_scores = outputs['depression_score'] / 100.0
            score_loss = criterion_score(pred_scores, target_scores)
            severity_loss = criterion_severity(outputs['severity_logits'], target_severities)
            loss = score_loss + severity_loss
            
            # Track metrics
            total_loss += loss.item()
            total_score_loss += score_loss.item()
            total_severity_loss += severity_loss.item()
            
            # Accuracy
            pred_severities = torch.argmax(outputs['severity_probs'], dim=1)
            correct_severity += (pred_severities == target_severities).sum().item()
            total_samples += target_severities.size(0)
    
    num_batches = len(dataloader)
    accuracy = correct_severity / total_samples if total_samples > 0 else 0.0
    
    return {
        'loss': total_loss / num_batches,
        'score_loss': total_score_loss / num_batches,
        'severity_loss': total_severity_loss / num_batches,
        'accuracy': accuracy
    }


def main():
    parser = argparse.ArgumentParser(description='Train Text CNN-LSTM Model')
    parser.add_argument('--data_path', type=str, default='data/text_training_data.csv',
                        help='Path to training data CSV')
    parser.add_argument('--output_dir', type=str, default='models/text',
                        help='Output directory for model checkpoints')
    parser.add_argument('--epochs', type=int, default=50,
                        help='Number of training epochs')
    parser.add_argument('--batch_size', type=int, default=32,
                        help='Batch size')
    parser.add_argument('--learning_rate', type=float, default=0.001,
                        help='Learning rate')
    parser.add_argument('--val_split', type=float, default=0.2,
                        help='Validation split ratio')
    parser.add_argument('--create_sample_data', action='store_true',
                        help='Create sample training data')
    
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
        create_sample_data(args.data_path, num_samples=1000)
    
    # Load data
    texts, scores, severities = load_data(args.data_path)
    
    # Build tokenizer
    tokenizer = SimpleTokenizer(vocab_size=20000)
    tokenizer.build_vocab(texts)
    
    # Create dataset
    dataset = DepressionTextDataset(texts, scores, severities, tokenizer, max_length=150)
    
    # Split into train and validation
    val_size = int(len(dataset) * args.val_split)
    train_size = len(dataset) - val_size
    train_dataset, val_dataset = random_split(dataset, [train_size, val_size])
    
    # Create dataloaders
    train_loader = DataLoader(train_dataset, batch_size=args.batch_size, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=args.batch_size, shuffle=False)
    
    logger.info(f"Train samples: {train_size}, Val samples: {val_size}")
    
    # Create model
    config = TextModelConfig(
        vocab_size=len(tokenizer.word2idx),
        embedding_dim=300,
        hidden_dim=128,
        lstm_layers=2,
        conv_filters=100,
        kernel_sizes=[3, 4, 5],
        dropout_rate=0.5,
        num_classes=4,
        max_sequence_length=150,
        learning_rate=args.learning_rate,
        batch_size=args.batch_size
    )
    
    model = create_text_model(config, device)
    
    # Loss functions
    criterion_score = nn.MSELoss()
    criterion_severity = nn.CrossEntropyLoss()
    
    # Optimizer
    optimizer = optim.Adam(model.parameters(), lr=args.learning_rate, weight_decay=1e-5)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=5)
    
    # Training loop
    best_val_loss = float('inf')
    training_history = []
    
    for epoch in range(1, args.epochs + 1):
        logger.info(f"\nEpoch {epoch}/{args.epochs}")
        
        # Train
        train_metrics = train_epoch(
            model, train_loader, optimizer, criterion_score, criterion_severity, device, epoch
        )
        
        # Validate
        val_metrics = validate(model, val_loader, criterion_score, criterion_severity, device)
        
        # Log metrics
        logger.info(
            f"Train Loss: {train_metrics['loss']:.4f}, "
            f"Val Loss: {val_metrics['loss']:.4f}, "
            f"Val Accuracy: {val_metrics['accuracy']:.4f}"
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
            checkpoint_path = output_dir / 'best_model.pt'
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'config': config.to_dict(),
                'tokenizer_vocab': tokenizer.word2idx,
                'val_loss': val_metrics['loss'],
                'val_accuracy': val_metrics['accuracy']
            }, checkpoint_path)
            logger.info(f"Saved best model to {checkpoint_path}")
        
        # Save checkpoint every 10 epochs
        if epoch % 10 == 0:
            checkpoint_path = output_dir / f'checkpoint_epoch_{epoch}.pt'
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'config': config.to_dict(),
                'tokenizer_vocab': tokenizer.word2idx
            }, checkpoint_path)
    
    # Save training history
    history_path = output_dir / 'training_history.json'
    with open(history_path, 'w') as f:
        json.dump(training_history, f, indent=2)
    
    logger.info(f"\nTraining completed! Best validation loss: {best_val_loss:.4f}")
    logger.info(f"Model saved to {output_dir}")


if __name__ == '__main__':
    main()
