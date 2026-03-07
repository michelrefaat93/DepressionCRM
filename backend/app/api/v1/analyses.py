"""
Analyses API router - Wrapper for text and voice analysis endpoints.

This module provides unified /analyses/text and /analyses/voice endpoints
that wrap the existing text-analysis and voice-analysis routers.
"""

from fastapi import APIRouter, Depends
from app.api.v1 import text_analysis
from app.api.dependencies import get_current_user
from app.models.user import User

router = APIRouter(prefix="/analyses")

# Text analysis endpoints
@router.post("/text")
async def create_text_analysis(
    request: text_analysis.TextAnalysisRequest,
    include_feature_importance: bool = False,
    current_user: User = Depends(get_current_user),
    analysis_service: text_analysis.TextAnalysisService = Depends(text_analysis.get_text_analysis_service)
):
    """
    Create a text analysis (wrapper for /text-analysis/analyze).
    """
    return await text_analysis.analyze_text(
        request=request,
        include_feature_importance=include_feature_importance,
        current_user=current_user,
        analysis_service=analysis_service
    )
