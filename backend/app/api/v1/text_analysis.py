"""
Text Analysis API endpoints for depression analysis.

This module provides endpoints for text preprocessing and analysis
using the TextPreprocessingService.
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, Depends, status
from pydantic import BaseModel, Field
import structlog

from app.services.text_preprocessing_service import get_text_preprocessing_service, TextPreprocessingService
from app.services.text_analysis_service import get_text_analysis_service, TextAnalysisService, TextAnalysisResult, SeverityLevel
from app.api.dependencies import get_current_user
from app.models.user import User

logger = structlog.get_logger()

router = APIRouter()


class TextAnalysisRequest(BaseModel):
    """Request model for text analysis."""
    text: str = Field(..., description="Text to analyze (20-150 words)")
    patient_id: str = Field(..., description="Patient ID for linking analysis")


class TextValidationResponse(BaseModel):
    """Response model for text validation."""
    is_valid: bool
    word_count: int
    char_count: int
    errors: List[str]
    warnings: List[str]


class TextPreprocessingResponse(BaseModel):
    """Response model for text preprocessing."""
    original_text: str
    cleaned_text: str
    word_count: int
    token_count: int
    filtered_token_count: int
    sequence_length: int
    validation: TextValidationResponse
    metadata: Dict[str, Any]


class BatchTextRequest(BaseModel):
    """Request model for batch text processing."""
    texts: List[str] = Field(..., description="List of texts to process")
    patient_ids: List[str] = Field(..., description="Corresponding patient IDs")


class BatchTextResponse(BaseModel):
    """Response model for batch text processing."""
    processed_count: int
    failed_count: int
    results: List[TextPreprocessingResponse]
    errors: List[Dict[str, Any]]


class TextAnalysisResponse(BaseModel):
    """Response model for text analysis results."""
    text: str
    depression_score: float
    severity_level: str
    severity_confidence: float
    severity_probabilities: Dict[str, float]
    feature_importance: Optional[Dict[str, Any]]
    model_version: str
    analysis_timestamp: str
    processing_time_ms: float
    metadata: Dict[str, Any]


class BatchAnalysisRequest(BaseModel):
    """Request model for batch text analysis."""
    texts: List[str] = Field(..., description="List of texts to analyze")
    patient_ids: List[str] = Field(..., description="Corresponding patient IDs")
    include_feature_importance: bool = Field(default=False, description="Include feature importance in results")


class BatchAnalysisResponse(BaseModel):
    """Response model for batch text analysis."""
    processed_count: int
    failed_count: int
    results: List[TextAnalysisResponse]
    errors: List[Dict[str, Any]]


class ModelInfoResponse(BaseModel):
    """Response model for model information."""
    status: str
    model_info: Dict[str, Any]


class ThresholdUpdateRequest(BaseModel):
    """Request model for updating severity thresholds."""
    thresholds: Dict[str, List[float]] = Field(
        ..., 
        description="Severity thresholds as {level: [min, max]} pairs"
    )


@router.post("/validate", response_model=TextValidationResponse)
async def validate_text(
    text: str,
    current_user: User = Depends(get_current_user),
    preprocessing_service: TextPreprocessingService = Depends(get_text_preprocessing_service)
):
    """
    Validate text input for depression analysis.
    
    Args:
        text: Text to validate
        current_user: Current authenticated user
        preprocessing_service: Text preprocessing service
        
    Returns:
        TextValidationResponse: Validation results
    """
    try:
        logger.info(
            "Text validation requested",
            user_id=current_user.id,
            text_length=len(text)
        )
        
        validation = preprocessing_service.validate_text_input(text)
        
        response = TextValidationResponse(
            is_valid=validation.is_valid,
            word_count=validation.word_count,
            char_count=validation.char_count,
            errors=validation.errors,
            warnings=validation.warnings
        )
        
        logger.info(
            "Text validation completed",
            user_id=current_user.id,
            is_valid=validation.is_valid,
            word_count=validation.word_count
        )
        
        return response
        
    except Exception as e:
        logger.error("Text validation failed", exc_info=e, user_id=current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Text validation failed: {str(e)}"
        )


@router.post("/preprocess", response_model=TextPreprocessingResponse)
async def preprocess_text(
    request: TextAnalysisRequest,
    current_user: User = Depends(get_current_user),
    preprocessing_service: TextPreprocessingService = Depends(get_text_preprocessing_service)
):
    """
    Preprocess text for depression analysis.
    
    Args:
        request: Text analysis request
        current_user: Current authenticated user
        preprocessing_service: Text preprocessing service
        
    Returns:
        TextPreprocessingResponse: Preprocessing results
    """
    try:
        logger.info(
            "Text preprocessing requested",
            user_id=current_user.id,
            patient_id=request.patient_id,
            text_length=len(request.text)
        )
        
        # Preprocess the text
        result = preprocessing_service.preprocess_text(request.text)
        
        # Create validation response
        validation = preprocessing_service.validate_text_input(request.text)
        validation_response = TextValidationResponse(
            is_valid=validation.is_valid,
            word_count=validation.word_count,
            char_count=validation.char_count,
            errors=validation.errors,
            warnings=validation.warnings
        )
        
        response = TextPreprocessingResponse(
            original_text=result.original_text,
            cleaned_text=result.cleaned_text,
            word_count=result.word_count,
            token_count=len(result.tokens),
            filtered_token_count=len(result.filtered_tokens),
            sequence_length=len(result.padded_sequence),
            validation=validation_response,
            metadata=result.metadata
        )
        
        logger.info(
            "Text preprocessing completed",
            user_id=current_user.id,
            patient_id=request.patient_id,
            word_count=result.word_count,
            filtered_tokens=len(result.filtered_tokens)
        )
        
        return response
        
    except Exception as e:
        logger.error(
            "Text preprocessing failed",
            exc_info=e,
            user_id=current_user.id,
            patient_id=request.patient_id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Text preprocessing failed: {str(e)}"
        )


@router.post("/batch-preprocess", response_model=BatchTextResponse)
async def batch_preprocess_texts(
    request: BatchTextRequest,
    current_user: User = Depends(get_current_user),
    preprocessing_service: TextPreprocessingService = Depends(get_text_preprocessing_service)
):
    """
    Batch preprocess multiple texts for depression analysis.
    
    Args:
        request: Batch text processing request
        current_user: Current authenticated user
        preprocessing_service: Text preprocessing service
        
    Returns:
        BatchTextResponse: Batch processing results
    """
    try:
        if len(request.texts) != len(request.patient_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Number of texts must match number of patient IDs"
            )
        
        logger.info(
            "Batch text preprocessing requested",
            user_id=current_user.id,
            text_count=len(request.texts)
        )
        
        results = []
        errors = []
        
        for i, (text, patient_id) in enumerate(zip(request.texts, request.patient_ids)):
            try:
                # Preprocess the text
                result = preprocessing_service.preprocess_text(text)
                
                # Create validation response
                validation = preprocessing_service.validate_text_input(text)
                validation_response = TextValidationResponse(
                    is_valid=validation.is_valid,
                    word_count=validation.word_count,
                    char_count=validation.char_count,
                    errors=validation.errors,
                    warnings=validation.warnings
                )
                
                preprocessing_response = TextPreprocessingResponse(
                    original_text=result.original_text,
                    cleaned_text=result.cleaned_text,
                    word_count=result.word_count,
                    token_count=len(result.tokens),
                    filtered_token_count=len(result.filtered_tokens),
                    sequence_length=len(result.padded_sequence),
                    validation=validation_response,
                    metadata=result.metadata
                )
                
                results.append(preprocessing_response)
                
            except Exception as e:
                error_info = {
                    "index": i,
                    "patient_id": patient_id,
                    "error": str(e),
                    "text_preview": text[:100] + "..." if len(text) > 100 else text
                }
                errors.append(error_info)
                logger.warning(
                    "Failed to preprocess text in batch",
                    error=str(e),
                    index=i,
                    patient_id=patient_id
                )
        
        response = BatchTextResponse(
            processed_count=len(results),
            failed_count=len(errors),
            results=results,
            errors=errors
        )
        
        logger.info(
            "Batch text preprocessing completed",
            user_id=current_user.id,
            processed_count=len(results),
            failed_count=len(errors)
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Batch text preprocessing failed",
            exc_info=e,
            user_id=current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch text preprocessing failed: {str(e)}"
        )


@router.get("/stats")
async def get_preprocessing_stats(
    current_user: User = Depends(get_current_user),
    preprocessing_service: TextPreprocessingService = Depends(get_text_preprocessing_service)
):
    """
    Get text preprocessing service statistics.
    
    Args:
        current_user: Current authenticated user
        preprocessing_service: Text preprocessing service
        
    Returns:
        Dict[str, Any]: Service statistics
    """
    try:
        logger.info("Preprocessing stats requested", user_id=current_user.id)
        
        stats = preprocessing_service.get_preprocessing_stats()
        
        logger.info("Preprocessing stats retrieved", user_id=current_user.id)
        
        return {
            "status": "success",
            "data": stats
        }
        
    except Exception as e:
        logger.error("Failed to get preprocessing stats", exc_info=e, user_id=current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get preprocessing stats: {str(e)}"
        )


@router.post("/build-vocabulary")
async def build_vocabulary(
    texts: List[str],
    current_user: User = Depends(get_current_user),
    preprocessing_service: TextPreprocessingService = Depends(get_text_preprocessing_service)
):
    """
    Build vocabulary from a collection of texts.
    
    Args:
        texts: List of texts to build vocabulary from
        current_user: Current authenticated user
        preprocessing_service: Text preprocessing service
        
    Returns:
        Dict[str, Any]: Vocabulary building results
    """
    try:
        logger.info(
            "Vocabulary building requested",
            user_id=current_user.id,
            text_count=len(texts)
        )
        
        vocabulary = preprocessing_service.build_vocabulary(texts)
        
        response = {
            "status": "success",
            "vocabulary_size": len(vocabulary),
            "max_vocabulary_size": preprocessing_service.vocab_size,
            "texts_processed": len(texts),
            "message": f"Vocabulary built with {len(vocabulary)} words from {len(texts)} texts"
        }
        
        logger.info(
            "Vocabulary building completed",
            user_id=current_user.id,
            vocabulary_size=len(vocabulary),
            texts_processed=len(texts)
        )
        
        return response
        
    except Exception as e:
        logger.error(
            "Vocabulary building failed",
            exc_info=e,
            user_id=current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Vocabulary building failed: {str(e)}"
        )


@router.post("/analyze", response_model=TextAnalysisResponse)
async def analyze_text(
    request: TextAnalysisRequest,
    include_feature_importance: bool = False,
    current_user: User = Depends(get_current_user),
    analysis_service: TextAnalysisService = Depends(get_text_analysis_service)
):
    """
    Analyze text for depression indicators using CNN-LSTM model.
    
    Args:
        request: Text analysis request with text and patient ID
        include_feature_importance: Whether to include feature importance
        current_user: Current authenticated user
        analysis_service: Text analysis service
        
    Returns:
        TextAnalysisResponse: Comprehensive analysis results
    """
    try:
        logger.info(
            "Text analysis requested",
            user_id=current_user.id,
            patient_id=request.patient_id,
            text_length=len(request.text),
            include_feature_importance=include_feature_importance
        )
        
        # Perform text analysis
        result = await analysis_service.analyze_text(
            text=request.text,
            include_feature_importance=include_feature_importance,
            return_attention=True
        )
        
        # Convert result to response model
        feature_importance_data = None
        if result.feature_importance:
            feature_importance_data = {
                "token_importance": result.feature_importance.token_importance,
                "tokens": result.feature_importance.tokens,
                "attention_weights": result.feature_importance.attention_weights,
                "top_features": result.feature_importance.top_features
            }
        
        response = TextAnalysisResponse(
            text=result.text,
            depression_score=result.depression_score,
            severity_level=result.severity_level.value,
            severity_confidence=result.severity_confidence,
            severity_probabilities=result.severity_probabilities,
            feature_importance=feature_importance_data,
            model_version=result.model_version,
            analysis_timestamp=result.analysis_timestamp.isoformat(),
            processing_time_ms=result.processing_time_ms,
            metadata=result.metadata
        )
        
        logger.info(
            "Text analysis completed",
            user_id=current_user.id,
            patient_id=request.patient_id,
            depression_score=result.depression_score,
            severity_level=result.severity_level.value,
            processing_time_ms=result.processing_time_ms
        )
        
        return response
        
    except Exception as e:
        logger.error(
            "Text analysis failed",
            exc_info=e,
            user_id=current_user.id,
            patient_id=request.patient_id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Text analysis failed: {str(e)}"
        )


@router.post("/batch-analyze", response_model=BatchAnalysisResponse)
async def batch_analyze_texts(
    request: BatchAnalysisRequest,
    current_user: User = Depends(get_current_user),
    analysis_service: TextAnalysisService = Depends(get_text_analysis_service)
):
    """
    Batch analyze multiple texts for depression indicators.
    
    Args:
        request: Batch analysis request
        current_user: Current authenticated user
        analysis_service: Text analysis service
        
    Returns:
        BatchAnalysisResponse: Batch analysis results
    """
    try:
        if len(request.texts) != len(request.patient_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Number of texts must match number of patient IDs"
            )
        
        logger.info(
            "Batch text analysis requested",
            user_id=current_user.id,
            text_count=len(request.texts),
            include_feature_importance=request.include_feature_importance
        )
        
        # Perform batch analysis
        results = analysis_service.batch_analyze_texts(
            texts=request.texts,
            include_feature_importance=request.include_feature_importance
        )
        
        # Convert results to response models
        response_results = []
        errors = []
        
        for i, (result, patient_id) in enumerate(zip(results, request.patient_ids)):
            try:
                # Check if this result has an error
                if 'error' in result.metadata:
                    error_info = {
                        "index": i,
                        "patient_id": patient_id,
                        "error": result.metadata['error'],
                        "text_preview": request.texts[i][:100] + "..." if len(request.texts[i]) > 100 else request.texts[i]
                    }
                    errors.append(error_info)
                    continue
                
                # Convert successful result
                feature_importance_data = None
                if result.feature_importance:
                    feature_importance_data = {
                        "token_importance": result.feature_importance.token_importance,
                        "tokens": result.feature_importance.tokens,
                        "attention_weights": result.feature_importance.attention_weights,
                        "top_features": result.feature_importance.top_features
                    }
                
                analysis_response = TextAnalysisResponse(
                    text=result.text,
                    depression_score=result.depression_score,
                    severity_level=result.severity_level.value,
                    severity_confidence=result.severity_confidence,
                    severity_probabilities=result.severity_probabilities,
                    feature_importance=feature_importance_data,
                    model_version=result.model_version,
                    analysis_timestamp=result.analysis_timestamp.isoformat(),
                    processing_time_ms=result.processing_time_ms,
                    metadata=result.metadata
                )
                
                response_results.append(analysis_response)
                
            except Exception as e:
                error_info = {
                    "index": i,
                    "patient_id": patient_id,
                    "error": str(e),
                    "text_preview": request.texts[i][:100] + "..." if len(request.texts[i]) > 100 else request.texts[i]
                }
                errors.append(error_info)
        
        response = BatchAnalysisResponse(
            processed_count=len(response_results),
            failed_count=len(errors),
            results=response_results,
            errors=errors
        )
        
        logger.info(
            "Batch text analysis completed",
            user_id=current_user.id,
            processed_count=len(response_results),
            failed_count=len(errors)
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Batch text analysis failed",
            exc_info=e,
            user_id=current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch text analysis failed: {str(e)}"
        )


@router.get("/model-info", response_model=ModelInfoResponse)
async def get_model_info(
    current_user: User = Depends(get_current_user),
    analysis_service: TextAnalysisService = Depends(get_text_analysis_service)
):
    """
    Get information about the current text analysis model.
    
    Args:
        current_user: Current authenticated user
        analysis_service: Text analysis service
        
    Returns:
        ModelInfoResponse: Model information and configuration
    """
    try:
        logger.info("Model info requested", user_id=current_user.id)
        
        model_info = analysis_service.get_model_info()
        
        response = ModelInfoResponse(
            status="success",
            model_info=model_info
        )
        
        logger.info("Model info retrieved", user_id=current_user.id)
        
        return response
        
    except Exception as e:
        logger.error("Failed to get model info", exc_info=e, user_id=current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get model info: {str(e)}"
        )


@router.post("/update-thresholds")
async def update_severity_thresholds(
    request: ThresholdUpdateRequest,
    current_user: User = Depends(get_current_user),
    analysis_service: TextAnalysisService = Depends(get_text_analysis_service)
):
    """
    Update severity classification thresholds.
    
    Args:
        request: Threshold update request
        current_user: Current authenticated user
        analysis_service: Text analysis service
        
    Returns:
        Dict[str, Any]: Update confirmation
    """
    try:
        logger.info(
            "Threshold update requested",
            user_id=current_user.id,
            thresholds=request.thresholds
        )
        
        # Convert list format to tuple format
        threshold_tuples = {}
        for level, values in request.thresholds.items():
            if len(values) != 2:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Each threshold must have exactly 2 values (min, max), got {len(values)} for {level}"
                )
            threshold_tuples[level] = (values[0], values[1])
        
        # Update thresholds
        analysis_service.update_severity_thresholds(threshold_tuples)
        
        response = {
            "status": "success",
            "message": "Severity thresholds updated successfully",
            "updated_thresholds": request.thresholds
        }
        
        logger.info(
            "Threshold update completed",
            user_id=current_user.id,
            updated_thresholds=request.thresholds
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Threshold update failed",
            exc_info=e,
            user_id=current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Threshold update failed: {str(e)}"
        )