"""
Voice Analysis API endpoints.

This module provides REST API endpoints for voice-based depression analysis,
including audio upload, analysis processing, result retrieval, and spectrogram
visualization for clinical review.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime
import structlog

from app.core.database import get_db
from app.api.dependencies import get_current_user
try:
    from app.models.database import User
except ImportError:
    User = None
from app.services.voice_analysis_service import (
    VoiceAnalysisService,
    VoiceAnalysisRequest,
    VoiceAnalysisResult,
    VoiceAnalysisStats,
    VoiceAnalysisError,
    get_voice_analysis_service
)
from app.schemas.voice_analysis import (
    VoiceAnalysisResponse,
    VoiceAnalysisListResponse,
    VoiceAnalysisStatsResponse,
    VoiceAnalysisCreateRequest
)

logger = structlog.get_logger()

router = APIRouter(prefix="/voice-analysis", tags=["voice-analysis"])


@router.post("/analyze", response_model=VoiceAnalysisResponse)
async def analyze_voice(
    patient_id: str,
    audio_file: UploadFile = File(...),
    generate_spectrogram: bool = True,
    store_results: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Analyze voice recording for depression indicators.
    
    This endpoint accepts an audio file upload and performs comprehensive
    voice analysis using the CNN-LSTM model to detect depression indicators.
    
    Args:
        patient_id: UUID of the patient
        audio_file: Audio file upload (WAV, MP3, FLAC, OGG, M4A)
        generate_spectrogram: Whether to generate spectrogram visualization
        store_results: Whether to store results in database
        current_user: Current authenticated user
        db: Database session
        voice_service: Voice analysis service
        
    Returns:
        VoiceAnalysisResponse: Analysis results with depression score and severity
        
    Raises:
        HTTPException: If analysis fails or validation errors occur
    """
    try:
        # Check permissions
        require_permissions(current_user, ["voice_analysis"])
        
        # Validate patient ID format
        try:
            uuid.UUID(patient_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid patient ID format"
            )
        
        # Validate audio file
        if not audio_file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Audio file is required"
            )
        
        # Check file size (50MB limit)
        if audio_file.size and audio_file.size > 50 * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Audio file too large (maximum 50MB)"
            )
        
        # Read audio data
        audio_data = await audio_file.read()
        
        if not audio_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Audio file is empty"
            )
        
        # Determine audio format from filename
        audio_format = "wav"  # default
        if audio_file.filename:
            extension = audio_file.filename.lower().split('.')[-1]
            if extension in ["wav", "mp3", "flac", "ogg", "m4a"]:
                audio_format = extension
        
        # Create analysis request
        request = VoiceAnalysisRequest(
            patient_id=patient_id,
            user_id=str(current_user.id),
            audio_data=audio_data,
            audio_format=audio_format,
            generate_spectrogram=generate_spectrogram,
            store_results=store_results
        )
        
        # Perform analysis
        logger.info(
            "Starting voice analysis",
            patient_id=patient_id,
            user_id=str(current_user.id),
            filename=audio_file.filename,
            file_size=len(audio_data)
        )
        
        result = await voice_service.analyze_voice(request, db if store_results else None)
        
        # Convert to response format
        response = VoiceAnalysisResponse(
            analysis_id=result.analysis_id,
            patient_id=result.patient_id,
            depression_score=result.depression_score,
            severity_level=result.severity_level,
            confidence=result.confidence,
            duration_seconds=result.duration_seconds,
            model_version=result.model_version,
            has_spectrogram=result.spectrogram_image is not None,
            attention_weights=result.attention_weights,
            created_at=result.created_at,
            metadata=result.metadata
        )
        
        logger.info(
            "Voice analysis completed",
            analysis_id=result.analysis_id,
            patient_id=patient_id,
            depression_score=result.depression_score,
            severity=result.severity_level,
            confidence=result.confidence
        )
        
        return response
        
    except VoiceAnalysisError as e:
        logger.error("Voice analysis failed", error=str(e), patient_id=patient_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Unexpected error in voice analysis", error=str(e), patient_id=patient_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error during voice analysis"
        )


@router.get("/results/{analysis_id}", response_model=VoiceAnalysisResponse)
async def get_analysis_result(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Retrieve voice analysis result by ID.
    
    Args:
        analysis_id: Analysis ID
        current_user: Current authenticated user
        db: Database session
        voice_service: Voice analysis service
        
    Returns:
        VoiceAnalysisResponse: Analysis result
        
    Raises:
        HTTPException: If analysis not found or access denied
    """
    try:
        # Check permissions
        require_permissions(current_user, ["voice_analysis"])
        
        # Validate analysis ID format
        try:
            uuid.UUID(analysis_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid analysis ID format"
            )
        
        # Get analysis result
        result = voice_service.get_analysis_by_id(analysis_id, db)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Analysis not found"
            )
        
        # Convert to response format
        response = VoiceAnalysisResponse(
            analysis_id=result.analysis_id,
            patient_id=result.patient_id,
            depression_score=result.depression_score,
            severity_level=result.severity_level,
            confidence=result.confidence,
            duration_seconds=result.duration_seconds,
            model_version=result.model_version,
            has_spectrogram=result.spectrogram_image is not None,
            attention_weights=result.attention_weights,
            created_at=result.created_at,
            metadata=result.metadata
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving analysis result", analysis_id=analysis_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/patients/{patient_id}/analyses", response_model=VoiceAnalysisListResponse)
async def get_patient_voice_analyses(
    patient_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Get voice analyses for a patient.
    
    Args:
        patient_id: Patient ID
        limit: Maximum number of results (1-100)
        offset: Offset for pagination
        current_user: Current authenticated user
        db: Database session
        voice_service: Voice analysis service
        
    Returns:
        VoiceAnalysisListResponse: List of analysis results
        
    Raises:
        HTTPException: If patient not found or access denied
    """
    try:
        # Check permissions
        require_permissions(current_user, ["voice_analysis"])
        
        # Validate patient ID format
        try:
            uuid.UUID(patient_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid patient ID format"
            )
        
        # Get analyses
        results = voice_service.get_patient_analyses(patient_id, db, limit, offset)
        
        # Convert to response format
        analyses = []
        for result in results:
            analysis = VoiceAnalysisResponse(
                analysis_id=result.analysis_id,
                patient_id=result.patient_id,
                depression_score=result.depression_score,
                severity_level=result.severity_level,
                confidence=result.confidence,
                duration_seconds=result.duration_seconds,
                model_version=result.model_version,
                has_spectrogram=result.spectrogram_image is not None,
                attention_weights=None,  # Don't include in list view
                created_at=result.created_at,
                metadata={}  # Minimal metadata for list view
            )
            analyses.append(analysis)
        
        response = VoiceAnalysisListResponse(
            analyses=analyses,
            total_count=len(analyses),
            limit=limit,
            offset=offset
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving patient analyses", patient_id=patient_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/spectrogram/{analysis_id}")
async def get_spectrogram(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Get spectrogram visualization for an analysis.
    
    Args:
        analysis_id: Analysis ID
        current_user: Current authenticated user
        db: Database session
        voice_service: Voice analysis service
        
    Returns:
        Response: PNG image of spectrogram
        
    Raises:
        HTTPException: If spectrogram not found or access denied
    """
    try:
        # Check permissions
        require_permissions(current_user, ["voice_analysis"])
        
        # Validate analysis ID format
        try:
            uuid.UUID(analysis_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid analysis ID format"
            )
        
        # Get spectrogram image
        image_data = voice_service.get_spectrogram_image(analysis_id, db)
        
        if not image_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Spectrogram not found"
            )
        
        return Response(
            content=image_data,
            media_type="image/png",
            headers={"Content-Disposition": f"inline; filename=spectrogram_{analysis_id}.png"}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving spectrogram", analysis_id=analysis_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/stats", response_model=VoiceAnalysisStatsResponse)
async def get_voice_analysis_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Get voice analysis service statistics.
    
    Args:
        current_user: Current authenticated user
        db: Database session
        voice_service: Voice analysis service
        
    Returns:
        VoiceAnalysisStatsResponse: Service statistics
        
    Raises:
        HTTPException: If access denied
    """
    try:
        # Check permissions (admin only)
        require_permissions(current_user, ["admin"])
        
        # Get statistics
        stats = voice_service.get_service_stats(db)
        
        response = VoiceAnalysisStatsResponse(
            total_analyses=stats.total_analyses,
            analyses_by_severity=stats.analyses_by_severity,
            average_confidence=stats.average_confidence,
            average_duration=stats.average_duration,
            model_version=stats.model_version,
            service_uptime=stats.service_uptime
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving voice analysis stats", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@router.get("/health")
async def voice_analysis_health_check(
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Health check for voice analysis service.
    
    Args:
        voice_service: Voice analysis service
        
    Returns:
        Dict[str, Any]: Health check results
    """
    try:
        health_status = voice_service.health_check()
        
        # Return appropriate HTTP status based on health
        if health_status.get('status') == 'healthy':
            return health_status
        else:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=health_status
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Health check failed"
        )


@router.get("/model-info")
async def get_model_info(
    current_user: User = Depends(get_current_user),
    voice_service: VoiceAnalysisService = Depends(get_voice_analysis_service)
):
    """
    Get voice model information.
    
    Args:
        current_user: Current authenticated user
        voice_service: Voice analysis service
        
    Returns:
        Dict[str, Any]: Model information
        
    Raises:
        HTTPException: If access denied or model not loaded
    """
    try:
        # Check permissions
        require_permissions(current_user, ["voice_analysis"])
        
        if voice_service.model is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Model not loaded"
            )
        
        model_info = voice_service.model.get_model_info()
        model_info.update({
            'model_version': voice_service.model_version,
            'device': str(voice_service.device),
            'model_loaded_at': voice_service.model_loaded_at.isoformat() if voice_service.model_loaded_at else None
        })
        
        return model_info
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving model info", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )