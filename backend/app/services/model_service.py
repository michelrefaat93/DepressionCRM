"""
AI Model Management Service for Depression Analysis CRM.

This service provides comprehensive model management including loading,
versioning, GPU resource allocation, and serving with error handling.
"""

import os
import json
import uuid
import torch
import pickle
from pathlib import Path
from typing import Dict, Any, Optional, List, Union, Tuple
from datetime import datetime
from dataclasses import dataclass, asdict
from enum import Enum
import structlog

from app.core.config import settings

logger = structlog.get_logger()


class ModelType(str, Enum):
    """Supported model types."""
    TEXT_ANALYSIS = "text_analysis"
    VOICE_ANALYSIS = "voice_analysis"


class ModelStatus(str, Enum):
    """Model status states."""
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"
    DEPRECATED = "deprecated"


@dataclass
class ModelMetadata:
    """Model metadata structure."""
    model_id: str
    model_type: ModelType
    version: str
    name: str
    description: str
    created_at: datetime
    file_path: str
    config_path: Optional[str] = None
    status: ModelStatus = ModelStatus.LOADING
    accuracy: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1_score: Optional[float] = None
    roc_auc: Optional[float] = None
    training_data_size: Optional[int] = None
    model_size_mb: Optional[float] = None
    inference_time_ms: Optional[float] = None
    gpu_compatible: bool = True
    pytorch_version: Optional[str] = None
    dependencies: Optional[Dict[str, str]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        data['created_at'] = self.created_at.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ModelMetadata':
        """Create from dictionary."""
        data['created_at'] = datetime.fromisoformat(data['created_at'])
        data['model_type'] = ModelType(data['model_type'])
        data['status'] = ModelStatus(data['status'])
        return cls(**data)


class ModelLoadError(Exception):
    """Raised when model loading fails."""
    pass


class ModelVersionError(Exception):
    """Raised when model versioning operations fail."""
    pass


class ModelService:
    """
    Comprehensive AI model management service.
    
    Provides model loading, versioning, GPU resource allocation,
    and serving capabilities with comprehensive error handling.
    """
    
    def __init__(self):
        self.models: Dict[str, torch.nn.Module] = {}
        self.metadata: Dict[str, ModelMetadata] = {}
        self.device = self._initialize_device()
        self.model_dir = Path(settings.MODEL_PATH)
        self.model_dir.mkdir(exist_ok=True)
        
        # Initialize model registry
        self.registry_path = self.model_dir / "model_registry.json"
        self._load_model_registry()
        
        logger.info(
            "Model service initialized",
            device=str(self.device),
            model_dir=str(self.model_dir),
            gpu_available=torch.cuda.is_available()
        )
    
    def _initialize_device(self) -> torch.device:
        """Initialize and configure compute device (GPU/CPU)."""
        if settings.USE_GPU and torch.cuda.is_available():
            device = torch.device("cuda")
            # Set memory allocation strategy
            torch.cuda.empty_cache()
            logger.info(
                "GPU device initialized",
                device_name=torch.cuda.get_device_name(0),
                memory_total=f"{torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f}GB"
            )
        else:
            device = torch.device("cpu")
            logger.info("CPU device initialized")
        
        return device
    
    def _load_model_registry(self):
        """Load model registry from disk."""
        try:
            if self.registry_path.exists():
                with open(self.registry_path, 'r') as f:
                    registry_data = json.load(f)
                    for model_id, metadata_dict in registry_data.items():
                        self.metadata[model_id] = ModelMetadata.from_dict(metadata_dict)
                logger.info(f"Loaded {len(self.metadata)} models from registry")
            else:
                logger.info("No existing model registry found, starting fresh")
        except Exception as e:
            logger.error("Failed to load model registry", exc_info=e)
            self.metadata = {}
    
    def _save_model_registry(self):
        """Save model registry to disk."""
        try:
            registry_data = {
                model_id: metadata.to_dict() 
                for model_id, metadata in self.metadata.items()
            }
            with open(self.registry_path, 'w') as f:
                json.dump(registry_data, f, indent=2)
            logger.debug("Model registry saved")
        except Exception as e:
            logger.error("Failed to save model registry", exc_info=e)
    
    def register_model(
        self,
        model_type: ModelType,
        version: str,
        name: str,
        description: str,
        file_path: str,
        config_path: Optional[str] = None,
        metrics: Optional[Dict[str, float]] = None,
        **kwargs
    ) -> str:
        """
        Register a new model in the system.
        
        Args:
            model_type: Type of model (text or voice analysis)
            version: Model version string
            name: Human-readable model name
            description: Model description
            file_path: Path to model file
            config_path: Optional path to model configuration
            metrics: Optional performance metrics
            **kwargs: Additional metadata
            
        Returns:
            str: Generated model ID
            
        Raises:
            ModelVersionError: If model registration fails
        """
        try:
            model_id = str(uuid.uuid4())
            
            # Validate file exists
            if not Path(file_path).exists():
                raise ModelVersionError(f"Model file not found: {file_path}")
            
            # Calculate model size
            model_size_mb = Path(file_path).stat().st_size / (1024 * 1024)
            
            # Create metadata
            metadata = ModelMetadata(
                model_id=model_id,
                model_type=model_type,
                version=version,
                name=name,
                description=description,
                created_at=datetime.utcnow(),
                file_path=file_path,
                config_path=config_path,
                model_size_mb=model_size_mb,
                pytorch_version=torch.__version__,
                **kwargs
            )
            
            # Add performance metrics if provided
            if metrics:
                metadata.accuracy = metrics.get('accuracy')
                metadata.precision = metrics.get('precision')
                metadata.recall = metrics.get('recall')
                metadata.f1_score = metrics.get('f1_score')
                metadata.roc_auc = metrics.get('roc_auc')
            
            # Store metadata
            self.metadata[model_id] = metadata
            self._save_model_registry()
            
            logger.info(
                "Model registered successfully",
                model_id=model_id,
                model_type=model_type.value,
                version=version,
                name=name
            )
            
            return model_id
            
        except Exception as e:
            logger.error("Model registration failed", exc_info=e)
            raise ModelVersionError(f"Failed to register model: {str(e)}")
    
    def load_model(self, model_id: str, force_reload: bool = False) -> torch.nn.Module:
        """
        Load a model into memory.
        
        Args:
            model_id: Model identifier
            force_reload: Force reload even if already loaded
            
        Returns:
            torch.nn.Module: Loaded model
            
        Raises:
            ModelLoadError: If model loading fails
        """
        try:
            # Check if model is already loaded
            if model_id in self.models and not force_reload:
                logger.debug(f"Model {model_id} already loaded")
                return self.models[model_id]
            
            # Get model metadata
            if model_id not in self.metadata:
                raise ModelLoadError(f"Model {model_id} not found in registry")
            
            metadata = self.metadata[model_id]
            metadata.status = ModelStatus.LOADING
            
            # Load model file
            model_path = Path(metadata.file_path)
            if not model_path.exists():
                raise ModelLoadError(f"Model file not found: {metadata.file_path}")
            
            logger.info(f"Loading model {model_id} from {model_path}")
            
            # Load model based on file extension
            if model_path.suffix == '.pth' or model_path.suffix == '.pt':
                # PyTorch model
                model = torch.load(model_path, map_location=self.device)
            elif model_path.suffix == '.pkl':
                # Pickled model
                with open(model_path, 'rb') as f:
                    model = pickle.load(f)
            else:
                raise ModelLoadError(f"Unsupported model file format: {model_path.suffix}")
            
            # Move model to appropriate device
            if hasattr(model, 'to'):
                model = model.to(self.device)
            
            # Set model to evaluation mode
            if hasattr(model, 'eval'):
                model.eval()
            
            # Store loaded model
            self.models[model_id] = model
            metadata.status = ModelStatus.READY
            self._save_model_registry()
            
            logger.info(
                "Model loaded successfully",
                model_id=model_id,
                device=str(self.device),
                model_type=metadata.model_type.value
            )
            
            return model
            
        except Exception as e:
            # Update status to error
            if model_id in self.metadata:
                self.metadata[model_id].status = ModelStatus.ERROR
                self._save_model_registry()
            
            logger.error("Model loading failed", exc_info=e, model_id=model_id)
            raise ModelLoadError(f"Failed to load model {model_id}: {str(e)}")
    
    def unload_model(self, model_id: str):
        """
        Unload a model from memory.
        
        Args:
            model_id: Model identifier
        """
        try:
            if model_id in self.models:
                del self.models[model_id]
                
                # Clear GPU cache if using CUDA
                if self.device.type == 'cuda':
                    torch.cuda.empty_cache()
                
                logger.info(f"Model {model_id} unloaded from memory")
            else:
                logger.warning(f"Model {model_id} not found in memory")
                
        except Exception as e:
            logger.error("Model unloading failed", exc_info=e, model_id=model_id)
    
    def get_model(self, model_id: str) -> Optional[torch.nn.Module]:
        """
        Get a loaded model.
        
        Args:
            model_id: Model identifier
            
        Returns:
            Optional[torch.nn.Module]: Model if loaded, None otherwise
        """
        return self.models.get(model_id)
    
    def get_model_metadata(self, model_id: str) -> Optional[ModelMetadata]:
        """
        Get model metadata.
        
        Args:
            model_id: Model identifier
            
        Returns:
            Optional[ModelMetadata]: Model metadata if found
        """
        return self.metadata.get(model_id)
    
    def list_models(
        self, 
        model_type: Optional[ModelType] = None,
        status: Optional[ModelStatus] = None
    ) -> List[ModelMetadata]:
        """
        List all registered models.
        
        Args:
            model_type: Filter by model type
            status: Filter by status
            
        Returns:
            List[ModelMetadata]: List of model metadata
        """
        models = list(self.metadata.values())
        
        if model_type:
            models = [m for m in models if m.model_type == model_type]
        
        if status:
            models = [m for m in models if m.status == status]
        
        # Sort by creation date (newest first)
        models.sort(key=lambda x: x.created_at, reverse=True)
        
        return models
    
    def get_latest_model(self, model_type: ModelType) -> Optional[ModelMetadata]:
        """
        Get the latest model of a specific type.
        
        Args:
            model_type: Type of model to find
            
        Returns:
            Optional[ModelMetadata]: Latest model metadata if found
        """
        models = self.list_models(model_type=model_type, status=ModelStatus.READY)
        return models[0] if models else None
    
    def deprecate_model(self, model_id: str):
        """
        Mark a model as deprecated.
        
        Args:
            model_id: Model identifier
            
        Raises:
            ModelVersionError: If model not found
        """
        try:
            if model_id not in self.metadata:
                raise ModelVersionError(f"Model {model_id} not found")
            
            self.metadata[model_id].status = ModelStatus.DEPRECATED
            self._save_model_registry()
            
            # Unload from memory if loaded
            if model_id in self.models:
                self.unload_model(model_id)
            
            logger.info(f"Model {model_id} marked as deprecated")
            
        except Exception as e:
            logger.error("Model deprecation failed", exc_info=e, model_id=model_id)
            raise ModelVersionError(f"Failed to deprecate model {model_id}: {str(e)}")
    
    def rollback_to_version(self, model_type: ModelType, version: str) -> Optional[str]:
        """
        Rollback to a specific model version.
        
        Args:
            model_type: Type of model
            version: Target version
            
        Returns:
            Optional[str]: Model ID if rollback successful
            
        Raises:
            ModelVersionError: If rollback fails
        """
        try:
            # Find model with specified version
            target_model = None
            for metadata in self.metadata.values():
                if (metadata.model_type == model_type and 
                    metadata.version == version and 
                    metadata.status != ModelStatus.DEPRECATED):
                    target_model = metadata
                    break
            
            if not target_model:
                raise ModelVersionError(
                    f"No {model_type.value} model found with version {version}"
                )
            
            # Deprecate current latest model
            current_latest = self.get_latest_model(model_type)
            if current_latest and current_latest.model_id != target_model.model_id:
                self.deprecate_model(current_latest.model_id)
            
            # Load target model
            self.load_model(target_model.model_id, force_reload=True)
            
            logger.info(
                "Model rollback successful",
                model_type=model_type.value,
                version=version,
                model_id=target_model.model_id
            )
            
            return target_model.model_id
            
        except Exception as e:
            logger.error("Model rollback failed", exc_info=e)
            raise ModelVersionError(f"Failed to rollback to version {version}: {str(e)}")
    
    def get_device_info(self) -> Dict[str, Any]:
        """
        Get information about the compute device.
        
        Returns:
            Dict[str, Any]: Device information
        """
        info = {
            "device_type": self.device.type,
            "device_index": self.device.index if self.device.type == 'cuda' else None,
            "cuda_available": torch.cuda.is_available(),
            "pytorch_version": torch.__version__
        }
        
        if torch.cuda.is_available():
            info.update({
                "gpu_count": torch.cuda.device_count(),
                "current_device": torch.cuda.current_device(),
                "device_name": torch.cuda.get_device_name(0),
                "memory_allocated": torch.cuda.memory_allocated(0),
                "memory_reserved": torch.cuda.memory_reserved(0),
                "memory_total": torch.cuda.get_device_properties(0).total_memory
            })
        
        return info
    
    def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on model service.
        
        Returns:
            Dict[str, Any]: Health check results
        """
        try:
            health = {
                "status": "healthy",
                "timestamp": datetime.utcnow().isoformat(),
                "device_info": self.get_device_info(),
                "loaded_models": len(self.models),
                "registered_models": len(self.metadata),
                "model_directory": str(self.model_dir),
                "registry_exists": self.registry_path.exists()
            }
            
            # Check model statuses
            status_counts = {}
            for metadata in self.metadata.values():
                status = metadata.status.value
                status_counts[status] = status_counts.get(status, 0) + 1
            
            health["model_status_counts"] = status_counts
            
            return health
            
        except Exception as e:
            logger.error("Health check failed", exc_info=e)
            return {
                "status": "unhealthy",
                "timestamp": datetime.utcnow().isoformat(),
                "error": str(e)
            }


# Global model service instance
_model_service: Optional[ModelService] = None


def get_model_service() -> ModelService:
    """Get the global model service instance."""
    global _model_service
    if _model_service is None:
        _model_service = ModelService()
    return _model_service


def initialize_model_service() -> ModelService:
    """Initialize the model service."""
    return get_model_service()