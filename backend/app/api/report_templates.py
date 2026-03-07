"""
Report Template API endpoints.

Provides REST API for report templates and batch processing including:
- List available templates
- Create custom templates
- Generate reports with templates
- Batch report generation
- Batch CSV export

Implements Requirements 7.7, 7.10
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import io

from app.core.database import get_db
from app.api.dependencies import get_current_user
from app.models.user import User
from app.services.report_template_service import (
    get_template_service,
    ReportTemplateService,
    ReportTemplate,
    TemplateError
)

router = APIRouter(prefix="/api/report-templates", tags=["report-templates"])


# Request/Response Models
class TemplateConfigModel(BaseModel):
    """Template configuration model."""
    include_patient_info: bool = Field(..., description="Include patient information")
    include_analysis_summary: bool = Field(..., description="Include analysis summary")
    include_analysis_history: bool = Field(..., description="Include analysis history")
    include_trends: bool = Field(..., description="Include depression trends")
    include_statistics: bool = Field(..., description="Include statistical summaries")
    anonymize: bool = Field(..., description="Anonymize patient data")
    history_limit: Optional[int] = Field(None, description="Limit analysis history count")


class CreateTemplateRequest(BaseModel):
    """Request to create custom template."""
    template_id: str = Field(..., description="Unique template identifier")
    name: str = Field(..., description="Template name")
    description: str = Field(..., description="Template description")
    config: TemplateConfigModel = Field(..., description="Template configuration")


class GenerateWithTemplateRequest(BaseModel):
    """Request to generate report with template."""
    patient_id: str = Field(..., description="Patient UUID")
    template_name: str = Field(..., description="Template name")


class BatchGenerateRequest(BaseModel):
    """Request to batch generate reports."""
    patient_ids: List[str] = Field(..., description="List of patient UUIDs")
    template_name: str = Field(..., description="Template name")


class BatchExportRequest(BaseModel):
    """Request to batch export CSV."""
    patient_ids: List[str] = Field(..., description="List of patient UUIDs")
    anonymize: bool = Field(False, description="Anonymize for research")
    include_analyses: bool = Field(True, description="Include analysis results")


@router.get("/list")
async def list_templates(
    current_user: User = Depends(get_current_user),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    List all available report templates.
    
    Returns predefined and custom templates with descriptions.
    
    Requires authentication.
    """
    try:
        templates = template_service.list_templates()
        return {
            'templates': templates,
            'count': len(templates)
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list templates: {str(e)}"
        )


@router.get("/{template_name}")
async def get_template(
    template_name: str,
    current_user: User = Depends(get_current_user),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    Get template configuration by name.
    
    Returns complete template configuration.
    
    Requires authentication.
    """
    try:
        template = template_service.get_template(template_name)
        return {
            'template_name': template_name,
            'config': template
        }
    except TemplateError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get template: {str(e)}"
        )


@router.post("/create")
async def create_custom_template(
    request: CreateTemplateRequest,
    current_user: User = Depends(get_current_user),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    Create a custom report template.
    
    Allows researchers to define custom report configurations
    for specific research needs.
    
    Requires authentication.
    """
    try:
        template = template_service.create_custom_template(
            template_id=request.template_id,
            name=request.name,
            description=request.description,
            config=request.config.dict()
        )
        
        return {
            'message': 'Template created successfully',
            'template': template
        }
    except TemplateError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create template: {str(e)}"
        )


@router.post("/generate")
async def generate_with_template(
    request: GenerateWithTemplateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    Generate report using specified template.
    
    Applies template configuration to generate customized report.
    
    Requires authentication.
    """
    try:
        report = template_service.generate_report_with_template(
            patient_id=request.patient_id,
            template_name=request.template_name,
            db=db
        )
        
        return report
    except TemplateError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate report: {str(e)}"
        )


@router.post("/batch/generate")
async def batch_generate_reports(
    request: BatchGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    Batch generate reports for multiple patients.
    
    Efficiently generates reports for multiple patients using
    the same template configuration.
    
    Requires authentication.
    """
    try:
        results = template_service.batch_generate_reports(
            patient_ids=request.patient_ids,
            template_name=request.template_name,
            db=db
        )
        
        return results
    except TemplateError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to batch generate reports: {str(e)}"
        )


@router.post("/batch/export/csv")
async def batch_export_csv(
    request: BatchExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    template_service: ReportTemplateService = Depends(get_template_service)
):
    """
    Batch export multiple patients to CSV.
    
    Efficiently exports data for multiple patients with
    optional anonymization for research.
    
    Requires authentication.
    """
    try:
        csv_content = template_service.batch_export_csv(
            patient_ids=request.patient_ids,
            anonymize=request.anonymize,
            include_analyses=request.include_analyses,
            db=db
        )
        
        # Return as downloadable file
        filename = f"batch_export_{len(request.patient_ids)}_patients.csv"
        if request.anonymize:
            filename = f"research_export_{len(request.patient_ids)}_patients.csv"
        
        return StreamingResponse(
            io.StringIO(csv_content),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
    except TemplateError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to batch export CSV: {str(e)}"
        )
