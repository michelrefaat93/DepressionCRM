"""
Report Generation API endpoints.

Provides REST API for report generation and data export including:
- Patient report generation
- CSV export functionality
- Depression score trends
- Statistical summaries

Implements Requirements 7.1, 7.2, 7.3, 7.6, 7.9
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import io

from app.core.database import get_db
from app.api.dependencies import get_current_user
from app.models.user import User
from app.services.report_service import (
    get_report_service,
    ReportService,
    ReportError
)

router = APIRouter(prefix="/api/reports", tags=["reports"])


# Request/Response Models
class PatientReportRequest(BaseModel):
    """Request to generate patient report."""
    patient_id: str = Field(..., description="Patient UUID")
    include_trends: bool = Field(True, description="Include depression score trends")
    include_statistics: bool = Field(True, description="Include statistical summaries")


class CSVExportRequest(BaseModel):
    """Request to export data to CSV."""
    patient_ids: Optional[List[str]] = Field(None, description="Patient UUIDs (None for all)")
    include_analyses: bool = Field(True, description="Include analysis results")
    anonymize: bool = Field(False, description="Remove PII for research export")


class TrendsRequest(BaseModel):
    """Request to calculate depression trends."""
    patient_id: str = Field(..., description="Patient UUID")
    days: int = Field(90, description="Number of days to analyze", ge=1, le=365)


class StatisticsRequest(BaseModel):
    """Request to generate statistical summary."""
    patient_ids: Optional[List[str]] = Field(None, description="Patient UUIDs (None for all)")


@router.post("/patient")
async def generate_patient_report(
    request: PatientReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    report_service: ReportService = Depends(get_report_service)
):
    """
    Generate comprehensive patient report.
    
    Includes patient information, analysis summary, history,
    trends, and statistical summaries.
    
    Requires authentication.
    """
    try:
        report = report_service.generate_patient_report(
            patient_id=request.patient_id,
            include_trends=request.include_trends,
            include_statistics=request.include_statistics,
            db=db
        )
        
        # Log report generation
        await _log_report_access(
            user_id=str(current_user.id),
            report_type="patient_report",
            patient_id=request.patient_id,
            db=db
        )
        
        return report
        
    except ReportError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate report: {str(e)}"
        )


@router.post("/export/csv")
async def export_to_csv(
    request: CSVExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    report_service: ReportService = Depends(get_report_service)
):
    """
    Export patient data to CSV format.
    
    Supports exporting all patients or specific patients.
    Can include analysis results and anonymize for research.
    
    Requires authentication.
    """
    try:
        csv_content = report_service.export_to_csv(
            patient_ids=request.patient_ids,
            include_analyses=request.include_analyses,
            anonymize=request.anonymize,
            db=db
        )
        
        # Log export
        await _log_report_access(
            user_id=str(current_user.id),
            report_type="csv_export",
            patient_id=None,
            details={
                'patient_count': len(request.patient_ids) if request.patient_ids else 'all',
                'anonymize': request.anonymize
            },
            db=db
        )
        
        # Return as downloadable file
        return StreamingResponse(
            io.StringIO(csv_content),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=patient_export_{current_user.id}.csv"
            }
        )
        
    except ReportError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export CSV: {str(e)}"
        )


@router.post("/trends")
async def calculate_trends(
    request: TrendsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    report_service: ReportService = Depends(get_report_service)
):
    """
    Calculate depression score trends over time.
    
    Analyzes text and voice analysis results to identify
    trends in depression scores.
    
    Requires authentication.
    """
    try:
        trends = report_service.calculate_depression_trends(
            patient_id=request.patient_id,
            days=request.days,
            db=db
        )
        
        # Log trend calculation
        await _log_report_access(
            user_id=str(current_user.id),
            report_type="trends_analysis",
            patient_id=request.patient_id,
            db=db
        )
        
        return trends
        
    except ReportError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to calculate trends: {str(e)}"
        )


@router.post("/statistics")
async def generate_statistics(
    request: StatisticsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    report_service: ReportService = Depends(get_report_service)
):
    """
    Generate statistical summary across patients.
    
    Calculates mean, median, min, max, standard deviation,
    and severity distribution for depression scores.
    
    Requires authentication.
    """
    try:
        statistics = report_service.generate_statistical_summary(
            patient_ids=request.patient_ids,
            db=db
        )
        
        # Log statistics generation
        await _log_report_access(
            user_id=str(current_user.id),
            report_type="statistical_summary",
            patient_id=None,
            details={
                'patient_count': len(request.patient_ids) if request.patient_ids else 'all'
            },
            db=db
        )
        
        return statistics
        
    except ReportError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate statistics: {str(e)}"
        )


async def _log_report_access(
    user_id: str,
    report_type: str,
    patient_id: Optional[str],
    db: Session,
    details: Optional[dict] = None
):
    """Log report access for audit trail."""
    try:
        from app.services.audit_service import get_audit_service
        audit_service = get_audit_service()
        
        audit_details = {
            'report_type': report_type
        }
        if details:
            audit_details.update(details)
        
        audit_service.log_event(
            user_id=user_id,
            action=f"report_{report_type}",
            resource_type="report",
            resource_id=patient_id or "multiple",
            details=audit_details,
            db=db
        )
    except Exception as e:
        # Don't fail the request if logging fails
        import structlog
        logger = structlog.get_logger()
        logger.warning("Failed to log report access", error=str(e))
