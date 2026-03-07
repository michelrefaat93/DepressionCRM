"""
Comprehensive tests for the Model Training Service.

This test suite validates the complete model training infrastructure including
data splitting, training loops, evaluation metrics, checkpointing, and
model performance monitoring.
"""

import pytest
import asyncio
import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from app.services.model_training_service import (
    ModelTrainingService,
    TrainingConfig,
    TrainingMetricsData,
    TrainingResults,
    DepressionDataset,
    EarlyStopping,
    create_training_session,
    get_training_session,
    remove_training_session,
    get_active_sessions
)

# Try to import model classes, but handle gracefully if not available
try:
    from app.models.text_model import CNNLSTMTextModel, TextModelConfig
except ImportError:
    CNNLSTMTextModel = None
    TextModelConfig = None

try:
    from app.models.voice_model import CNNLSTMVoiceModel, VoiceModelConfig
except ImportError:
    CNNLSTMVoiceModel = None
    VoiceModelConfig = None


class TestTrainingConfig:
    """Test TrainingConfig dataclass."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = TrainingConfig(model_type="text")
        
        assert config.model_type == "text"
        assert config.batch_size == 32
        assert config.learning_rate == 0.001
        assert config.num_epochs == 100
        assert config.early_stopping_patience == 10
        assert config.validation_split == 0.2
        assert config.test_split == 0.1
        assert config.random_seed == 42
        assert config.device == "auto"
        assert config.save_best_model is True
        assert config.save_checkpoints is True
        assert config.checkpoint_frequency == 10
        assert config.gradient_clipping == 1.0
        assert config.weight_decay == 0.0001
        assert config.scheduler_type == "reduce_on_plateau"
        assert config.scheduler_params is None
    
    def test_custom_config(self):
        """Test custom configuration values."""
        config = TrainingConfig(
            model_type="voice",
            batch_size=64,
            learning_rate=0.01,
            num_epochs=50,
            device="cpu",
            scheduler_type="cosine",
            scheduler_params={"eta_min": 1e-7}
        )
        
        assert config.model_type == "voice"
        assert config.batch_size == 64
        assert config.learning_rate == 0.01
        assert config.num_epochs == 50
        assert config.device == "cpu"
        assert config.scheduler_type == "cosine"
        assert config.scheduler_params == {"eta_min": 1e-7}


class TestTrainingMetricsData:
    """Test TrainingMetricsData dataclass."""
    
    def test_metrics_creation(self):
        """Test metrics data creation."""
        timestamp = datetime.utcnow()
        metrics = TrainingMetricsData(
            epoch=5,
            train_loss=0.5,
            train_accuracy=0.8,
            val_loss=0.6,
            val_accuracy=0.75,
            val_precision=0.77,
            val_recall=0.73,
            val_f1=0.75,
            val_auc=0.82,
            learning_rate=0.001,
            timestamp=timestamp
        )
        
        assert metrics.epoch == 5
        assert metrics.train_loss == 0.5
        assert metrics.train_accuracy == 0.8
        assert metrics.val_loss == 0.6
        assert metrics.val_accuracy == 0.75
        assert metrics.val_precision == 0.77
        assert metrics.val_recall == 0.73
        assert metrics.val_f1 == 0.75
        assert metrics.val_auc == 0.82
        assert metrics.learning_rate == 0.001
        assert metrics.timestamp == timestamp


class TestDepressionDataset:
    """Test DepressionDataset class."""
    
    def test_text_dataset_creation(self):
        """Test text dataset creation and indexing."""
        # Create sample text features (token sequences)
        features = [
            np.array([1, 2, 3, 4, 5]),
            np.array([6, 7, 8, 9, 10]),
            np.array([11, 12, 13, 14, 15])
        ]
        labels = [25.0, 75.0, 45.0]  # Depression scores
        
        dataset = DepressionDataset(features, labels, model_type="text")
        
        assert len(dataset) == 3
        assert dataset.model_type == "text"
        assert dataset.binary_labels == [0, 1, 0]  # Threshold at 50
        
        # Test indexing
        feature_tensor, label_tensor = dataset[0]
        assert isinstance(feature_tensor, torch.LongTensor)
        assert isinstance(label_tensor, torch.FloatTensor)
        assert torch.equal(feature_tensor, torch.LongTensor([1, 2, 3, 4, 5]))
        assert torch.equal(label_tensor, torch.FloatTensor([0]))
    
    def test_voice_dataset_creation(self):
        """Test voice dataset creation and indexing."""
        # Create sample voice features (MFCC)
        features = [
            np.random.randn(100, 13),  # 100 time steps, 13 MFCC coefficients
            np.random.randn(120, 13),
            np.random.randn(80, 13)
        ]
        labels = [30.0, 80.0, 55.0]  # Depression scores
        
        dataset = DepressionDataset(features, labels, model_type="voice")
        
        assert len(dataset) == 3
        assert dataset.model_type == "voice"
        assert dataset.binary_labels == [0, 1, 1]  # Threshold at 50
        
        # Test indexing
        feature_tensor, label_tensor = dataset[1]
        assert isinstance(feature_tensor, torch.FloatTensor)
        assert isinstance(label_tensor, torch.FloatTensor)
        assert feature_tensor.shape == (120, 13)
        assert torch.equal(label_tensor, torch.FloatTensor([1]))
    
    def test_binary_label_conversion(self):
        """Test depression score to binary label conversion."""
        labels = [0.0, 25.0, 49.9, 50.0, 50.1, 75.0, 100.0]
        expected_binary = [0, 0, 0, 1, 1, 1, 1]
        
        dataset = DepressionDataset(
            [np.array([1]) for _ in labels],
            labels,
            model_type="text"
        )
        
        assert dataset.binary_labels == expected_binary


class TestEarlyStopping:
    """Test EarlyStopping utility."""
    
    def test_early_stopping_initialization(self):
        """Test early stopping initialization."""
        early_stopping = EarlyStopping(patience=5, min_delta=0.01)
        
        assert early_stopping.patience == 5
        assert early_stopping.min_delta == 0.01
        assert early_stopping.counter == 0
        assert early_stopping.best_loss == float('inf')
        assert early_stopping.early_stop is False
    
    def test_early_stopping_improvement(self):
        """Test early stopping with loss improvement."""
        early_stopping = EarlyStopping(patience=3, min_delta=0.01)
        
        # Loss improves significantly
        assert early_stopping(1.0) is False
        assert early_stopping.counter == 0
        assert early_stopping.best_loss == 1.0
        
        # Loss improves again
        assert early_stopping(0.8) is False
        assert early_stopping.counter == 0
        assert early_stopping.best_loss == 0.8
    
    def test_early_stopping_no_improvement(self):
        """Test early stopping without improvement."""
        early_stopping = EarlyStopping(patience=2, min_delta=0.01)
        
        # Initial loss
        assert early_stopping(1.0) is False
        
        # No significant improvement
        assert early_stopping(0.995) is False
        assert early_stopping.counter == 1
        
        # Still no improvement - should trigger early stopping now (counter reaches patience)
        assert early_stopping(1.005) is True
        assert early_stopping.counter == 2
        assert early_stopping.early_stop is True
    
    def test_early_stopping_reset_counter(self):
        """Test counter reset on improvement."""
        early_stopping = EarlyStopping(patience=2, min_delta=0.01)
        
        # Initial loss
        early_stopping(1.0)
        
        # No improvement
        early_stopping(0.995)
        assert early_stopping.counter == 1
        
        # Significant improvement resets counter
        early_stopping(0.8)
        assert early_stopping.counter == 0
        assert early_stopping.best_loss == 0.8


class TestModelTrainingService:
    """Test ModelTrainingService class."""
    
    @pytest.fixture
    def text_config(self):
        """Create text training configuration."""
        return TrainingConfig(
            model_type="text",
            batch_size=16,
            num_epochs=5,
            early_stopping_patience=3,
            device="cpu"
        )
    
    @pytest.fixture
    def voice_config(self):
        """Create voice training configuration."""
        return TrainingConfig(
            model_type="voice",
            batch_size=16,
            num_epochs=5,
            early_stopping_patience=3,
            device="cpu"
        )
    
    @pytest.fixture
    def sample_text_data(self):
        """Create sample text training data."""
        # Create sample token sequences
        features = []
        labels = []
        
        for i in range(100):
            # Random token sequence
            seq_length = np.random.randint(20, 100)
            feature = np.random.randint(1, 1000, seq_length)
            features.append(feature)
            
            # Random depression score
            label = np.random.uniform(0, 100)
            labels.append(label)
        
        return features, labels
    
    @pytest.fixture
    def sample_voice_data(self):
        """Create sample voice training data."""
        features = []
        labels = []
        
        for i in range(100):
            # Random MFCC features
            time_steps = np.random.randint(50, 200)
            feature = np.random.randn(time_steps, 13)
            features.append(feature)
            
            # Random depression score
            label = np.random.uniform(0, 100)
            labels.append(label)
        
        return features, labels
    
    def test_service_initialization(self, text_config):
        """Test service initialization."""
        service = ModelTrainingService(text_config)
        
        assert service.config == text_config
        assert service.device.type == "cpu"
        assert service.model is None
        assert service.optimizer is None
        assert service.scheduler is None
        assert service.criterion is None
        assert service.early_stopping is None
        assert len(service.session_id) > 0
        assert service.metrics_history == []
        assert service.best_epoch == 0
        assert service.best_val_loss == float('inf')
        assert service.best_model_state is None
    
    def test_device_selection_auto(self):
        """Test automatic device selection."""
        config = TrainingConfig(model_type="text", device="auto")
        service = ModelTrainingService(config)
        
        # Should select CPU or CUDA based on availability
        assert service.device.type in ["cpu", "cuda"]
    
    def test_device_selection_explicit(self):
        """Test explicit device selection."""
        config = TrainingConfig(model_type="text", device="cpu")
        service = ModelTrainingService(config)
        
        assert service.device.type == "cpu"
    
    def test_prepare_data_splits(self, text_config, sample_text_data):
        """Test data splitting functionality."""
        service = ModelTrainingService(text_config)
        features, labels = sample_text_data
        
        train_loader, val_loader, test_loader = service.prepare_data_splits(features, labels)
        
        # Check data loader types
        assert isinstance(train_loader, DataLoader)
        assert isinstance(val_loader, DataLoader)
        assert isinstance(test_loader, DataLoader)
        
        # Check batch sizes
        assert train_loader.batch_size == text_config.batch_size
        assert val_loader.batch_size == text_config.batch_size
        assert test_loader.batch_size == text_config.batch_size
        
        # Check approximate split sizes
        total_samples = len(features)
        expected_test = int(total_samples * text_config.test_split)
        expected_val = int((total_samples - expected_test) * text_config.validation_split)
        expected_train = total_samples - expected_test - expected_val
        
        # Allow some tolerance due to stratification
        assert abs(len(train_loader.dataset) - expected_train) <= 2
        assert abs(len(val_loader.dataset) - expected_val) <= 2
        assert abs(len(test_loader.dataset) - expected_test) <= 2
    
    @patch('app.services.model_training_service.create_text_model')
    @patch('app.services.model_training_service.TextModelConfig')
    def test_initialize_text_model(self, mock_text_config, mock_create_text_model, text_config):
        """Test text model initialization."""
        mock_model = Mock()
        mock_model.parameters.return_value = [
            torch.nn.Parameter(torch.randn(100, 50)),  # 5000 params
            torch.nn.Parameter(torch.randn(20))        # 20 params
        ]
        mock_create_text_model.return_value = mock_model
        mock_text_config.return_value = Mock()
        
        service = ModelTrainingService(text_config)
        service.initialize_model()
        
        assert service.model == mock_model
        mock_create_text_model.assert_called_once()
        mock_model.to.assert_called_once_with(service.device)
    
    @patch('app.services.model_training_service.create_voice_model')
    @patch('app.services.model_training_service.VoiceModelConfig')
    def test_initialize_voice_model(self, mock_voice_config, mock_create_voice_model, voice_config):
        """Test voice model initialization."""
        mock_model = Mock()
        mock_model.parameters.return_value = [
            torch.nn.Parameter(torch.randn(200, 100)),  # 20000 params
            torch.nn.Parameter(torch.randn(50))         # 50 params
        ]
        mock_create_voice_model.return_value = mock_model
        mock_voice_config.return_value = Mock()
        
        service = ModelTrainingService(voice_config)
        service.initialize_model()
        
        assert service.model == mock_model
        mock_create_voice_model.assert_called_once()
        mock_model.to.assert_called_once_with(service.device)
    
    def test_initialize_model_invalid_type(self):
        """Test model initialization with invalid type."""
        config = TrainingConfig(model_type="invalid")
        service = ModelTrainingService(config)
        
        with pytest.raises(ValueError, match="Unsupported model type"):
            service.initialize_model()
    
    def test_initialize_model_missing_text_model(self):
        """Test model initialization when text model is not available."""
        config = TrainingConfig(model_type="text")
        service = ModelTrainingService(config)
        
        with patch('app.services.model_training_service.create_text_model', None):
            with pytest.raises(ImportError, match="Text model not available"):
                service.initialize_model()
    
    def test_initialize_model_missing_voice_model(self):
        """Test model initialization when voice model is not available."""
        config = TrainingConfig(model_type="voice")
        service = ModelTrainingService(config)
        
        with patch('app.services.model_training_service.create_voice_model', None):
            with pytest.raises(ImportError, match="Voice model not available"):
                service.initialize_model()
    
    def test_initialize_training_components(self, text_config):
        """Test training components initialization."""
        service = ModelTrainingService(text_config)
        
        # Create mock model
        mock_model = Mock()
        mock_model.parameters.return_value = [torch.nn.Parameter(torch.randn(10, 10))]
        service.model = mock_model
        
        service.initialize_training_components()
        
        assert service.optimizer is not None
        assert service.scheduler is not None
        assert isinstance(service.criterion, nn.BCELoss)
        assert isinstance(service.early_stopping, EarlyStopping)
        assert service.early_stopping.patience == text_config.early_stopping_patience
    
    def test_initialize_training_components_no_model(self, text_config):
        """Test training components initialization without model."""
        service = ModelTrainingService(text_config)
        
        with pytest.raises(ValueError, match="Model must be initialized"):
            service.initialize_training_components()
    
    def test_scheduler_types(self, text_config):
        """Test different scheduler types."""
        # Test cosine scheduler
        text_config.scheduler_type = "cosine"
        service = ModelTrainingService(text_config)
        mock_model = Mock()
        mock_model.parameters.return_value = [torch.nn.Parameter(torch.randn(10, 10))]
        service.model = mock_model
        service.initialize_training_components()
        assert service.scheduler is not None
        
        # Test step scheduler
        text_config.scheduler_type = "step"
        service = ModelTrainingService(text_config)
        service.model = mock_model
        service.initialize_training_components()
        assert service.scheduler is not None
    
    @patch('app.services.model_training_service.settings')
    def test_save_checkpoint(self, mock_settings, text_config, tmp_path):
        """Test checkpoint saving."""
        mock_settings.MODEL_PATH = str(tmp_path)
        
        service = ModelTrainingService(text_config)
        
        # Create mock components
        mock_model = Mock()
        mock_model.state_dict.return_value = {"layer1.weight": torch.randn(10, 10)}
        service.model = mock_model
        
        mock_optimizer = Mock()
        mock_optimizer.state_dict.return_value = {"lr": 0.001}
        service.optimizer = mock_optimizer
        
        mock_scheduler = Mock()
        mock_scheduler.state_dict.return_value = {"step": 1}
        service.scheduler = mock_scheduler
        
        # Add some metrics
        service.metrics_history = [
            TrainingMetricsData(
                epoch=1, train_loss=0.5, train_accuracy=0.8,
                val_loss=0.6, val_accuracy=0.75, val_precision=0.77,
                val_recall=0.73, val_f1=0.75, val_auc=0.82,
                learning_rate=0.001, timestamp=datetime.utcnow()
            )
        ]
        
        # Save checkpoint
        checkpoint_path = service.save_checkpoint(epoch=5, is_best=True)
        
        # Verify file was created
        assert Path(checkpoint_path).exists()
        assert "best_model.pth" in checkpoint_path
        
        # Load and verify checkpoint
        checkpoint = torch.load(checkpoint_path, map_location='cpu')
        assert checkpoint['epoch'] == 5
        assert checkpoint['session_id'] == service.session_id
        assert 'model_state_dict' in checkpoint
        assert 'optimizer_state_dict' in checkpoint
        assert 'scheduler_state_dict' in checkpoint
        assert 'config' in checkpoint
        assert 'metrics_history' in checkpoint
    
    def test_evaluate_model_mock(self, text_config):
        """Test model evaluation with mocked components."""
        service = ModelTrainingService(text_config)
        
        # Create mock model that returns predictions
        mock_model = Mock()
        mock_model.eval.return_value = None
        
        # Mock predictions: [0.3, 0.7, 0.2, 0.8] -> binary [0, 1, 0, 1]
        mock_predictions = torch.tensor([0.3, 0.7, 0.2, 0.8])
        mock_model.return_value = mock_predictions
        service.model = mock_model
        
        # Mock criterion
        mock_criterion = Mock()
        mock_criterion.return_value = torch.tensor(0.5)
        service.criterion = mock_criterion
        
        # Create sample data loader
        features = [np.array([1, 2, 3, 4, 5]) for _ in range(4)]  # Use numpy arrays with integers
        labels = [0.0, 1.0, 0.0, 1.0]  # Binary labels
        dataset = DepressionDataset(features, labels, model_type="text")
        data_loader = DataLoader(dataset, batch_size=2)
        
        # Evaluate
        metrics = service.evaluate_model(data_loader)
        
        # Check metrics structure
        assert 'loss' in metrics
        assert 'accuracy' in metrics
        assert 'precision' in metrics
        assert 'recall' in metrics
        assert 'f1' in metrics
        assert 'auc' in metrics
        
        # Check metric ranges
        assert 0 <= metrics['accuracy'] <= 1
        assert 0 <= metrics['precision'] <= 1
        assert 0 <= metrics['recall'] <= 1
        assert 0 <= metrics['f1'] <= 1
        assert 0 <= metrics['auc'] <= 1


class TestTrainingSessionManagement:
    """Test training session management functions."""
    
    def test_create_training_session(self):
        """Test training session creation."""
        config = TrainingConfig(model_type="text")
        session_id = create_training_session(config)
        
        assert len(session_id) > 0
        assert session_id in get_active_sessions()
        
        service = get_training_session(session_id)
        assert service is not None
        assert service.config == config
        assert service.session_id == session_id
    
    def test_get_training_session_nonexistent(self):
        """Test getting non-existent training session."""
        result = get_training_session("nonexistent-id")
        assert result is None
    
    def test_remove_training_session(self):
        """Test training session removal."""
        config = TrainingConfig(model_type="text")
        session_id = create_training_session(config)
        
        assert session_id in get_active_sessions()
        
        remove_training_session(session_id)
        
        assert session_id not in get_active_sessions()
        assert get_training_session(session_id) is None
    
    def test_remove_nonexistent_session(self):
        """Test removing non-existent session."""
        # Should not raise an error
        remove_training_session("nonexistent-id")
    
    def test_multiple_active_sessions(self):
        """Test multiple active training sessions."""
        config1 = TrainingConfig(model_type="text")
        config2 = TrainingConfig(model_type="voice")
        
        session_id1 = create_training_session(config1)
        session_id2 = create_training_session(config2)
        
        active_sessions = get_active_sessions()
        assert session_id1 in active_sessions
        assert session_id2 in active_sessions
        assert len(active_sessions) >= 2
        
        # Clean up
        remove_training_session(session_id1)
        remove_training_session(session_id2)


class TestTrainingResults:
    """Test TrainingResults dataclass."""
    
    def test_training_results_creation(self):
        """Test training results creation."""
        config = TrainingConfig(model_type="text")
        metrics_history = [
            TrainingMetricsData(
                epoch=1, train_loss=0.5, train_accuracy=0.8,
                val_loss=0.6, val_accuracy=0.75, val_precision=0.77,
                val_recall=0.73, val_f1=0.75, val_auc=0.82,
                learning_rate=0.001, timestamp=datetime.utcnow()
            )
        ]
        
        results = TrainingResults(
            session_id="test-session",
            model_type="text",
            config=config,
            metrics_history=metrics_history,
            best_epoch=1,
            best_val_loss=0.6,
            best_val_accuracy=0.75,
            final_test_metrics={"accuracy": 0.78, "f1": 0.76},
            model_path="/path/to/model.pth",
            training_duration=120.5,
            total_parameters=50000,
            trainable_parameters=48000,
            created_at=datetime.utcnow()
        )
        
        assert results.session_id == "test-session"
        assert results.model_type == "text"
        assert results.config == config
        assert results.metrics_history == metrics_history
        assert results.best_epoch == 1
        assert results.best_val_loss == 0.6
        assert results.best_val_accuracy == 0.75
        assert results.final_test_metrics == {"accuracy": 0.78, "f1": 0.76}
        assert results.model_path == "/path/to/model.pth"
        assert results.training_duration == 120.5
        assert results.total_parameters == 50000
        assert results.trainable_parameters == 48000
        assert isinstance(results.created_at, datetime)


@pytest.mark.asyncio
class TestAsyncTraining:
    """Test asynchronous training functionality."""
    
    @pytest.fixture
    def minimal_config(self):
        """Create minimal training configuration for fast testing."""
        return TrainingConfig(
            model_type="text",
            batch_size=8,
            num_epochs=2,
            early_stopping_patience=1,
            device="cpu",
            save_checkpoints=False,
            save_best_model=False
        )
    
    @pytest.fixture
    def minimal_data(self):
        """Create minimal training data."""
        features = []
        labels = []
        
        # Create 20 samples for quick testing
        for i in range(20):
            feature = np.random.randint(1, 100, 10)  # Short sequences
            features.append(feature)
            
            label = 25.0 if i < 10 else 75.0  # Half low, half high scores
            labels.append(label)
        
        return features, labels
    
    async def test_train_model_basic(self, minimal_config, minimal_data):
        """Test basic model training functionality."""
        service = ModelTrainingService(minimal_config)
        features, labels = minimal_data
        
        # Prepare data
        train_loader, val_loader, test_loader = service.prepare_data_splits(features, labels)
        
        # Initialize components with mocked model
        with patch('app.services.model_training_service.create_text_model') as mock_create, \
             patch('app.services.model_training_service.TextModelConfig') as mock_config:
            # Create a simple mock model
            mock_model = Mock()
            mock_model.train.return_value = None
            mock_model.eval.return_value = None
            mock_model.parameters.return_value = [torch.nn.Parameter(torch.randn(10, 10))]
            mock_model.state_dict.return_value = {"layer1.weight": torch.randn(10, 10)}
            
            # Mock forward pass to return reasonable predictions
            def mock_forward(x):
                batch_size = x.size(0)
                return torch.sigmoid(torch.randn(batch_size))
            
            mock_model.side_effect = mock_forward
            mock_create.return_value = mock_model
            mock_config.return_value = Mock()
            
            service.initialize_model()
            service.initialize_training_components()
            
            # Track progress
            progress_updates = []
            def progress_callback(epoch, metrics):
                progress_updates.append((epoch, metrics))
            
            # Train model
            await service.train_model(train_loader, val_loader, progress_callback)
            
            # Verify training completed
            assert len(service.metrics_history) == minimal_config.num_epochs
            assert len(progress_updates) == minimal_config.num_epochs
            
            # Verify metrics structure
            for metrics in service.metrics_history:
                assert isinstance(metrics, TrainingMetricsData)
                assert metrics.epoch > 0
                assert metrics.train_loss >= 0
                assert 0 <= metrics.train_accuracy <= 1
                assert metrics.val_loss >= 0
                assert 0 <= metrics.val_accuracy <= 1
    
    async def test_train_and_evaluate_complete(self, minimal_config, minimal_data):
        """Test complete training and evaluation pipeline."""
        service = ModelTrainingService(minimal_config)
        features, labels = minimal_data
        
        with patch('app.services.model_training_service.create_text_model') as mock_create, \
             patch('app.services.model_training_service.TextModelConfig') as mock_config:
            # Create mock model
            mock_model = Mock()
            mock_model.train.return_value = None
            mock_model.eval.return_value = None
            mock_model.parameters.return_value = [
                torch.nn.Parameter(torch.randn(100, 50)),  # 5000 params
                torch.nn.Parameter(torch.randn(20))        # 20 params
            ]
            mock_model.state_dict.return_value = {"layer1.weight": torch.randn(10, 10)}
            
            # Mock forward pass
            def mock_forward(x):
                batch_size = x.size(0)
                return torch.sigmoid(torch.randn(batch_size))
            
            mock_model.side_effect = mock_forward
            mock_create.return_value = mock_model
            mock_config.return_value = Mock()
            
            # Mock settings for checkpoint saving
            with patch('app.services.model_training_service.settings') as mock_settings:
                mock_settings.MODEL_PATH = "/tmp/models"
                
                with patch('torch.save') as mock_save:
                    # Run complete training pipeline
                    results = await service.train_and_evaluate(features, labels)
                    
                    # Verify results structure
                    assert isinstance(results, TrainingResults)
                    assert results.session_id == service.session_id
                    assert results.model_type == minimal_config.model_type
                    assert results.config == minimal_config
                    assert len(results.metrics_history) == minimal_config.num_epochs
                    assert results.best_epoch > 0
                    assert results.best_val_loss >= 0
                    assert results.best_val_accuracy >= 0
                    assert isinstance(results.final_test_metrics, dict)
                    assert 'accuracy' in results.final_test_metrics
                    assert 'f1' in results.final_test_metrics
                    assert results.training_duration > 0
                    assert results.total_parameters == 5020
                    assert results.trainable_parameters == 5020
                    assert isinstance(results.created_at, datetime)


if __name__ == "__main__":
    pytest.main([__file__])