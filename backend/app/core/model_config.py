"""
Model configuration management for Depression Analysis CRM.

This module provides configuration classes and utilities for managing
AI model configurations, hyperparameters, and training settings.
"""

from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path

from app.core.config import settings


class ActivationFunction(str, Enum):
    """Supported activation functions."""
    RELU = "relu"
    TANH = "tanh"
    SIGMOID = "sigmoid"
    GELU = "gelu"
    SWISH = "swish"


class OptimizerType(str, Enum):
    """Supported optimizer types."""
    ADAM = "adam"
    ADAMW = "adamw"
    SGD = "sgd"
    RMSPROP = "rmsprop"


class LossFunction(str, Enum):
    """Supported loss functions."""
    CROSS_ENTROPY = "cross_entropy"
    BINARY_CROSS_ENTROPY = "binary_cross_entropy"
    MSE = "mse"
    MAE = "mae"
    FOCAL = "focal"


@dataclass
class TextModelConfig:
    """Configuration for text analysis models."""
    
    # Model architecture
    vocab_size: int = 20000
    embedding_dim: int = 300
    max_sequence_length: int = 150
    
    # CNN layers
    cnn_filters: List[int] = field(default_factory=lambda: [100, 100, 100])
    kernel_sizes: List[int] = field(default_factory=lambda: [3, 4, 5])
    cnn_dropout: float = 0.3
    
    # LSTM layers
    lstm_hidden_size: int = 128
    lstm_num_layers: int = 2
    lstm_dropout: float = 0.3
    bidirectional: bool = True
    
    # Dense layers
    dense_hidden_sizes: List[int] = field(default_factory=lambda: [256, 128])
    dense_dropout: float = 0.5
    
    # Output
    num_classes: int = 4  # Normal, Mild, Moderate, Severe
    activation: ActivationFunction = ActivationFunction.RELU
    
    # Training
    learning_rate: float = 0.001
    batch_size: int = 32
    epochs: int = 100
    optimizer: OptimizerType = OptimizerType.ADAM
    loss_function: LossFunction = LossFunction.CROSS_ENTROPY
    weight_decay: float = 0.01
    
    # Regularization
    l1_lambda: float = 0.0
    l2_lambda: float = 0.01
    gradient_clip_norm: float = 1.0
    
    # Early stopping
    early_stopping_patience: int = 10
    early_stopping_min_delta: float = 0.001
    
    # Data augmentation
    use_data_augmentation: bool = True
    augmentation_probability: float = 0.3
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Enum):
                result[key] = value.value
            elif isinstance(value, list):
                result[key] = value.copy()
            else:
                result[key] = value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TextModelConfig':
        """Create from dictionary."""
        # Convert enum strings back to enums
        if 'activation' in data:
            data['activation'] = ActivationFunction(data['activation'])
        if 'optimizer' in data:
            data['optimizer'] = OptimizerType(data['optimizer'])
        if 'loss_function' in data:
            data['loss_function'] = LossFunction(data['loss_function'])
        
        return cls(**data)


@dataclass
class VoiceModelConfig:
    """Configuration for voice analysis models."""
    
    # Audio processing
    sample_rate: int = 16000
    n_mfcc: int = 13
    n_fft: int = 2048
    hop_length: int = 512
    win_length: int = 2048
    
    # Feature extraction
    include_delta: bool = True
    include_delta_delta: bool = True
    feature_normalize: bool = True
    
    # Spectrogram
    n_mels: int = 128
    fmin: float = 0.0
    fmax: Optional[float] = None
    
    # CNN layers (2D for spectrograms)
    cnn_channels: List[int] = field(default_factory=lambda: [32, 64, 128])
    cnn_kernel_sizes: List[tuple] = field(default_factory=lambda: [(3, 3), (3, 3), (3, 3)])
    cnn_strides: List[tuple] = field(default_factory=lambda: [(1, 1), (2, 2), (2, 2)])
    cnn_padding: List[tuple] = field(default_factory=lambda: [(1, 1), (1, 1), (1, 1)])
    cnn_dropout: float = 0.3
    
    # Batch normalization
    use_batch_norm: bool = True
    
    # LSTM layers
    lstm_hidden_size: int = 256
    lstm_num_layers: int = 2
    lstm_dropout: float = 0.3
    bidirectional: bool = True
    
    # Dense layers
    dense_hidden_sizes: List[int] = field(default_factory=lambda: [512, 256])
    dense_dropout: float = 0.5
    
    # Output
    num_classes: int = 4  # Normal, Mild, Moderate, Severe
    activation: ActivationFunction = ActivationFunction.RELU
    
    # Training
    learning_rate: float = 0.0001
    batch_size: int = 16
    epochs: int = 150
    optimizer: OptimizerType = OptimizerType.ADAMW
    loss_function: LossFunction = LossFunction.CROSS_ENTROPY
    weight_decay: float = 0.01
    
    # Regularization
    l1_lambda: float = 0.0
    l2_lambda: float = 0.01
    gradient_clip_norm: float = 1.0
    
    # Early stopping
    early_stopping_patience: int = 15
    early_stopping_min_delta: float = 0.001
    
    # Data augmentation
    use_data_augmentation: bool = True
    time_stretch_factor: float = 0.1
    pitch_shift_steps: int = 2
    noise_factor: float = 0.005
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Enum):
                result[key] = value.value
            elif isinstance(value, list):
                result[key] = value.copy()
            else:
                result[key] = value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'VoiceModelConfig':
        """Create from dictionary."""
        # Convert enum strings back to enums
        if 'activation' in data:
            data['activation'] = ActivationFunction(data['activation'])
        if 'optimizer' in data:
            data['optimizer'] = OptimizerType(data['optimizer'])
        if 'loss_function' in data:
            data['loss_function'] = LossFunction(data['loss_function'])
        
        return cls(**data)


@dataclass
class TrainingConfig:
    """General training configuration."""
    
    # Data splits
    train_split: float = 0.7
    val_split: float = 0.15
    test_split: float = 0.15
    
    # Cross-validation
    use_cross_validation: bool = False
    cv_folds: int = 5
    
    # Checkpointing
    save_checkpoints: bool = True
    checkpoint_frequency: int = 10  # epochs
    keep_best_only: bool = True
    
    # Logging
    log_frequency: int = 100  # steps
    tensorboard_logging: bool = True
    wandb_logging: bool = False
    
    # Hardware
    use_mixed_precision: bool = True
    num_workers: int = 4
    pin_memory: bool = True
    
    # Reproducibility
    random_seed: int = 42
    deterministic: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return self.__dict__.copy()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TrainingConfig':
        """Create from dictionary."""
        return cls(**data)


class ModelConfigManager:
    """Manager for model configurations."""
    
    def __init__(self):
        self.config_dir = Path(settings.MODEL_PATH) / "configs"
        self.config_dir.mkdir(parents=True, exist_ok=True)
    
    def save_text_config(self, config: TextModelConfig, name: str) -> Path:
        """
        Save text model configuration.
        
        Args:
            config: Text model configuration
            name: Configuration name
            
        Returns:
            Path: Path to saved configuration file
        """
        config_path = self.config_dir / f"text_{name}.json"
        with open(config_path, 'w') as f:
            json.dump(config.to_dict(), f, indent=2)
        return config_path
    
    def load_text_config(self, name: str) -> TextModelConfig:
        """
        Load text model configuration.
        
        Args:
            name: Configuration name
            
        Returns:
            TextModelConfig: Loaded configuration
            
        Raises:
            FileNotFoundError: If configuration file not found
        """
        config_path = self.config_dir / f"text_{name}.json"
        if not config_path.exists():
            raise FileNotFoundError(f"Text config '{name}' not found")
        
        with open(config_path, 'r') as f:
            data = json.load(f)
        
        return TextModelConfig.from_dict(data)
    
    def save_voice_config(self, config: VoiceModelConfig, name: str) -> Path:
        """
        Save voice model configuration.
        
        Args:
            config: Voice model configuration
            name: Configuration name
            
        Returns:
            Path: Path to saved configuration file
        """
        config_path = self.config_dir / f"voice_{name}.json"
        with open(config_path, 'w') as f:
            json.dump(config.to_dict(), f, indent=2)
        return config_path
    
    def load_voice_config(self, name: str) -> VoiceModelConfig:
        """
        Load voice model configuration.
        
        Args:
            name: Configuration name
            
        Returns:
            VoiceModelConfig: Loaded configuration
            
        Raises:
            FileNotFoundError: If configuration file not found
        """
        config_path = self.config_dir / f"voice_{name}.json"
        if not config_path.exists():
            raise FileNotFoundError(f"Voice config '{name}' not found")
        
        with open(config_path, 'r') as f:
            data = json.load(f)
        
        return VoiceModelConfig.from_dict(data)
    
    def save_training_config(self, config: TrainingConfig, name: str) -> Path:
        """
        Save training configuration.
        
        Args:
            config: Training configuration
            name: Configuration name
            
        Returns:
            Path: Path to saved configuration file
        """
        config_path = self.config_dir / f"training_{name}.json"
        with open(config_path, 'w') as f:
            json.dump(config.to_dict(), f, indent=2)
        return config_path
    
    def load_training_config(self, name: str) -> TrainingConfig:
        """
        Load training configuration.
        
        Args:
            name: Configuration name
            
        Returns:
            TrainingConfig: Loaded configuration
            
        Raises:
            FileNotFoundError: If configuration file not found
        """
        config_path = self.config_dir / f"training_{name}.json"
        if not config_path.exists():
            raise FileNotFoundError(f"Training config '{name}' not found")
        
        with open(config_path, 'r') as f:
            data = json.load(f)
        
        return TrainingConfig.from_dict(data)
    
    def list_configs(self, config_type: str = None) -> List[str]:
        """
        List available configurations.
        
        Args:
            config_type: Filter by type ('text', 'voice', 'training')
            
        Returns:
            List[str]: List of configuration names
        """
        configs = []
        
        for config_file in self.config_dir.glob("*.json"):
            name = config_file.stem
            
            if config_type:
                if name.startswith(f"{config_type}_"):
                    configs.append(name[len(config_type) + 1:])
            else:
                configs.append(name)
        
        return sorted(configs)
    
    def delete_config(self, config_type: str, name: str) -> bool:
        """
        Delete a configuration.
        
        Args:
            config_type: Type of configuration ('text', 'voice', 'training')
            name: Configuration name
            
        Returns:
            bool: True if deleted successfully
        """
        config_path = self.config_dir / f"{config_type}_{name}.json"
        
        if config_path.exists():
            config_path.unlink()
            return True
        
        return False


# Global configuration manager
_config_manager: Optional[ModelConfigManager] = None


def get_config_manager() -> ModelConfigManager:
    """Get the global configuration manager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ModelConfigManager()
    return _config_manager


# Default configurations
def get_default_text_config() -> TextModelConfig:
    """Get default text model configuration."""
    return TextModelConfig()


def get_default_voice_config() -> VoiceModelConfig:
    """Get default voice model configuration."""
    return VoiceModelConfig()


def get_default_training_config() -> TrainingConfig:
    """Get default training configuration."""
    return TrainingConfig()