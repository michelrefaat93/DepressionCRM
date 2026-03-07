"""
Model management API endpoints.

This module provides RESTful API endpoints for AI model management
including loading, versioning, and serving capabilities.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
import uuid

from app.core.database import get_db
from app.api.dependencies import get_current_user, require_permission
from app.models.user import User
from app.services.model_service import (
    get_model_service, ModelService, ModelType, ModelStatus,
    ModelMetadata, ModelLoadError, ModelVersionError
)
from app.core.model_config import (
    get_config_manager, ModelConfigManager,
    TextModelConfig, VoiceModelConfig, TrainingConfig
)

router = APIRouter(prefix="/models", tags=["models"])


# Pydantic models for request/response

class ModelRegisterRequest(BaseModel):
    """Request model for model registration."""
    model_type: ModelType = Field(..., description="Type of model")
    version: str = Field(..., min_length=1, max_length=50, description="Model version")
    name: str = Field(..., min_length=1, max_length=200, description="Model name")
    description: str = Field(..., min_length=1, max_length=1000, description="Model description")
    config_name: Optional[str] = Field(None, description="Configuration name")
    accuracy: Optional[float] = Field(None, ge=0, le=1, description="Model accuracy")
    precision: Optional[float] = Field(None, ge=0, le=1, description="Model precision")
    recall: Optional[float] = Field(None, ge=0, le=1, description="Model recall")
    f1_score: Optional[float] = Field(None, ge=0, le=1, description="Model F1 score")
    roc_auc: Optional[float] = Field(None, ge=0, le=1, description="Model ROC AUC")
    training_data_size: Optional[int] = Field(None, ge=1, description="Training data size")


class ModelResponse(BaseModel):
    """Response model for model information."""
    model_id: str
    model_type: str
    version: str
    name: str
    description: str
    status: str
    created_at: datetime
    accuracy: Optional[float]
    precision: Optional[float]
    recall: Optional[float]
    f1_score: Optional[float]
    roc_auc: Optional[float]
    training_data_size: Optional[int]
    model_size_mb: Optional[float]
    inference_time_ms: Optional[float]
    gpu_compatible: bool
    pytorch_version: Optional[str]
    
    @classmethod
    def from_metadata(cls, metadata: ModelMetadata) -> "ModelResponse":
        """Create response from model metadata."""
        return cls(
            model_id=metadata.model_id,
            model_type=metadata.model_type.value,
            version=metadata.version,
            name=metadata.name,
            description=metadata.description,
            status=metadata.status.value,
            created_at=metadata.created_at,
            accuracy=metadata.accuracy,
            precision=metadata.precision,
            recall=metadata.recall,
            f1_score=metadata.f1_score,
            roc_auc=metadata.roc_auc,
            training_data_size=metadata.training_data_size,
            model_size_mb=metadata.model_size_mb,
            inference_time_ms=metadata.inference_time_ms,
            gpu_compatible=metadata.gpu_compatible,
            pytorch_version=metadata.pytorch_version
        )


class ModelListResponse(BaseModel):
    """Response model for model list."""
    models: List[ModelResponse]
    total_count: int


class DeviceInfoResponse(BaseModel):
    """Response model for device information."""
    device_type: str
    device_index: Optional[int]
    cuda_available: bool
    pytorch_version: str
    gpu_count: Optional[int]
    current_device: Optional[int]
    device_name: Optional[str]
    memory_allocated: Optional[int]
    memory_reserved: Optional[int]
    memory_total: Optional[int]


class HealthCheckResponse(BaseModel):
    """Response model for health check."""
    status: str
    timestamp: str
    device_info: DeviceInfoResponse
    loaded_models: int
    registered_models: int
    model_directory: str
    registry_exists: bool
    model_status_counts: Dict[str, int]


class ConfigResponse(BaseModel):
    """Response model for model configuration."""
    config_type: str
    name: str
    config: Dict[str, Any]


# API Endpoints

@router.post("/register", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
async def register_model(
    model_data: ModelRegisterRequest,
    model_file: UploadFile = File(..., description="Model file (.pth, .pt, or .pkl)"),
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "create"))
):
    """
    Register a new model in the system.
    
    Requires 'models:create' permission.
    """
    try:
        model_service = get_model_service()
        
        # Validate file type
        allowed_extensions = {'.pth', '.pt', '.pkl'}
        file_extension = '.' + model_file.filename.split('.')[-1].lower()
        
        if file_extension not in allowed_extensions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        # Save uploaded file
        import tempfile
        import shutil
        from pathlib import Path
        
        model_dir = Path(model_service.model_dir)
        model_filename = f"{model_data.model_type.value}_{model_data.version}_{uuid.uuid4().hex[:8]}{file_extension}"
        model_path = model_dir / model_filename
        
        with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
            shutil.copyfileobj(model_file.file, tmp_file)
            shutil.move(tmp_file.name, model_path)
        
        # Prepare metrics
        metrics = {}
        if model_data.accuracy is not None:
            metrics['accuracy'] = model_data.accuracy
        if model_data.precision is not None:
            metrics['precision'] = model_data.precision
        if model_data.recall is not None:
            metrics['recall'] = model_data.recall
        if model_data.f1_score is not None:
            metrics['f1_score'] = model_data.f1_score
        if model_data.roc_auc is not None:
            metrics['roc_auc'] = model_data.roc_auc
        
        # Register model
        model_id = model_service.register_model(
            model_type=model_data.model_type,
            version=model_data.version,
            name=model_data.name,
            description=model_data.description,
            file_path=str(model_path),
            metrics=metrics if metrics else None,
            training_data_size=model_data.training_data_size
        )
        
        # Get metadata and return response
        metadata = model_service.get_model_metadata(model_id)
        return ModelResponse.from_metadata(metadata)
        
    except ModelVersionError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to register model"
        )


@router.get("/", response_model=ModelListResponse)
async def list_models(
    model_type: Optional[ModelType] = Query(None, description="Filter by model type"),
    status_filter: Optional[ModelStatus] = Query(None, alias="status", description="Filter by status"),
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    List all registered models.
    
    Requires 'models:read' permission.
    """
    try:
        model_service = get_model_service()
        
        models = model_service.list_models(
            model_type=model_type,
            status=status_filter
        )
        
        model_responses = [ModelResponse.from_metadata(model) for model in models]
        
        return ModelListResponse(
            models=model_responses,
            total_count=len(model_responses)
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list models"
        )


@router.get("/{model_id}", response_model=ModelResponse)
async def get_model(
    model_id: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    Get model information by ID.
    
    Requires 'models:read' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(model_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid model ID format"
        )
    
    try:
        model_service = get_model_service()
        metadata = model_service.get_model_metadata(model_id)
        
        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Model not found"
            )
        
        return ModelResponse.from_metadata(metadata)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve model"
        )


@router.post("/{model_id}/load", status_code=status.HTTP_200_OK)
async def load_model(
    model_id: str,
    force_reload: bool = Query(False, description="Force reload even if already loaded"),
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "update"))
):
    """
    Load a model into memory.
    
    Requires 'models:update' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(model_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid model ID format"
        )
    
    try:
        model_service = get_model_service()
        model_service.load_model(model_id, force_reload=force_reload)
        
        return {"message": f"Model {model_id} loaded successfully"}
        
    except ModelLoadError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load model"
        )


@router.post("/{model_id}/unload", status_code=status.HTTP_200_OK)
async def unload_model(
    model_id: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "update"))
):
    """
    Unload a model from memory.
    
    Requires 'models:update' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(model_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid model ID format"
        )
    
    try:
        model_service = get_model_service()
        model_service.unload_model(model_id)
        
        return {"message": f"Model {model_id} unloaded successfully"}
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to unload model"
        )


@router.post("/{model_id}/deprecate", status_code=status.HTTP_200_OK)
async def deprecate_model(
    model_id: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "delete"))
):
    """
    Mark a model as deprecated.
    
    Requires 'models:delete' permission.
    """
    try:
        # Validate UUID format
        uuid.UUID(model_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid model ID format"
        )
    
    try:
        model_service = get_model_service()
        model_service.deprecate_model(model_id)
        
        return {"message": f"Model {model_id} marked as deprecated"}
        
    except ModelVersionError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to deprecate model"
        )


@router.post("/rollback", response_model=ModelResponse)
async def rollback_model(
    model_type: ModelType = Query(..., description="Model type"),
    version: str = Query(..., description="Target version"),
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "update"))
):
    """
    Rollback to a specific model version.
    
    Requires 'models:update' permission.
    """
    try:
        model_service = get_model_service()
        model_id = model_service.rollback_to_version(model_type, version)
        
        if not model_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No {model_type.value} model found with version {version}"
            )
        
        metadata = model_service.get_model_metadata(model_id)
        return ModelResponse.from_metadata(metadata)
        
    except ModelVersionError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to rollback model"
        )


@router.get("/latest/{model_type}", response_model=ModelResponse)
async def get_latest_model(
    model_type: ModelType,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    Get the latest model of a specific type.
    
    Requires 'models:read' permission.
    """
    try:
        model_service = get_model_service()
        metadata = model_service.get_latest_model(model_type)
        
        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No {model_type.value} model found"
            )
        
        return ModelResponse.from_metadata(metadata)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve latest model"
        )


@router.get("/device/info", response_model=DeviceInfoResponse)
async def get_device_info(
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    Get compute device information.
    
    Requires 'models:read' permission.
    """
    try:
        model_service = get_model_service()
        device_info = model_service.get_device_info()
        
        return DeviceInfoResponse(**device_info)
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve device information"
        )


@router.get("/health", response_model=HealthCheckResponse)
async def health_check(
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    Perform health check on model service.
    
    Requires 'models:read' permission.
    """
    try:
        model_service = get_model_service()
        health_data = model_service.health_check()
        
        if health_data["status"] != "healthy":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=health_data
            )
        
        return HealthCheckResponse(
            status=health_data["status"],
            timestamp=health_data["timestamp"],
            device_info=DeviceInfoResponse(**health_data["device_info"]),
            loaded_models=health_data["loaded_models"],
            registered_models=health_data["registered_models"],
            model_directory=health_data["model_directory"],
            registry_exists=health_data["registry_exists"],
            model_status_counts=health_data["model_status_counts"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Health check failed"
        )


# Configuration management endpoints

@router.get("/configs/{config_type}", response_model=List[str])
async def list_configs(
    config_type: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    List available configurations.
    
    Requires 'models:read' permission.
    """
    if config_type not in ["text", "voice", "training"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid configuration type. Must be 'text', 'voice', or 'training'"
        )
    
    try:
        config_manager = get_config_manager()
        configs = config_manager.list_configs(config_type)
        
        return configs
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list configurations"
        )


@router.get("/configs/{config_type}/{name}", response_model=ConfigResponse)
async def get_config(
    config_type: str,
    name: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(require_permission("models", "read"))
):
    """
    Get a specific configuration.
    
    Requires 'models:read' permission.
    """
    if config_type not in ["text", "voice", "training"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid configuration type. Must be 'text', 'voice', or 'training'"
        )
    
    try:
        config_manager = get_config_manager()
        
        if config_type == "text":
            config = config_manager.load_text_config(name)
        elif config_type == "voice":
            config = config_manager.load_voice_config(name)
        elif config_type == "training":
            config = config_manager.load_training_config(name)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid configuration type"
            )
        
        return ConfigResponse(
            config_type=config_type,
            name=name,
            config=config.to_dict()
        )
        
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration '{name}' not found"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve configuration"
        )