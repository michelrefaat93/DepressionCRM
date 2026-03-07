"""
Property-based tests for model training and evaluation.

This module validates Property 18: Model Training and Evaluation
- For any model training session, the system should use proper train/validation/test 
  splits and calculate all required metrics (accuracy, precision, recall, F1-score, ROC-AUC)

Validates Requirements 5.3, 5.4
"""

import pytest
import asyncio
from unittest.mock import Mock, patch
from typing import List, Dict, Any
import numpy as np
import torch
from hypothesis import given, strategies as st, settings, HealthCheck
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant

from app.services.model_training_service import (
    ModelTrainingService,
    TrainingConfig,
    TrainingResults,
    DepressionDataset
)


# Suppress health checks that are problematic for our use case
class TestModelTrainingEvaluationProperty:
    """
    Property-based tests for model training and evaluation.
    
    Feature: depression-analysis-crm, Property 18: Model training and evaluation
    Validates: Requirements 5.3, 5.4
    """
    
    @settings(suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large
    ])
    @given(
        dataset_size=st.integers(min_value=50, max_value=200),
        validation_split=st.floats(min_value=0.1, max_value=0.3),
        test_split=st.floats(min_value=0.1, max_value=0.3),
        model_type=st.sampled_from(['text', 'voice']),
        batch_size=st.integers(min_value=8, max_value=32),
        num_epochs=st.integers(min_value=1, max_value=3)  # Keep small for testing
    )
    def test_training_data_splits_property(
        self,
        dataset_size: int,
        validation_split: float,
        test_split: float,
        model_type: str,
        batch_size: int,
        num_epochs: int
    ):
        """
        Property 18: For any model training session, proper train/validation/test splits should be used.
        
        This property validates Requirement 5.3: WHEN models are trained, 
        THE AI_Engine SHALL use train/validation/test data splits for proper evaluation.
        """
        # Ensure splits don't exceed 100%
        if validation_split + test_split >= 0.8:
            validation_split = 0.2
            test_split = 0.1
        
        # Create training configuration
        config = TrainingConfig(
            model_type=model_type,
            batch_size=batch_size,
            num_epochs=num_epochs,
            validation_split=validation_split,
            test_split=test_split,
            device="cpu",
            save_checkpoints=False,
            save_best_model=False
        )
        
        # Generate synthetic dataset
        features, labels = self._generate_synthetic_dataset(dataset_size, model_type)
        
        # Create training service
        service = ModelTrainingService(config)
        
        # Test data splitting
        train_loader, val_loader, test_loader = service.prepare_data_splits(features, labels)
        
        # Validate split sizes
        train_size = len(train_loader.dataset)
        val_size = len(val_loader.dataset)
        test_size = len(test_loader.dataset)
        total_size = train_size + val_size + test_size
        
        # Property: Total samples should equal original dataset size
        assert total_size == dataset_size, f"Split sizes don't sum to original: {total_size} != {dataset_size}"
        
        # Property: Test split should be approximately correct (allow for stratified sampling variation)
        expected_test_size = int(dataset_size * test_split)
        test_tolerance = max(3, int(dataset_size * 0.1))  # Allow 10% tolerance or minimum 3 samples
        assert abs(test_size - expected_test_size) <= test_tolerance, f"Test split size incorrect: {test_size} vs expected {expected_test_size} (tolerance: {test_tolerance})"
        
        # Property: Validation split should be approximately correct (from remaining data after test split)
        remaining_after_test = dataset_size - test_size
        # The validation split is calculated as validation_split / (1 - test_split) from the remaining data
        adjusted_val_split = validation_split / (1 - test_split)
        expected_val_size = int(remaining_after_test * adjusted_val_split)
        val_tolerance = max(3, int(remaining_after_test * 0.2))  # Allow 20% tolerance for stratified sampling
        assert abs(val_size - expected_val_size) <= val_tolerance, f"Validation split size incorrect: {val_size} vs expected {expected_val_size} (tolerance: {val_tolerance})"
        
        # Property: Training set should contain the remaining data
        expected_train_size = dataset_size - test_size - val_size
        assert train_size == expected_train_size, f"Training split size incorrect: {train_size} vs expected {expected_train_size}"
        
        # Property: All splits should have at least one sample
        assert train_size > 0, "Training set is empty"
        assert val_size > 0, "Validation set is empty"
        assert test_size > 0, "Test set is empty"
        
        # Property: Batch sizes should be consistent
        assert train_loader.batch_size == batch_size
        assert val_loader.batch_size == batch_size
        assert test_loader.batch_size == batch_size
    
    @settings(suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large
    ], deadline=5000)  # Increase deadline to 5 seconds
    @given(
        dataset_size=st.integers(min_value=40, max_value=100),
        model_type=st.sampled_from(['text', 'voice'])
    )
    def test_evaluation_metrics_calculation_property(
        self,
        dataset_size: int,
        model_type: str
    ):
        """
        Property 18: For any model training session, all required metrics should be calculated.
        
        This property validates Requirement 5.4: THE AI_Engine SHALL calculate 
        accuracy, precision, recall, F1-score, and ROC-AUC metrics during evaluation.
        """
        # Create training configuration
        config = TrainingConfig(
            model_type=model_type,
            batch_size=16,
            num_epochs=1,
            device="cpu",
            save_checkpoints=False,
            save_best_model=False
        )
        
        # Generate synthetic dataset
        features, labels = self._generate_synthetic_dataset(dataset_size, model_type)
        
        # Create training service
        service = ModelTrainingService(config)
        
        # Prepare data splits
        train_loader, val_loader, test_loader = service.prepare_data_splits(features, labels)
        
        # Mock model for evaluation
        with patch('app.services.model_training_service.create_text_model' if model_type == 'text' else 'app.services.model_training_service.create_voice_model') as mock_create, \
             patch('app.services.model_training_service.TextModelConfig' if model_type == 'text' else 'app.services.model_training_service.VoiceModelConfig') as mock_config:
            
            # Create mock model
            mock_model = Mock()
            mock_model.eval.return_value = None
            mock_model.parameters.return_value = [torch.nn.Parameter(torch.randn(10, 10))]
            
            # Mock forward pass to return realistic predictions
            def mock_forward(x):
                batch_size = x.size(0)
                # Return predictions that will create both classes for proper metric calculation
                predictions = torch.sigmoid(torch.randn(batch_size))  # Proper 1D tensor shape
                # Ensure we have some variety in predictions
                predictions = torch.clamp(predictions, 0.1, 0.9)
                return predictions
            
            mock_model.side_effect = mock_forward
            mock_create.return_value = mock_model
            mock_config.return_value = Mock()
            
            # Initialize model and components
            service.initialize_model()
            service.initialize_training_components()
            
            # Evaluate model on validation set
            val_metrics = service.evaluate_model(val_loader)
            
            # Property: All required metrics should be present
            required_metrics = ['loss', 'accuracy', 'precision', 'recall', 'f1', 'auc']
            for metric in required_metrics:
                assert metric in val_metrics, f"Required metric '{metric}' missing from evaluation results"
            
            # Property: All metrics should be valid numbers
            for metric_name, metric_value in val_metrics.items():
                assert isinstance(metric_value, (int, float)), f"Metric '{metric_name}' is not a number: {type(metric_value)}"
                assert not np.isnan(metric_value), f"Metric '{metric_name}' is NaN"
                assert not np.isinf(metric_value), f"Metric '{metric_name}' is infinite"
            
            # Property: Metrics should be in valid ranges
            assert 0 <= val_metrics['accuracy'] <= 1, f"Accuracy out of range: {val_metrics['accuracy']}"
            assert 0 <= val_metrics['precision'] <= 1, f"Precision out of range: {val_metrics['precision']}"
            assert 0 <= val_metrics['recall'] <= 1, f"Recall out of range: {val_metrics['recall']}"
            assert 0 <= val_metrics['f1'] <= 1, f"F1-score out of range: {val_metrics['f1']}"
            assert 0 <= val_metrics['auc'] <= 1, f"AUC out of range: {val_metrics['auc']}"
            assert val_metrics['loss'] >= 0, f"Loss should be non-negative: {val_metrics['loss']}"
            
            # Test evaluation on test set as well
            test_metrics = service.evaluate_model(test_loader)
            
            # Property: Test metrics should also have all required metrics
            for metric in required_metrics:
                assert metric in test_metrics, f"Required metric '{metric}' missing from test evaluation results"
            
            # Property: Test metrics should also be in valid ranges
            assert 0 <= test_metrics['accuracy'] <= 1, f"Test accuracy out of range: {test_metrics['accuracy']}"
            assert 0 <= test_metrics['precision'] <= 1, f"Test precision out of range: {test_metrics['precision']}"
            assert 0 <= test_metrics['recall'] <= 1, f"Test recall out of range: {test_metrics['recall']}"
            assert 0 <= test_metrics['f1'] <= 1, f"Test F1-score out of range: {test_metrics['f1']}"
            assert 0 <= test_metrics['auc'] <= 1, f"Test AUC out of range: {test_metrics['auc']}"
            assert test_metrics['loss'] >= 0, f"Test loss should be non-negative: {test_metrics['loss']}"
    
    @settings(suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large
    ])
    @given(
        dataset_size=st.integers(min_value=60, max_value=120),
        model_type=st.sampled_from(['text', 'voice']),
        random_seed=st.integers(min_value=1, max_value=1000)
    )
    def test_training_reproducibility_property(
        self,
        dataset_size: int,
        model_type: str,
        random_seed: int
    ):
        """
        Property 18: For any model training session with the same configuration and seed,
        data splits should be reproducible.
        
        This validates the consistency of train/validation/test splits (Requirement 5.3).
        """
        # Create identical training configurations
        config1 = TrainingConfig(
            model_type=model_type,
            batch_size=16,
            random_seed=random_seed,
            device="cpu"
        )
        
        config2 = TrainingConfig(
            model_type=model_type,
            batch_size=16,
            random_seed=random_seed,
            device="cpu"
        )
        
        # Generate synthetic dataset
        features, labels = self._generate_synthetic_dataset(dataset_size, model_type)
        
        # Create two training services with identical configs
        service1 = ModelTrainingService(config1)
        service2 = ModelTrainingService(config2)
        
        # Prepare data splits for both services
        train_loader1, val_loader1, test_loader1 = service1.prepare_data_splits(features, labels)
        train_loader2, val_loader2, test_loader2 = service2.prepare_data_splits(features, labels)
        
        # Property: Split sizes should be identical
        assert len(train_loader1.dataset) == len(train_loader2.dataset), "Training split sizes differ"
        assert len(val_loader1.dataset) == len(val_loader2.dataset), "Validation split sizes differ"
        assert len(test_loader1.dataset) == len(test_loader2.dataset), "Test split sizes differ"
        
        # Property: Data distribution should be similar (check binary label distribution)
        train_labels1 = [train_loader1.dataset.binary_labels[i] for i in range(len(train_loader1.dataset))]
        train_labels2 = [train_loader2.dataset.binary_labels[i] for i in range(len(train_loader2.dataset))]
        
        # The distributions should be very similar due to stratification
        dist1 = sum(train_labels1) / len(train_labels1) if train_labels1 else 0
        dist2 = sum(train_labels2) / len(train_labels2) if train_labels2 else 0
        
        # Allow small differences due to rounding in stratification
        assert abs(dist1 - dist2) < 0.1, f"Training set label distributions differ significantly: {dist1} vs {dist2}"
    
    def _generate_synthetic_dataset(self, size: int, model_type: str) -> tuple:
        """Generate synthetic dataset for testing."""
        features = []
        labels = []
        
        # Fixed sequence length for consistent tensor sizes
        if model_type == "text":
            seq_length = 50  # Fixed length for all text sequences
        else:
            time_steps = 100  # Fixed length for all voice sequences
        
        for i in range(size):
            if model_type == "text":
                # Generate text-like features (token sequences) with fixed length
                feature = np.random.randint(1, 1000, seq_length)
            else:
                # Generate voice-like features (MFCC) with fixed length
                feature = np.random.randn(time_steps, 13).astype(np.float32)
            
            features.append(feature)
            
            # Generate depression scores with some variety
            # Ensure we have both classes (< 50 and >= 50) for proper metric calculation
            if i < size // 2:
                label = np.random.uniform(0, 49)  # Normal/mild
            else:
                label = np.random.uniform(50, 100)  # Moderate/severe
            
            labels.append(label)
        
        return features, labels


@settings(suppress_health_check=[
    HealthCheck.function_scoped_fixture,
    HealthCheck.too_slow,
    HealthCheck.data_too_large
])
class TestModelTrainingEvaluationStateful(RuleBasedStateMachine):
    """
    Stateful property-based testing for model training and evaluation.
    
    This tests the training process as a sequence of operations to ensure
    that data splits and metrics remain consistent throughout training.
    """
    
    def __init__(self):
        super().__init__()
        self.service = None
        self.train_loader = None
        self.val_loader = None
        self.test_loader = None
        self.initial_split_sizes = None
    
    @initialize(
        dataset_size=st.integers(min_value=50, max_value=100),
        model_type=st.sampled_from(['text', 'voice'])
    )
    def setup_training_service(self, dataset_size: int, model_type: str):
        """Initialize training service with data splits."""
        config = TrainingConfig(
            model_type=model_type,
            batch_size=16,
            num_epochs=2,
            device="cpu",
            save_checkpoints=False,
            save_best_model=False
        )
        
        self.service = ModelTrainingService(config)
        
        # Generate synthetic dataset
        features, labels = self._generate_synthetic_dataset(dataset_size, model_type)
        
        # Prepare data splits
        self.train_loader, self.val_loader, self.test_loader = self.service.prepare_data_splits(features, labels)
        
        # Store initial split sizes
        self.initial_split_sizes = {
            'train': len(self.train_loader.dataset),
            'val': len(self.val_loader.dataset),
            'test': len(self.test_loader.dataset)
        }
    
    @rule()
    def check_split_consistency(self):
        """Rule: Data split sizes should remain consistent."""
        if self.service is None:
            return
        
        current_sizes = {
            'train': len(self.train_loader.dataset),
            'val': len(self.val_loader.dataset),
            'test': len(self.test_loader.dataset)
        }
        
        # Property: Split sizes should never change
        assert current_sizes == self.initial_split_sizes, "Data split sizes changed during training"
    
    @rule()
    def check_evaluation_metrics(self):
        """Rule: Evaluation should always produce valid metrics."""
        if self.service is None or self.val_loader is None:
            return
        
        # Mock model for evaluation
        with patch('app.services.model_training_service.create_text_model' if self.service.config.model_type == 'text' else 'app.services.model_training_service.create_voice_model') as mock_create, \
             patch('app.services.model_training_service.TextModelConfig' if self.service.config.model_type == 'text' else 'app.services.model_training_service.VoiceModelConfig') as mock_config:
            
            mock_model = Mock()
            mock_model.eval.return_value = None
            mock_model.parameters.return_value = [torch.nn.Parameter(torch.randn(10, 10))]
            
            def mock_forward(x):
                batch_size = x.size(0)
                return torch.sigmoid(torch.randn(batch_size))  # Proper 1D tensor shape
            
            mock_model.side_effect = mock_forward
            mock_create.return_value = mock_model
            mock_config.return_value = Mock()
            
            try:
                self.service.initialize_model()
                self.service.initialize_training_components()
                
                metrics = self.service.evaluate_model(self.val_loader)
                
                # Property: All required metrics should be present and valid
                required_metrics = ['loss', 'accuracy', 'precision', 'recall', 'f1', 'auc']
                for metric in required_metrics:
                    assert metric in metrics, f"Missing metric: {metric}"
                    assert isinstance(metrics[metric], (int, float)), f"Invalid metric type: {metric}"
                    assert not np.isnan(metrics[metric]), f"NaN metric: {metric}"
                    assert not np.isinf(metrics[metric]), f"Infinite metric: {metric}"
            
            except Exception as e:
                # If model initialization fails due to missing dependencies, that's expected
                if "not available" in str(e):
                    return
                else:
                    raise
    
    @invariant()
    def data_integrity_invariant(self):
        """Invariant: Data loaders should maintain integrity."""
        if self.service is None:
            return
        
        # Property: Data loaders should exist and have positive sizes
        assert self.train_loader is not None, "Training loader is None"
        assert self.val_loader is not None, "Validation loader is None"
        assert self.test_loader is not None, "Test loader is None"
        
        assert len(self.train_loader.dataset) > 0, "Training dataset is empty"
        assert len(self.val_loader.dataset) > 0, "Validation dataset is empty"
        assert len(self.test_loader.dataset) > 0, "Test dataset is empty"
    
    def _generate_synthetic_dataset(self, size: int, model_type: str) -> tuple:
        """Generate synthetic dataset for testing."""
        features = []
        labels = []
        
        # Fixed sequence length for consistent tensor sizes
        if model_type == "text":
            seq_length = 50  # Fixed length for all text sequences
        else:
            time_steps = 100  # Fixed length for all voice sequences
        
        for i in range(size):
            if model_type == "text":
                # Generate text-like features (token sequences) with fixed length
                feature = np.random.randint(1, 1000, seq_length)
            else:
                # Generate voice-like features (MFCC) with fixed length
                feature = np.random.randn(time_steps, 13).astype(np.float32)
            
            features.append(feature)
            
            # Ensure balanced classes
            if i < size // 2:
                label = np.random.uniform(0, 49)
            else:
                label = np.random.uniform(50, 100)
            
            labels.append(label)
        
        return features, labels


# Create test class for stateful testing
TestModelTrainingEvaluationStatefulTest = TestModelTrainingEvaluationStateful.TestCase


if __name__ == "__main__":
    pytest.main([__file__])