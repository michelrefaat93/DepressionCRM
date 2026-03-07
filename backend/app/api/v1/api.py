"""
Main API router for Depression Analysis CRM v1.

This module aggregates all API endpoints and provides the main router
for the FastAPI application.
"""

from fastapi import APIRouter

# Import routers
from app.api.v1 import auth, patients, models, text_analysis, performance, scalability, analyses
# from app.api.v1.endpoints import voice_analysis, reports

# Create main API router
api_router = APIRouter()

# Health check endpoint
@api_router.get("/health")
async def api_health():
    """API health check endpoint."""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "api_version": "v1"
    }

# Include endpoint routers
api_router.include_router(auth.router, tags=["authentication"])
api_router.include_router(patients.router, tags=["patients"])
api_router.include_router(analyses.router, tags=["analyses"])
api_router.include_router(models.router, tags=["models"])
api_router.include_router(text_analysis.router, prefix="/text-analysis", tags=["text-analysis"])
api_router.include_router(performance.router, tags=["performance"])
api_router.include_router(scalability.router, prefix="/scalability", tags=["scalability"])
# api_router.include_router(voice_analysis.router, prefix="/voice-analysis", tags=["voice-analysis"])
# api_router.include_router(reports.router, prefix="/reports", tags=["reports"])