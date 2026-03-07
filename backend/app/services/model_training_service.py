"""
Model Training Infrastructure for Depression Analysis CRM.

This service provides comprehensive model training capabilities for both text and voice
analysis models, including data splitting, training loops, evaluation metrics calculation,
and model performance monitoring.
"""

import os
import json
import uuid
import asyncio
from typing import Dict, Any, List, Optional, Tuple, Union, Callable
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader, random_split
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, roc_auc_score
from sklearn.model_selection import train_test_split
import structlog

try:
    from app.models.text_model import CNNLSTMTextModel, TextModelConfig, create_text_model
except ImportError:
    # Text model not available yet - will be created later
    CNNLSTMTextModel = None
    TextModelConfig = None
    create_text_model = None

try:
    from app.models.voice_model import CNNLSTMVoiceModel, VoiceModelConfig, create_voice_model
except ImportError:
    # Voice model not available yet - will be created later
    CNNLSTMVoiceModel = None
    VoiceModelConfig = None
    create_voice_model = None
from app.core.config import settings
from app.core.database import get_db
try:
    from app.models.database import ModelVersion, TrainingSession, TrainingMetrics
except ImportError:
    # Database models not available yet - will be created later
    ModelVersion = None
    TrainingSession = None
    TrainingMetrics = None
from sqlalchemy.orm import Session

logger = structlog.get_logger()


@dataclass
class TrainingConfig:
    """Configuration for model training."""
    model_type: str  # 'text' or 'voice'
    batch_size: int = 32
    learning_rate: float = 0.001
    num_epochs: int = 100
    early_stopping_patience: int = 10
    validation_split: float = 0.2
    test_split: float = 0.1
    random_seed: int = 42
    device: str = "auto"
    save_best_model: bool = True
    save_checkpoints: bool = True
    checkpoint_frequency: int = 10
    gradient_clipping: float = 1.0
    weight_decay: float = 0.0001
    scheduler_type: str = "reduce_on_plateau"  # 'reduce_on_plateau', 'cosine', 'step'
    scheduler_params: Dict[str, Any] = None


@dataclass
class TrainingMetricsData:
    """Training metrics for a single epoch."""
    epoch: int
    train_loss: float
    train_accuracy: float
    val_loss: float
    val_accuracy: float
    val_precision: float
    val_recall: float
    val_f1: float
    val_auc: float
    learning_rate: float
    timestamp: datetime


@dataclass
class TrainingResults:
    """Complete training results."""
    session_id: str
    model_type: str
    config: TrainingConfig
    metrics_history: List[TrainingMetricsData]
    best_epoch: int
    best_val_loss: float
    best_val_accuracy: float
    final_test_metrics: Dict[str, float]
    model_path: str
    training_duration: float
    total_parameters: int
    trainable_parameters: int
    created_at: datetime


class DepressionDataset(Dataset):
    """Dataset class for depression analysis data."""
    
    def __init__(
        self,
        features: List[np.ndarray],
        labels: List[float],
        model_type: str = "text"
    ):
        self.features = features
        self.labels = labels
        self.model_type = model_type
        
        # Convert labels to binary classification (0: normal/mild, 1: moderate/severe)
        # Assuming depression scores 0-100, threshold at 50
        self.binary_labels = [1 if label >= 50 else 0 for label in labels]
    
    def __len__(self) -> int:
        return len(self.features)
    
    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        feature = self.features[idx]
        label = self.binary_labels[idx]
        
        # Convert to tensors
        if self.model_type == "text":
            # Text features are token sequences
            feature_tensor = torch.LongTensor(feature)
        else:
            # Voice features are spectrograms or MFCC
            feature_tensor = torch.FloatTensor(feature)
        
        label_tensor = torch.FloatTensor([label])
        
        return feature_tensor, label_tensor


class EarlyStopping:
    """Early stopping utility to prevent overfitting."""
    
    def __init__(self, patience: int = 10, min_delta: float = 0.001):
        self.patience = patience
        self.min_delta = min_delta
        self.counter = 0
        self.best_loss = float('inf')
        self.early_stop = False
    
    def __call__(self, val_loss: float) -> bool:
        if val_loss < self.best_loss - self.min_delta:
            self.best_loss = val_loss
            self.counter = 0
        else:
            self.counter += 1
            if self.counter >= self.patience:
                self.early_stop = True
        
        return self.early_stop


class ModelTrainingService:
    """
    Comprehensive model training service for depression analysis models.
    
    Handles data splitting, training loops, evaluation metrics calculation,
    model versioning, and performance monitoring.
    """
    
    def __init__(self, config: TrainingConfig):
        self.config = config
        
        # Device selection
        if config.device == "auto":
            self.device = torch.device("cuda" if torch.cuda.is_available() and settings.USE_GPU else "cpu")
        else:
            self.device = torch.device(config.device)
        
        # Set random seeds for reproducibility
        torch.manual_seed(config.random_seed)
        np.random.seed(config.random_seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed(config.random_seed)
        
        # Training state
        self.model: Optional[Union[CNNLSTMTextModel, CNNLSTMVoiceModel]] = None
        self.optimizer: Optional[optim.Optimizer] = None
        self.scheduler: Optional[Any] = None
        self.criterion: Optional[nn.Module] = None
        self.early_stopping: Optional[EarlyStopping] = None
        
        # Results tracking
        self.session_id = str(uuid.uuid4())
        self.metrics_history: List[TrainingMetricsData] = []
        self.best_epoch = 0
        self.best_val_loss = float('inf')
        self.best_model_state = None
        
        logger.info(
            "Model training service initialized",
            session_id=self.session_id,
            model_type=config.model_type,
            device=str(self.device)
        )
    
    def prepare_data_splits(
        self,
        features: List[np.ndarray],
        labels: List[float]
    ) -> Tuple[DataLoader, DataLoader, DataLoader]:
        """
        Split data into train/validation/test sets and create data loaders.
        
        Args:
            features: List of feature arrays
            labels: List of depression scores
            
        Returns:
            Tuple of (train_loader, val_loader, test_loader)
        """
        logger.info("Preparing data splits", total_samples=len(features))
        
        # First split: separate test set
        train_val_features, test_features, train_val_labels, test_labels = train_test_split(
            features, labels,
            test_size=self.config.test_split,
            random_state=self.config.random_seed,
            stratify=[1 if label >= 50 else 0 for label in labels]  # Stratify by binary labels
        )
        
        # Second split: separate train and validation
        val_size = self.config.validation_split / (1 - self.config.test_split)
        train_features, val_features, train_labels, val_labels = train_test_split(
            train_val_features, train_val_labels,
            test_size=val_size,
            random_state=self.config.random_seed,
            stratify=[1 if label >= 50 else 0 for label in train_val_labels]
        )
        
        # Create datasets
        train_dataset = DepressionDataset(train_features, train_labels, self.config.model_type)
        val_dataset = DepressionDataset(val_features, val_labels, self.config.model_type)
        test_dataset = DepressionDataset(test_features, test_labels, self.config.model_type)
        
        # Create data loaders
        train_loader = DataLoader(
            train_dataset,
            batch_size=self.config.batch_size,
            shuffle=True,
            num_workers=0,  # Set to 0 for Windows compatibility
            pin_memory=torch.cuda.is_available()
        )
        
        val_loader = DataLoader(
            val_dataset,
            batch_size=self.config.batch_size,
            shuffle=False,
            num_workers=0,
            pin_memory=torch.cuda.is_available()
        )
        
        test_loader = DataLoader(
            test_dataset,
            batch_size=self.config.batch_size,
            shuffle=False,
            num_workers=0,
            pin_memory=torch.cuda.is_available()
        )
        
        logger.info(
            "Data splits prepared",
            train_samples=len(train_dataset),
            val_samples=len(val_dataset),
            test_samples=len(test_dataset)
        )
        
        return train_loader, val_loader, test_loader
    
    def initialize_model(self, model_config: Optional[Dict[str, Any]] = None) -> None:
        """
        Initialize the model based on configuration.
        
        Args:
            model_config: Optional model-specific configuration
        """
        if self.config.model_type == "text":
            if create_text_model is None:
                raise ImportError("Text model not available. Please implement app.models.text_model first.")
            config = TextModelConfig(**(model_config or {}))
            self.model = create_text_model(config)
        elif self.config.model_type == "voice":
            if create_voice_model is None:
                raise ImportError("Voice model not available. Please implement app.models.voice_model first.")
            config = VoiceModelConfig(**(model_config or {}))
            self.model = create_voice_model(config)
        else:
            raise ValueError(f"Unsupported model type: {self.config.model_type}")
        
        self.model.to(self.device)
        
        # Count parameters
        total_params = sum(p.numel() for p in self.model.parameters())
        trainable_params = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        
        logger.info(
            "Model initialized",
            model_type=self.config.model_type,
            total_parameters=total_params,
            trainable_parameters=trainable_params
        )
    
    def initialize_training_components(self) -> None:
        """Initialize optimizer, scheduler, criterion, and early stopping."""
        if self.model is None:
            raise ValueError("Model must be initialized before training components")
        
        # Initialize optimizer
        self.optimizer = optim.Adam(
            self.model.parameters(),
            lr=self.config.learning_rate,
            weight_decay=self.config.weight_decay
        )
        
        # Initialize scheduler
        scheduler_params = self.config.scheduler_params or {}
        if self.config.scheduler_type == "reduce_on_plateau":
            self.scheduler = optim.lr_scheduler.ReduceLROnPlateau(
                self.optimizer,
                mode='min',
                factor=scheduler_params.get('factor', 0.5),
                patience=scheduler_params.get('patience', 5),
                verbose=True
            )
        elif self.config.scheduler_type == "cosine":
            self.scheduler = optim.lr_scheduler.CosineAnnealingLR(
                self.optimizer,
                T_max=self.config.num_epochs,
                eta_min=scheduler_params.get('eta_min', 1e-6)
            )
        elif self.config.scheduler_type == "step":
            self.scheduler = optim.lr_scheduler.StepLR(
                self.optimizer,
                step_size=scheduler_params.get('step_size', 30),
                gamma=scheduler_params.get('gamma', 0.1)
            )
        
        # Initialize criterion
        self.criterion = nn.BCELoss()
        
        # Initialize early stopping
        self.early_stopping = EarlyStopping(
            patience=self.config.early_stopping_patience
        )
        
        logger.info("Training components initialized")
    
    def train_epoch(self, train_loader: DataLoader) -> Tuple[float, float]:
        """
        Train the model for one epoch.
        
        Args:
            train_loader: Training data loader
            
        Returns:
            Tuple of (average_loss, accuracy)
        """
        self.model.train()
        total_loss = 0.0
        correct_predictions = 0
        total_samples = 0
        
        for batch_idx, (features, labels) in enumerate(train_loader):
            features = features.to(self.device)
            labels = labels.to(self.device)
            
            # Zero gradients
            self.optimizer.zero_grad()
            
            # Forward pass
            outputs = self.model(features)
            
            # Handle different output formats
            if isinstance(outputs, dict):
                predictions = outputs['predictions']
            else:
                predictions = outputs
            
            # Ensure predictions are the right shape
            if predictions.dim() > 1:
                predictions = predictions.squeeze()
            
            # Calculate loss
            # Ensure both predictions and labels are 1D tensors
            if predictions.dim() == 0:
                predictions = predictions.unsqueeze(0)
            if labels.dim() > 1:
                labels = labels.squeeze(-1)  # Only squeeze the last dimension
            
            loss = self.criterion(predictions, labels)
            
            # Backward pass
            loss.backward()
            
            # Gradient clipping
            if self.config.gradient_clipping > 0:
                torch.nn.utils.clip_grad_norm_(
                    self.model.parameters(),
                    self.config.gradient_clipping
                )
            
            # Update weights
            self.optimizer.step()
            
            # Track metrics
            total_loss += loss.item()
            predicted_labels = (predictions > 0.5).float()
            correct_predictions += (predicted_labels == labels).sum().item()
            total_samples += labels.size(0)
        
        avg_loss = total_loss / len(train_loader)
        accuracy = correct_predictions / total_samples
        
        return avg_loss, accuracy
    
    def evaluate_model(self, data_loader: DataLoader) -> Dict[str, float]:
        """
        Evaluate the model on a dataset.
        
        Args:
            data_loader: Data loader for evaluation
            
        Returns:
            Dictionary of evaluation metrics
        """
        self.model.eval()
        total_loss = 0.0
        all_predictions = []
        all_labels = []
        all_probabilities = []
        
        with torch.no_grad():
            for features, labels in data_loader:
                features = features.to(self.device)
                labels = labels.to(self.device)
                
                # Forward pass
                outputs = self.model(features)
                
                # Handle different output formats
                if isinstance(outputs, dict):
                    predictions = outputs['predictions']
                else:
                    predictions = outputs
                
                # Ensure predictions are the right shape
                if predictions.dim() > 1:
                    predictions = predictions.squeeze()
                
                # Calculate loss
                # Ensure both predictions and labels are 1D tensors
                if predictions.dim() == 0:
                    predictions = predictions.unsqueeze(0)
                if labels.dim() > 1:
                    labels = labels.squeeze(-1)  # Only squeeze the last dimension
                
                loss = self.criterion(predictions, labels)
                total_loss += loss.item()
                
                # Store predictions and labels
                predicted_labels = (predictions > 0.5).float()
                all_predictions.extend(predicted_labels.cpu().numpy())
                all_labels.extend(labels.cpu().numpy())
                all_probabilities.extend(predictions.cpu().numpy())
        
        # Calculate metrics
        avg_loss = total_loss / len(data_loader)
        accuracy = accuracy_score(all_labels, all_predictions)
        precision, recall, f1, _ = precision_recall_fscore_support(
            all_labels, all_predictions, average='binary', zero_division=0
        )
        
        # Calculate AUC if we have both classes
        try:
            auc = roc_auc_score(all_labels, all_probabilities)
        except ValueError:
            auc = 0.0  # Handle case where only one class is present
        
        return {
            'loss': avg_loss,
            'accuracy': accuracy,
            'precision': precision,
            'recall': recall,
            'f1': f1,
            'auc': auc
        }
    
    def save_checkpoint(self, epoch: int, is_best: bool = False) -> str:
        """
        Save model checkpoint.
        
        Args:
            epoch: Current epoch number
            is_best: Whether this is the best model so far
            
        Returns:
            Path to saved checkpoint
        """
        # Create checkpoints directory
        checkpoint_dir = Path(settings.MODEL_PATH) / "checkpoints" / self.session_id
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        
        # Prepare checkpoint data
        checkpoint = {
            'epoch': epoch,
            'model_state_dict': self.model.state_dict(),
            'optimizer_state_dict': self.optimizer.state_dict(),
            'scheduler_state_dict': self.scheduler.state_dict() if self.scheduler else None,
            'config': asdict(self.config),
            'session_id': self.session_id,
            'metrics_history': [asdict(m) for m in self.metrics_history],
            'best_val_loss': self.best_val_loss,
            'model_info': {
                'type': self.config.model_type,
                'version': f"{self.session_id}_{epoch}",
                'created_at': datetime.utcnow().isoformat()
            }
        }
        
        # Save checkpoint
        if is_best:
            checkpoint_path = checkpoint_dir / "best_model.pth"
        else:
            checkpoint_path = checkpoint_dir / f"checkpoint_epoch_{epoch}.pth"
        
        torch.save(checkpoint, checkpoint_path)
        
        logger.info(
            "Checkpoint saved",
            epoch=epoch,
            path=str(checkpoint_path),
            is_best=is_best
        )
        
        return str(checkpoint_path)
    
    async def train_model(
        self,
        train_loader: DataLoader,
        val_loader: DataLoader,
        progress_callback: Optional[Callable[[int, Dict[str, float]], None]] = None
    ) -> None:
        """
        Train the model with the provided data loaders.
        
        Args:
            train_loader: Training data loader
            val_loader: Validation data loader
            progress_callback: Optional callback for progress updates
        """
        logger.info("Starting model training", num_epochs=self.config.num_epochs)
        
        for epoch in range(self.config.num_epochs):
            epoch_start_time = datetime.utcnow()
            
            # Training phase
            train_loss, train_accuracy = self.train_epoch(train_loader)
            
            # Validation phase
            val_metrics = self.evaluate_model(val_loader)
            
            # Update learning rate scheduler
            if self.scheduler:
                if self.config.scheduler_type == "reduce_on_plateau":
                    self.scheduler.step(val_metrics['loss'])
                else:
                    self.scheduler.step()
            
            # Get current learning rate
            current_lr = self.optimizer.param_groups[0]['lr']
            
            # Create metrics for this epoch
            epoch_metrics = TrainingMetricsData(
                epoch=epoch + 1,
                train_loss=train_loss,
                train_accuracy=train_accuracy,
                val_loss=val_metrics['loss'],
                val_accuracy=val_metrics['accuracy'],
                val_precision=val_metrics['precision'],
                val_recall=val_metrics['recall'],
                val_f1=val_metrics['f1'],
                val_auc=val_metrics['auc'],
                learning_rate=current_lr,
                timestamp=epoch_start_time
            )
            
            self.metrics_history.append(epoch_metrics)
            
            # Check if this is the best model
            is_best = val_metrics['loss'] < self.best_val_loss
            if is_best:
                self.best_val_loss = val_metrics['loss']
                self.best_epoch = epoch + 1
                self.best_model_state = self.model.state_dict().copy()
                
                if self.config.save_best_model:
                    self.save_checkpoint(epoch + 1, is_best=True)
            
            # Save regular checkpoints
            if self.config.save_checkpoints and (epoch + 1) % self.config.checkpoint_frequency == 0:
                self.save_checkpoint(epoch + 1, is_best=False)
            
            # Progress callback
            if progress_callback:
                progress_callback(epoch + 1, {
                    'train_loss': train_loss,
                    'train_accuracy': train_accuracy,
                    'val_loss': val_metrics['loss'],
                    'val_accuracy': val_metrics['accuracy'],
                    'val_f1': val_metrics['f1'],
                    'learning_rate': current_lr
                })
            
            # Log progress
            logger.info(
                "Epoch completed",
                epoch=epoch + 1,
                train_loss=train_loss,
                train_accuracy=train_accuracy,
                val_loss=val_metrics['loss'],
                val_accuracy=val_metrics['accuracy'],
                val_f1=val_metrics['f1'],
                learning_rate=current_lr,
                is_best=is_best
            )
            
            # Early stopping check
            if self.early_stopping(val_metrics['loss']):
                logger.info("Early stopping triggered", epoch=epoch + 1)
                break
        
        # Load best model state
        if self.best_model_state is not None:
            self.model.load_state_dict(self.best_model_state)
            logger.info("Loaded best model state", best_epoch=self.best_epoch)
    
    async def train_and_evaluate(
        self,
        features: List[np.ndarray],
        labels: List[float],
        model_config: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable[[int, Dict[str, float]], None]] = None
    ) -> TrainingResults:
        """
        Complete training and evaluation pipeline.
        
        Args:
            features: List of feature arrays
            labels: List of depression scores
            model_config: Optional model-specific configuration
            progress_callback: Optional callback for progress updates
            
        Returns:
            TrainingResults with complete training information
        """
        training_start_time = datetime.utcnow()
        
        try:
            # Prepare data splits
            train_loader, val_loader, test_loader = self.prepare_data_splits(features, labels)
            
            # Initialize model and training components
            self.initialize_model(model_config)
            self.initialize_training_components()
            
            # Train the model
            await self.train_model(train_loader, val_loader, progress_callback)
            
            # Final evaluation on test set
            test_metrics = self.evaluate_model(test_loader)
            
            # Calculate training duration
            training_duration = (datetime.utcnow() - training_start_time).total_seconds()
            
            # Count model parameters
            total_params = sum(p.numel() for p in self.model.parameters())
            trainable_params = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
            
            # Save final model
            final_model_path = self.save_checkpoint(self.best_epoch, is_best=True)
            
            # Create training results
            results = TrainingResults(
                session_id=self.session_id,
                model_type=self.config.model_type,
                config=self.config,
                metrics_history=self.metrics_history,
                best_epoch=self.best_epoch,
                best_val_loss=self.best_val_loss,
                best_val_accuracy=max(m.val_accuracy for m in self.metrics_history),
                final_test_metrics=test_metrics,
                model_path=final_model_path,
                training_duration=training_duration,
                total_parameters=total_params,
                trainable_parameters=trainable_params,
                created_at=training_start_time
            )
            
            logger.info(
                "Training completed successfully",
                session_id=self.session_id,
                best_epoch=self.best_epoch,
                best_val_accuracy=results.best_val_accuracy,
                test_accuracy=test_metrics['accuracy'],
                test_f1=test_metrics['f1'],
                training_duration=training_duration
            )
            
            return results
            
        except Exception as e:
            logger.error("Training failed", session_id=self.session_id, error=str(e))
            raise


# Global training service management
_active_training_sessions: Dict[str, ModelTrainingService] = {}


def create_training_session(config: TrainingConfig) -> str:
    """
    Create a new training session.
    
    Args:
        config: Training configuration
        
    Returns:
        Session ID
    """
    service = ModelTrainingService(config)
    session_id = service.session_id
    _active_training_sessions[session_id] = service
    
    logger.info("Training session created", session_id=session_id)
    return session_id


def get_training_session(session_id: str) -> Optional[ModelTrainingService]:
    """Get an active training session by ID."""
    return _active_training_sessions.get(session_id)


def remove_training_session(session_id: str) -> None:
    """Remove a training session from active sessions."""
    if session_id in _active_training_sessions:
        del _active_training_sessions[session_id]
        logger.info("Training session removed", session_id=session_id)


def get_active_sessions() -> List[str]:
    """Get list of active training session IDs."""
    return list(_active_training_sessions.keys())