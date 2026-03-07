"""
Analysis Results API endpoints.

Provides comprehensive API for managing analysis results from both
text and voice analyses, including storage, retrieval, querying,
and statistical analysis with proper security and audit logging.
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field, validator
from sqlalchemy.orm import Session
import structlog

from app.services.analysis_result_service import (
    get_analysis_result_service,
    AnalysisResultService,
    AnalysisFilter,
    AnalysisType,
    SortOrder,
    AnalysisResultError
)
from app.models.analysis import SeverityLevel
from app.api.dependencies import get_current_user
from app.models.user import User
from app.core.database import get_db

router = APIRouter(prefix="/analysis-results", tags=["analysis-results"])
security = HTTPBearer()
logger = structlog.get_logger()


# Pydantic models for request/response
class AnalysisFilterRequest(BaseModel):
    """Request model for filtering analyses."""
    patient_id: Optional[str] = None
    user_id: Optional[str] = None
    analysis_type: AnalysisType = AnalysisType.ALL
    severity_levels: Optional[List[SeverityLevel]] = None
    model_versions: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    min_score: Optional[float] = Field(None, ge=0, le=100)
    max_score: Optional[float] = Field(None, ge=0, le=100)
    min_confidence: Optional[float] = Field(None, ge=0, le=1)
    limit: int = Field(50, ge=1, le=1000)
    offset: int = Field(0, ge=0)
    sort_by: str = Field("created_at", pattern="^(created_at|depression_score)$")
    sort_order: SortOrder = SortOrder.DESC
    
    @validator('max_score')
    def validate_score_range(cls, v, values):
        if v is not None and 'min_score' in values and values['min_score'] is not None:
            if v < values['min_score']:
                raise ValueError('max_score must be greater than or equal to min_score')
        return v


class AnalysisResultSummaryResponse(BaseModel):
    """Response model for analysis result summary."""
    id: str
    patient_id: str
    user_id: str
    analysis_type: AnalysisType
    depression_score: float
    severity_level: SeverityLevel
    confidence_score: Optional[float]
    model_version: str
    created_at: datetime
    processing_time_ms: Optional[float]
    word_count: Optional[int] = None  # Text analysis
    duration_seconds: Optional[float] = None  # Voice analysis


class AnalysisResultDetailResponse(BaseModel):
    """Response model for detailed analysis result."""
    summary: AnalysisResultSummaryResponse
    input_data: Optional[str] = None
    feature_importance: Optional[Dict[str, Any]] = None
    attention_weights: Optional[List[float]] = None
    preprocessing_metadata: Optional[Dict[str, Any]] = None
    quality_metrics: Optional[Dict[str, Any]] = None
    patient_info: Optional[Dict[str, str]] = None
    analyst_info: Optional[Dict[str, str]] = None


class AnalysisStatisticsResponse(BaseModel):
    """Response model for analysis statistics."""
    total_analyses: int
    text_analyses: int
    voice_analyses: int
    analyses_by_severity: Dict[str, int]
    analyses_by_model_version: Dict[str, int]
    average_depression_score: float
    average_confidence: float
    date_range: List[Optional[datetime]]
    most_active_analysts: List[Dict[str, Any]]
    recent_activity: List[AnalysisResultSummaryResponse]


@router.get("/", response_model=List[AnalysisResultSummaryResponse])
async def query_analyses(
    patient_id: Optional[str] = Query(None, description="Filter by patient ID"),
    user_id: Optional[str] = Query(None, description="Filter by analyst ID"),
    analysis_type: AnalysisType = Query(AnalysisType.ALL, description="Type of analysis"),
    severity_levels: Optional[List[SeverityLevel]] = Query(None, description="Filter by severity levels"),
    model_versions: Optional[List[str]] = Query(None, description="Filter by model versions"),
    date_from: Optional[datetime] = Query(None, description="Start date filter"),
    date_to: Optional[datetime] = Query(None, description="End date filter"),
    min_score: Optional[float] = Query(None, ge=0, le=100, description="Minimum depression score"),
    max_score: Optional[float] = Query(None, ge=0, le=100, description="Maximum depression score"),
    min_confidence: Optional[float] = Query(None, ge=0, le=1, description="Minimum confidence score"),
    limit: int = Query(50, ge=1, le=1000, description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    sort_by: str = Query("created_at", pattern="^(created_at|depression_score)$", description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort order"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[AnalysisResultSummaryResponse]:
    """
    Query analysis results with comprehensive filtering options.
    
    Args:
        Various filter parameters
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List[AnalysisResultSummaryResponse]: Filtered analysis results
    """
    try:
        service = get_analysis_result_service()
        
        # Create filter
        analysis_filter = AnalysisFilter(
            patient_id=patient_id,
            user_id=user_id,
            analysis_type=analysis_type,
            severity_levels=severity_levels,
            model_versions=model_versions,
            date_from=date_from,
            date_to=date_to,
            min_score=min_score,
            max_score=max_score,
            min_confidence=min_confidence,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order
        )
        
        # Query analyses
        results = service.query_analyses(analysis_filter, db)
        
        # Convert to response models
        response_results = []
        for result in results:
            response_result = AnalysisResultSummaryResponse(
                id=result.id,
                patient_id=result.patient_id,
                user_id=result.user_id,
                analysis_type=result.analysis_type,
                depression_score=result.depression_score,
                severity_level=result.severity_level,
                confidence_score=result.confidence_score,
                model_version=result.model_version,
                created_at=result.created_at,
                processing_time_ms=result.processing_time_ms,
                word_count=result.word_count,
                duration_seconds=result.duration_seconds
            )
            response_results.append(response_result)
        
        logger.info(
            "Analysis results queried",
            user_id=current_user.id,
            filter_patient_id=patient_id,
            analysis_type=analysis_type.value,
            results_count=len(response_results)
        )
        
        return response_results
        
    except AnalysisResultError as e:
        logger.error("Analysis query failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error querying analyses", exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to query analysis results"
        )


@router.get("/{analysis_id}", response_model=AnalysisResultDetailResponse)
async def get_analysis_by_id(
    analysis_id: str,
    analysis_type: Optional[AnalysisType] = Query(None, description="Type of analysis (optional)"),
    include_sensitive_data: bool = Query(False, description="Include decrypted sensitive data"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> AnalysisResultDetailResponse:
    """
    Get detailed analysis result by ID.
    
    Args:
        analysis_id: Analysis UUID
        analysis_type: Type of analysis (optional, will auto-detect)
        include_sensitive_data: Whether to decrypt sensitive data
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        AnalysisResultDetailResponse: Detailed analysis result
    """
    try:
        service = get_analysis_result_service()
        
        # Check permissions for sensitive data
        if include_sensitive_data and current_user.role not in ["Admin", "Doctor"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to access sensitive data"
            )
        
        # Get analysis
        result = service.get_analysis_by_id(
            analysis_id, analysis_type, include_sensitive_data, db
        )
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Analysis not found"
            )
        
        # Convert to response model
        summary_response = AnalysisResultSummaryResponse(
            id=result.summary.id,
            patient_id=result.summary.patient_id,
            user_id=result.summary.user_id,
            analysis_type=result.summary.analysis_type,
            depression_score=result.summary.depression_score,
            severity_level=result.summary.severity_level,
            confidence_score=result.summary.confidence_score,
            model_version=result.summary.model_version,
            created_at=result.summary.created_at,
            processing_time_ms=result.summary.processing_time_ms,
            word_count=result.summary.word_count,
            duration_seconds=result.summary.duration_seconds
        )
        
        response = AnalysisResultDetailResponse(
            summary=summary_response,
            input_data=result.input_data,
            feature_importance=result.feature_importance,
            attention_weights=result.attention_weights,
            preprocessing_metadata=result.preprocessing_metadata,
            quality_metrics=result.quality_metrics,
            patient_info=result.patient_info,
            analyst_info=result.analyst_info
        )
        
        logger.info(
            "Analysis result retrieved",
            user_id=current_user.id,
            analysis_id=analysis_id,
            analysis_type=result.summary.analysis_type.value,
            include_sensitive_data=include_sensitive_data
        )
        
        return response
        
    except HTTPException:
        raise
    except AnalysisResultError as e:
        logger.error("Analysis retrieval failed", analysis_id=analysis_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error retrieving analysis", analysis_id=analysis_id, exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve analysis result"
        )


@router.get("/patient/{patient_id}", response_model=List[AnalysisResultSummaryResponse])
async def get_patient_analyses(
    patient_id: str,
    analysis_type: AnalysisType = Query(AnalysisType.ALL, description="Type of analysis"),
    limit: int = Query(50, ge=1, le=1000, description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    sort_by: str = Query("created_at", pattern="^(created_at|depression_score)$", description="Sort field"),
    sort_order: SortOrder = Query(SortOrder.DESC, description="Sort order"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[AnalysisResultSummaryResponse]:
    """
    Get all analyses for a specific patient.
    
    Args:
        patient_id: Patient UUID
        analysis_type: Type of analysis
        limit: Maximum number of results
        offset: Offset for pagination
        sort_by: Sort field
        sort_order: Sort order
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List[AnalysisResultSummaryResponse]: Patient's analysis results
    """
    try:
        service = get_analysis_result_service()
        
        # Create filter for patient
        analysis_filter = AnalysisFilter(
            patient_id=patient_id,
            analysis_type=analysis_type,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order
        )
        
        # Get patient analyses
        results = service.get_patient_analyses(patient_id, analysis_filter, db)
        
        # Convert to response models
        response_results = []
        for result in results:
            response_result = AnalysisResultSummaryResponse(
                id=result.id,
                patient_id=result.patient_id,
                user_id=result.user_id,
                analysis_type=result.analysis_type,
                depression_score=result.depression_score,
                severity_level=result.severity_level,
                confidence_score=result.confidence_score,
                model_version=result.model_version,
                created_at=result.created_at,
                processing_time_ms=result.processing_time_ms,
                word_count=result.word_count,
                duration_seconds=result.duration_seconds
            )
            response_results.append(response_result)
        
        logger.info(
            "Patient analyses retrieved",
            user_id=current_user.id,
            patient_id=patient_id,
            analysis_type=analysis_type.value,
            results_count=len(response_results)
        )
        
        return response_results
        
    except AnalysisResultError as e:
        logger.error("Patient analyses retrieval failed", patient_id=patient_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error retrieving patient analyses", patient_id=patient_id, exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve patient analyses"
        )


@router.get("/statistics/overview", response_model=AnalysisStatisticsResponse)
async def get_analysis_statistics(
    patient_id: Optional[str] = Query(None, description="Filter by patient ID"),
    user_id: Optional[str] = Query(None, description="Filter by analyst ID"),
    date_from: Optional[datetime] = Query(None, description="Start date filter"),
    date_to: Optional[datetime] = Query(None, description="End date filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> AnalysisStatisticsResponse:
    """
    Get comprehensive statistics for analysis results.
    
    Args:
        patient_id: Filter by patient (optional)
        user_id: Filter by analyst (optional)
        date_from: Start date filter (optional)
        date_to: End date filter (optional)
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        AnalysisStatisticsResponse: Comprehensive statistics
    """
    try:
        service = get_analysis_result_service()
        
        # Get statistics
        stats = service.get_analysis_statistics(
            patient_id=patient_id,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            db=db
        )
        
        # Convert recent activity to response models
        recent_activity_response = []
        for activity in stats.recent_activity:
            activity_response = AnalysisResultSummaryResponse(
                id=activity.id,
                patient_id=activity.patient_id,
                user_id=activity.user_id,
                analysis_type=activity.analysis_type,
                depression_score=activity.depression_score,
                severity_level=activity.severity_level,
                confidence_score=activity.confidence_score,
                model_version=activity.model_version,
                created_at=activity.created_at,
                processing_time_ms=activity.processing_time_ms,
                word_count=activity.word_count,
                duration_seconds=activity.duration_seconds
            )
            recent_activity_response.append(activity_response)
        
        # Create response
        response = AnalysisStatisticsResponse(
            total_analyses=stats.total_analyses,
            text_analyses=stats.text_analyses,
            voice_analyses=stats.voice_analyses,
            analyses_by_severity=stats.analyses_by_severity,
            analyses_by_model_version=stats.analyses_by_model_version,
            average_depression_score=stats.average_depression_score,
            average_confidence=stats.average_confidence,
            date_range=[stats.date_range[0], stats.date_range[1]],
            most_active_analysts=stats.most_active_analysts,
            recent_activity=recent_activity_response
        )
        
        logger.info(
            "Analysis statistics retrieved",
            user_id=current_user.id,
            filter_patient_id=patient_id,
            filter_user_id=user_id,
            total_analyses=stats.total_analyses
        )
        
        return response
        
    except AnalysisResultError as e:
        logger.error("Statistics retrieval failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error retrieving statistics", exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve analysis statistics"
        )


@router.delete("/{analysis_id}")
async def delete_analysis(
    analysis_id: str,
    analysis_type: Optional[AnalysisType] = Query(None, description="Type of analysis (optional)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Delete an analysis result with proper audit logging.
    
    Args:
        analysis_id: Analysis UUID
        analysis_type: Type of analysis (optional, will auto-detect)
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Dict[str, Any]: Success message
    """
    try:
        # Check permissions - only Admin and Doctor can delete
        if current_user.role not in ["Admin", "Doctor"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to delete analysis results"
            )
        
        service = get_analysis_result_service()
        
        # Delete analysis
        deleted = service.delete_analysis(
            analysis_id=analysis_id,
            analysis_type=analysis_type,
            user_id=str(current_user.id),
            db=db
        )
        
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Analysis not found"
            )
        
        logger.info(
            "Analysis result deleted",
            user_id=current_user.id,
            analysis_id=analysis_id,
            analysis_type=analysis_type.value if analysis_type else "auto-detect"
        )
        
        return {
            "status": "success",
            "message": "Analysis result deleted successfully",
            "analysis_id": analysis_id
        }
        
    except HTTPException:
        raise
    except AnalysisResultError as e:
        logger.error("Analysis deletion failed", analysis_id=analysis_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error deleting analysis", analysis_id=analysis_id, exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete analysis result"
        )


@router.get("/export/csv")
async def export_analyses_csv(
    patient_id: Optional[str] = Query(None, description="Filter by patient ID"),
    user_id: Optional[str] = Query(None, description="Filter by analyst ID"),
    analysis_type: AnalysisType = Query(AnalysisType.ALL, description="Type of analysis"),
    date_from: Optional[datetime] = Query(None, description="Start date filter"),
    date_to: Optional[datetime] = Query(None, description="End date filter"),
    limit: int = Query(1000, ge=1, le=10000, description="Maximum number of results"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Export analysis results to CSV format.
    
    Args:
        Various filter parameters
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Dict[str, Any]: Export information (in production, would return CSV file)
    """
    try:
        # Check permissions - only Admin and Doctor can export
        if current_user.role not in ["Admin", "Doctor"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to export analysis results"
            )
        
        service = get_analysis_result_service()
        
        # Create filter for export
        analysis_filter = AnalysisFilter(
            patient_id=patient_id,
            user_id=user_id,
            analysis_type=analysis_type,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=0,
            sort_by="created_at",
            sort_order=SortOrder.DESC
        )
        
        # Query analyses for export
        results = service.query_analyses(analysis_filter, db)
        
        # In production, this would generate and return a CSV file
        # For now, return export information
        export_info = {
            "status": "success",
            "message": "Export prepared successfully",
            "export_type": "csv",
            "total_records": len(results),
            "filters": {
                "patient_id": patient_id,
                "user_id": user_id,
                "analysis_type": analysis_type.value,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None
            },
            "exported_at": datetime.utcnow().isoformat(),
            "exported_by": str(current_user.id)
        }
        
        logger.info(
            "Analysis results exported",
            user_id=current_user.id,
            export_type="csv",
            total_records=len(results),
            filter_patient_id=patient_id
        )
        
        return export_info
        
    except HTTPException:
        raise
    except AnalysisResultError as e:
        logger.error("Analysis export failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error("Unexpected error exporting analyses", exc_info=e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to export analysis results"
        )


@router.get("/health")
async def get_service_health(
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get analysis result service health status.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Dict[str, Any]: Service health information
    """
    try:
        service = get_analysis_result_service()
        
        # Basic health check
        health_status = {
            "service": "analysis_results",
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "version": "1.0.0"
        }
        
        # Test database connectivity
        try:
            db = next(get_db())
            # Simple query to test database
            from app.models.analysis import TextAnalysis
            db.query(TextAnalysis).limit(1).all()
            health_status["database"] = "healthy"
            db.close()
        except Exception as e:
            health_status["database"] = "unhealthy"
            health_status["database_error"] = str(e)
            health_status["status"] = "degraded"
        
        # Test security service
        try:
            security_service = service.security_service
            test_data = "health_check_test"
            encrypted = security_service.encrypt_data(test_data)
            decrypted = security_service.decrypt_data(encrypted)
            
            if decrypted == test_data:
                health_status["encryption"] = "healthy"
            else:
                health_status["encryption"] = "unhealthy"
                health_status["status"] = "degraded"
                
        except Exception as e:
            health_status["encryption"] = "unhealthy"
            health_status["encryption_error"] = str(e)
            health_status["status"] = "degraded"
        
        logger.info(
            "Analysis result service health checked",
            user_id=current_user.id,
            status=health_status["status"]
        )
        
        return health_status
        
    except Exception as e:
        logger.error("Health check failed", exc_info=e)
        return {
            "service": "analysis_results",
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }