"""
Pydantic schemas for voice analysis API.

This module defines the request and response schemas for voice analysis
endpoints, ensuring proper data validation and serialization.
"""

from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class SeverityLevel(str, Enum):
    """Depression severity levels."""
    NORMAL = "normal"
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class VoiceAnalysisCreateRequest(BaseModel):
    """Request schema for creating voice analysis."""
    patient_id: str = Field(..., description="Patient UUID")
    generate_spectrogram: bool = Field(True, description="Whether to generate spectrogram visualization")
    store_results: bool = Field(True, description="Whether to store results in database")
    
    @validator('patient_id')
    def validate_patient_id(cls, v):
        """Validate patient ID format."""
        import uuid
        try:
            uuid.UUID(v)
        except ValueError:
            raise ValueError('Invalid patient ID format')
        return v


class VoiceAnalysisResponse(BaseModel):
    """Response schema for voice analysis results."""
    analysis_id: str = Field(..., description="Analysis UUID")
    patient_id: str = Field(..., description="Patient UUID")
    depression_score: float = Field(..., ge=0, le=100, description="Depression score (0-100)")
    severity_level: SeverityLevel = Field(..., description="Depression severity classification")
    confidence: float = Field(..., ge=0, le=1, description="Model confidence (0-1)")
    duration_seconds: float = Field(..., gt=0, description="Audio duration in seconds")
    model_version: str = Field(..., description="Model version used for analysis")
    has_spectrogram: bool = Field(..., description="Whether spectrogram is available")
    attention_weights: Optional[List[float]] = Field(None, description="Attention weights over time steps")
    created_at: datetime = Field(..., description="Analysis timestamp")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class VoiceAnalysisListResponse(BaseModel):
    """Response schema for list of voice analyses."""
    analyses: List[VoiceAnalysisResponse] = Field(..., description="List of voice analyses")
    total_count: int = Field(..., ge=0, description="Total number of analyses")
    limit: int = Field(..., ge=1, le=100, description="Results limit")
    offset: int = Field(..., ge=0, description="Results offset")


class VoiceAnalysisStatsResponse(BaseModel):
    """Response schema for voice analysis statistics."""
    total_analyses: int = Field(..., ge=0, description="Total number of analyses")
    analyses_by_severity: Dict[str, int] = Field(..., description="Count of analyses by severity level")
    average_confidence: float = Field(..., ge=0, le=1, description="Average model confidence")
    average_duration: float = Field(..., ge=0, description="Average audio duration in seconds")
    model_version: str = Field(..., description="Current model version")
    service_uptime: float = Field(..., ge=0, description="Service uptime in seconds")


class VoiceAnalysisErrorResponse(BaseModel):
    """Response schema for voice analysis errors."""
    error: str = Field(..., description="Error message")
    error_code: str = Field(..., description="Error code")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error details")


class ModelInfoResponse(BaseModel):
    """Response schema for model information."""
    model_type: str = Field(..., description="Type of model")
    model_version: str = Field(..., description="Model version")
    device: str = Field(..., description="Device used for inference")
    model_loaded_at: Optional[datetime] = Field(None, description="When model was loaded")
    config: Dict[str, Any] = Field(..., description="Model configuration")
    parameters: Dict[str, int] = Field(..., description="Model parameter counts")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class HealthCheckResponse(BaseModel):
    """Response schema for health check."""
    service: str = Field(..., description="Service name")
    status: str = Field(..., description="Service status")
    timestamp: datetime = Field(..., description="Health check timestamp")
    model_loaded: bool = Field(..., description="Whether model is loaded")
    model_version: str = Field(..., description="Model version")
    device: str = Field(..., description="Device used for inference")
    analyses_processed: int = Field(..., ge=0, description="Number of analyses processed")
    uptime_seconds: float = Field(..., ge=0, description="Service uptime in seconds")
    audio_service: Optional[str] = Field(None, description="Audio service status")
    error: Optional[str] = Field(None, description="Error message if unhealthy")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class AudioUploadRequest(BaseModel):
    """Request schema for audio upload validation."""
    filename: str = Field(..., description="Audio filename")
    content_type: str = Field(..., description="Audio content type")
    size: int = Field(..., gt=0, le=50*1024*1024, description="File size in bytes (max 50MB)")
    
    @validator('content_type')
    def validate_content_type(cls, v):
        """Validate audio content type."""
        allowed_types = [
            'audio/wav', 'audio/wave', 'audio/x-wav',
            'audio/mpeg', 'audio/mp3',
            'audio/flac',
            'audio/ogg',
            'audio/mp4', 'audio/m4a'
        ]
        if v.lower() not in allowed_types:
            raise ValueError(f'Unsupported audio format: {v}')
        return v
    
    @validator('filename')
    def validate_filename(cls, v):
        """Validate audio filename extension."""
        if not v:
            raise ValueError('Filename is required')
        
        extension = v.lower().split('.')[-1]
        allowed_extensions = ['wav', 'mp3', 'flac', 'ogg', 'm4a']
        
        if extension not in allowed_extensions:
            raise ValueError(f'Unsupported file extension: {extension}')
        
        return v


class VoiceAnalysisFilters(BaseModel):
    """Filters for voice analysis queries."""
    severity_levels: Optional[List[SeverityLevel]] = Field(None, description="Filter by severity levels")
    min_confidence: Optional[float] = Field(None, ge=0, le=1, description="Minimum confidence threshold")
    max_confidence: Optional[float] = Field(None, ge=0, le=1, description="Maximum confidence threshold")
    min_score: Optional[float] = Field(None, ge=0, le=100, description="Minimum depression score")
    max_score: Optional[float] = Field(None, ge=0, le=100, description="Maximum depression score")
    date_from: Optional[datetime] = Field(None, description="Filter analyses from this date")
    date_to: Optional[datetime] = Field(None, description="Filter analyses to this date")
    model_versions: Optional[List[str]] = Field(None, description="Filter by model versions")
    
    @validator('max_confidence')
    def validate_confidence_range(cls, v, values):
        """Validate confidence range."""
        if v is not None and 'min_confidence' in values and values['min_confidence'] is not None:
            if v < values['min_confidence']:
                raise ValueError('max_confidence must be greater than or equal to min_confidence')
        return v
    
    @validator('max_score')
    def validate_score_range(cls, v, values):
        """Validate score range."""
        if v is not None and 'min_score' in values and values['min_score'] is not None:
            if v < values['min_score']:
                raise ValueError('max_score must be greater than or equal to min_score')
        return v
    
    @validator('date_to')
    def validate_date_range(cls, v, values):
        """Validate date range."""
        if v is not None and 'date_from' in values and values['date_from'] is not None:
            if v < values['date_from']:
                raise ValueError('date_to must be greater than or equal to date_from')
        return v


class VoiceAnalysisSummary(BaseModel):
    """Summary statistics for voice analyses."""
    patient_id: str = Field(..., description="Patient UUID")
    total_analyses: int = Field(..., ge=0, description="Total number of analyses")
    latest_analysis: Optional[datetime] = Field(None, description="Date of latest analysis")
    average_score: Optional[float] = Field(None, ge=0, le=100, description="Average depression score")
    score_trend: Optional[str] = Field(None, description="Score trend (improving/stable/worsening)")
    severity_distribution: Dict[str, int] = Field(default_factory=dict, description="Distribution by severity")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class BatchVoiceAnalysisRequest(BaseModel):
    """Request schema for batch voice analysis."""
    analyses: List[VoiceAnalysisCreateRequest] = Field(..., min_items=1, max_items=10, description="List of analysis requests")
    
    @validator('analyses')
    def validate_unique_patients(cls, v):
        """Validate that patient IDs are unique in batch."""
        patient_ids = [analysis.patient_id for analysis in v]
        if len(patient_ids) != len(set(patient_ids)):
            raise ValueError('Duplicate patient IDs in batch request')
        return v


class BatchVoiceAnalysisResponse(BaseModel):
    """Response schema for batch voice analysis."""
    results: List[VoiceAnalysisResponse] = Field(..., description="List of analysis results")
    success_count: int = Field(..., ge=0, description="Number of successful analyses")
    error_count: int = Field(..., ge=0, description="Number of failed analyses")
    errors: List[VoiceAnalysisErrorResponse] = Field(default_factory=list, description="List of errors")


class VoiceAnalysisExportRequest(BaseModel):
    """Request schema for exporting voice analysis data."""
    patient_ids: Optional[List[str]] = Field(None, description="List of patient IDs to export")
    date_from: Optional[datetime] = Field(None, description="Export analyses from this date")
    date_to: Optional[datetime] = Field(None, description="Export analyses to this date")
    format: str = Field("csv", description="Export format (csv, json)")
    include_audio_features: bool = Field(False, description="Whether to include audio features")
    anonymize: bool = Field(True, description="Whether to anonymize patient data")
    
    @validator('format')
    def validate_format(cls, v):
        """Validate export format."""
        allowed_formats = ['csv', 'json']
        if v.lower() not in allowed_formats:
            raise ValueError(f'Unsupported export format: {v}')
        return v.lower()
    
    @validator('patient_ids')
    def validate_patient_ids(cls, v):
        """Validate patient ID formats."""
        if v is not None:
            import uuid
            for patient_id in v:
                try:
                    uuid.UUID(patient_id)
                except ValueError:
                    raise ValueError(f'Invalid patient ID format: {patient_id}')
        return v