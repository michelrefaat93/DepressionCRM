"""
Tests for AI model management service.

This module tests the ModelService class functionality including
model loading, versioning, GPU resource allocation, and serving.
"""

import pytest
import uuid
import tempfile
import json
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock
import torch

from app.services.model_service import (
    ModelService, ModelType, ModelStatus, ModelMetadata,
    ModelLoadError, ModelVersionError
)
from app.core.model_config import TextModelConfig, VoiceModelConfig


@pytest.fixture
def temp_model_dir():
    """Create temporary model directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def mock_model():
    """Create mock PyTorch model."""
    model = Mock(spec=torch.nn.Module)
    model.eval = Mock()
    model.to = Mock(return_value=model)
    return model


@pytest.fixture
def sample_model_metadata():
    """Sample model metadata for testing."""
    return ModelMetadata(
        model_id=str(uuid.uuid4()),
        model_type=ModelType.TEXT_ANALYSIS,
        version="1.0.0",
        name="Test Text Model",
        description="A test model for text analysis",
        created_at=datetime.utcnow(),
        file_path="/path/to/model.pth",
        status=ModelStatus.READY,
        accuracy=0.85,
        precision=0.82,
        recall=0.88,
        f1_score=0.85,
        model_size_mb=15.5,
        pytorch_version="2.1.1"
    )


class TestModelService:
    """Test cases for ModelService."""
    
    @patch('app.services.model_service.settings')
    def test_init_with_gpu(self, mock_settings, temp_model_dir):
        """Test ModelService initialization with GPU."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = True
        
        with patch('torch.cuda.is_available', return_value=True), \
             patch('torch.cuda.get_device_name', return_value="Test GPU"), \
             patch('torch.cuda.get_device_properties') as mock_props:
            
            mock_props.return_value.total_memory = 8 * 1024**3  # 8GB
            
            service = ModelService()
            
            assert service.device.type == 'cuda'
            assert service.model_dir == temp_model_dir
            assert len(service.models) == 0
            assert len(service.metadata) == 0
    
    @patch('app.services.model_service.settings')
    def test_init_with_cpu(self, mock_settings, temp_model_dir):
        """Test ModelService initialization with CPU."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        assert service.device.type == 'cpu'
        assert service.model_dir == temp_model_dir
    
    @patch('app.services.model_service.settings')
    def test_register_model_success(self, mock_settings, temp_model_dir):
        """Test successful model registration."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        # Create a dummy model file
        model_file = temp_model_dir / "test_model.pth"
        model_file.write_text("dummy model content")
        
        service = ModelService()
        
        model_id = service.register_model(
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Test Model",
            description="A test model",
            file_path=str(model_file),
            metrics={"accuracy": 0.85, "f1_score": 0.82}
        )
        
        assert model_id in service.metadata
        metadata = service.metadata[model_id]
        assert metadata.model_type == ModelType.TEXT_ANALYSIS
        assert metadata.version == "1.0.0"
        assert metadata.name == "Test Model"
        assert metadata.accuracy == 0.85
        assert metadata.f1_score == 0.82
        assert metadata.model_size_mb > 0
    
    @patch('app.services.model_service.settings')
    def test_register_model_file_not_found(self, mock_settings, temp_model_dir):
        """Test model registration with non-existent file."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        with pytest.raises(ModelVersionError, match="Model file not found"):
            service.register_model(
                model_type=ModelType.TEXT_ANALYSIS,
                version="1.0.0",
                name="Test Model",
                description="A test model",
                file_path="/non/existent/path.pth"
            )
    
    @patch('app.services.model_service.settings')
    def test_load_model_success(self, mock_settings, temp_model_dir, mock_model):
        """Test successful model loading."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        # Create a dummy model file
        model_file = temp_model_dir / "test_model.pth"
        model_file.write_text("dummy model content")
        
        service = ModelService()
        
        # Register model first
        model_id = service.register_model(
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Test Model",
            description="A test model",
            file_path=str(model_file)
        )
        
        # Mock torch.load
        with patch('torch.load', return_value=mock_model):
            loaded_model = service.load_model(model_id)
            
            assert loaded_model == mock_model
            assert model_id in service.models
            assert service.metadata[model_id].status == ModelStatus.READY
            mock_model.to.assert_called_once()
            mock_model.eval.assert_called_once()
    
    @patch('app.services.model_service.settings')
    def test_load_model_not_found(self, mock_settings, temp_model_dir):
        """Test loading non-existent model."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        with pytest.raises(ModelLoadError, match="Model .* not found in registry"):
            service.load_model(str(uuid.uuid4()))
    
    @patch('app.services.model_service.settings')
    def test_load_model_file_missing(self, mock_settings, temp_model_dir):
        """Test loading model with missing file."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        # Register model with non-existent file
        model_id = str(uuid.uuid4())
        service.metadata[model_id] = ModelMetadata(
            model_id=model_id,
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Test Model",
            description="A test model",
            created_at=datetime.utcnow(),
            file_path="/non/existent/path.pth"
        )
        
        with pytest.raises(ModelLoadError, match="Model file not found"):
            service.load_model(model_id)
        
        # Check that status was updated to error
        assert service.metadata[model_id].status == ModelStatus.ERROR
    
    @patch('app.services.model_service.settings')
    def test_unload_model(self, mock_settings, temp_model_dir, mock_model):
        """Test model unloading."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        model_id = str(uuid.uuid4())
        
        # Add model to loaded models
        service.models[model_id] = mock_model
        
        service.unload_model(model_id)
        
        assert model_id not in service.models
    
    @patch('app.services.model_service.settings')
    def test_get_model(self, mock_settings, temp_model_dir, mock_model):
        """Test getting loaded model."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        model_id = str(uuid.uuid4())
        
        # Test getting non-existent model
        assert service.get_model(model_id) is None
        
        # Add model and test getting it
        service.models[model_id] = mock_model
        assert service.get_model(model_id) == mock_model
    
    @patch('app.services.model_service.settings')
    def test_get_model_metadata(self, mock_settings, temp_model_dir, sample_model_metadata):
        """Test getting model metadata."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        model_id = sample_model_metadata.model_id
        
        # Test getting non-existent metadata
        assert service.get_model_metadata(model_id) is None
        
        # Add metadata and test getting it
        service.metadata[model_id] = sample_model_metadata
        assert service.get_model_metadata(model_id) == sample_model_metadata
    
    @patch('app.services.model_service.settings')
    def test_list_models(self, mock_settings, temp_model_dir):
        """Test listing models with filters."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        # Create test metadata
        text_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Text Model",
            description="Text model",
            created_at=datetime.utcnow(),
            file_path="/path/to/text.pth",
            status=ModelStatus.READY
        )
        
        voice_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.VOICE_ANALYSIS,
            version="1.0.0",
            name="Voice Model",
            description="Voice model",
            created_at=datetime.utcnow(),
            file_path="/path/to/voice.pth",
            status=ModelStatus.ERROR
        )
        
        service.metadata[text_model.model_id] = text_model
        service.metadata[voice_model.model_id] = voice_model
        
        # Test listing all models
        all_models = service.list_models()
        assert len(all_models) == 2
        
        # Test filtering by type
        text_models = service.list_models(model_type=ModelType.TEXT_ANALYSIS)
        assert len(text_models) == 1
        assert text_models[0].model_type == ModelType.TEXT_ANALYSIS
        
        # Test filtering by status
        ready_models = service.list_models(status=ModelStatus.READY)
        assert len(ready_models) == 1
        assert ready_models[0].status == ModelStatus.READY
    
    @patch('app.services.model_service.settings')
    def test_get_latest_model(self, mock_settings, temp_model_dir):
        """Test getting latest model of a type."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        # Test with no models
        assert service.get_latest_model(ModelType.TEXT_ANALYSIS) is None
        
        # Create test models with different creation times
        older_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Older Model",
            description="Older model",
            created_at=datetime(2023, 1, 1),
            file_path="/path/to/older.pth",
            status=ModelStatus.READY
        )
        
        newer_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.TEXT_ANALYSIS,
            version="2.0.0",
            name="Newer Model",
            description="Newer model",
            created_at=datetime(2023, 12, 1),
            file_path="/path/to/newer.pth",
            status=ModelStatus.READY
        )
        
        service.metadata[older_model.model_id] = older_model
        service.metadata[newer_model.model_id] = newer_model
        
        latest = service.get_latest_model(ModelType.TEXT_ANALYSIS)
        assert latest == newer_model
    
    @patch('app.services.model_service.settings')
    def test_deprecate_model(self, mock_settings, temp_model_dir, sample_model_metadata):
        """Test model deprecation."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        model_id = sample_model_metadata.model_id
        
        # Test deprecating non-existent model
        with pytest.raises(ModelVersionError, match="Model .* not found"):
            service.deprecate_model(model_id)
        
        # Add model and test deprecation
        service.metadata[model_id] = sample_model_metadata
        service.models[model_id] = Mock()  # Simulate loaded model
        
        service.deprecate_model(model_id)
        
        assert service.metadata[model_id].status == ModelStatus.DEPRECATED
        assert model_id not in service.models  # Should be unloaded
    
    @patch('app.services.model_service.settings')
    def test_rollback_to_version(self, mock_settings, temp_model_dir):
        """Test rolling back to a specific version."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        
        # Test rollback with no models
        with pytest.raises(ModelVersionError, match="No .* model found with version"):
            service.rollback_to_version(ModelType.TEXT_ANALYSIS, "1.0.0")
        
        # Create test models
        old_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Old Model",
            description="Old model",
            created_at=datetime(2023, 1, 1),
            file_path="/path/to/old.pth",
            status=ModelStatus.READY
        )
        
        current_model = ModelMetadata(
            model_id=str(uuid.uuid4()),
            model_type=ModelType.TEXT_ANALYSIS,
            version="2.0.0",
            name="Current Model",
            description="Current model",
            created_at=datetime(2023, 12, 1),
            file_path="/path/to/current.pth",
            status=ModelStatus.READY
        )
        
        service.metadata[old_model.model_id] = old_model
        service.metadata[current_model.model_id] = current_model
        
        # Mock model loading
        with patch.object(service, 'load_model') as mock_load:
            result_id = service.rollback_to_version(ModelType.TEXT_ANALYSIS, "1.0.0")
            
            assert result_id == old_model.model_id
            mock_load.assert_called_once_with(old_model.model_id, force_reload=True)
            assert service.metadata[current_model.model_id].status == ModelStatus.DEPRECATED
    
    @patch('app.services.model_service.settings')
    def test_get_device_info(self, mock_settings, temp_model_dir):
        """Test getting device information."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        device_info = service.get_device_info()
        
        assert "device_type" in device_info
        assert "cuda_available" in device_info
        assert "pytorch_version" in device_info
        assert device_info["device_type"] == "cpu"
    
    @patch('app.services.model_service.settings')
    def test_health_check(self, mock_settings, temp_model_dir, sample_model_metadata):
        """Test health check functionality."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        service = ModelService()
        service.metadata[sample_model_metadata.model_id] = sample_model_metadata
        
        health = service.health_check()
        
        assert health["status"] == "healthy"
        assert "timestamp" in health
        assert "device_info" in health
        assert health["loaded_models"] == 0
        assert health["registered_models"] == 1
        assert "model_status_counts" in health
    
    @patch('app.services.model_service.settings')
    def test_model_registry_persistence(self, mock_settings, temp_model_dir):
        """Test model registry persistence."""
        mock_settings.MODEL_PATH = str(temp_model_dir)
        mock_settings.USE_GPU = False
        
        # Create first service instance and register a model
        model_file = temp_model_dir / "test_model.pth"
        model_file.write_text("dummy content")
        
        service1 = ModelService()
        model_id = service1.register_model(
            model_type=ModelType.TEXT_ANALYSIS,
            version="1.0.0",
            name="Test Model",
            description="A test model",
            file_path=str(model_file)
        )
        
        # Create second service instance and check if model is loaded
        service2 = ModelService()
        assert model_id in service2.metadata
        assert service2.metadata[model_id].name == "Test Model"