"""
Report Template Service for Depression Analysis CRM.

This service provides configurable report templates and batch processing
for generating multiple patient reports efficiently.

Implements Requirements 7.7, 7.10
"""

import json
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
import structlog
from sqlalchemy.orm import Session

from app.models.patient import Patient
from app.core.database import get_db
from app.services.report_service import get_report_service, ReportError

logger = structlog.get_logger()


class ReportTemplate(str, Enum):
    """Predefined report template types."""
    CLINICAL_SUMMARY = "clinical_summary"
    RESEARCH_EXPORT = "research_export"
    STATISTICAL_ANALYSIS = "statistical_analysis"
    TREND_ANALYSIS = "trend_analysis"
    COMPREHENSIVE = "comprehensive"
    MINIMAL = "minimal"


class TemplateError(Exception):
    """Raised when template operations fail."""
    pass


class ReportTemplateService:
    """
    Report template and batch processing service.
    
    Provides configurable report templates for different research needs
    and efficient batch processing for multiple patients.
    """
    
    def __init__(self):
        self.report_service = get_report_service()
        self.templates = self._initialize_templates()
        logger.info("Report template service initialized")
    
    def _initialize_templates(self) -> Dict[str, Dict[str, Any]]:
        """Initialize predefined report templates."""
        return {
            ReportTemplate.CLINICAL_SUMMARY: {
                'name': 'Clinical Summary',
                'description': 'Focused clinical summary for healthcare professionals',
                'include_patient_info': True,
                'include_analysis_summary': True,
                'include_analysis_history': True,
                'include_trends': False,
                'include_statistics': False,
                'anonymize': False,
                'history_limit': 10
            },
            ReportTemplate.RESEARCH_EXPORT: {
                'name': 'Research Export',
                'description': 'Anonymized data export for academic research',
                'include_patient_info': True,
                'include_analysis_summary': True,
                'include_analysis_history': True,
                'include_trends': True,
                'include_statistics': True,
                'anonymize': True,
                'history_limit': None
            },
            ReportTemplate.STATISTICAL_ANALYSIS: {
                'name': 'Statistical Analysis',
                'description': 'Statistical summaries and metrics',
                'include_patient_info': False,
                'include_analysis_summary': True,
                'include_analysis_history': False,
                'include_trends': False,
                'include_statistics': True,
                'anonymize': False,
                'history_limit': None
            },
            ReportTemplate.TREND_ANALYSIS: {
                'name': 'Trend Analysis',
                'description': 'Depression score trends over time',
                'include_patient_info': True,
                'include_analysis_summary': True,
                'include_analysis_history': True,
                'include_trends': True,
                'include_statistics': False,
                'anonymize': False,
                'history_limit': None
            },
            ReportTemplate.COMPREHENSIVE: {
                'name': 'Comprehensive Report',
                'description': 'Complete report with all available data',
                'include_patient_info': True,
                'include_analysis_summary': True,
                'include_analysis_history': True,
                'include_trends': True,
                'include_statistics': True,
                'anonymize': False,
                'history_limit': None
            },
            ReportTemplate.MINIMAL: {
                'name': 'Minimal Report',
                'description': 'Basic patient information and latest scores',
                'include_patient_info': True,
                'include_analysis_summary': True,
                'include_analysis_history': False,
                'include_trends': False,
                'include_statistics': False,
                'anonymize': False,
                'history_limit': None
            }
        }
    
    def get_template(self, template_name: str) -> Dict[str, Any]:
        """
        Get template configuration by name.
        
        Args:
            template_name: Template name or enum value
            
        Returns:
            Dict with template configuration
            
        Raises:
            TemplateError: If template not found
        """
        try:
            # Try as enum first
            if isinstance(template_name, str):
                template_key = ReportTemplate(template_name)
            else:
                template_key = template_name
            
            if template_key not in self.templates:
                raise TemplateError(f"Template '{template_name}' not found")
            
            return self.templates[template_key].copy()
            
        except ValueError:
            raise TemplateError(f"Invalid template name: {template_name}")
    
    def list_templates(self) -> List[Dict[str, Any]]:
        """
        List all available templates.
        
        Returns:
            List of template configurations
        """
        templates_list = []
        for template_key, config in self.templates.items():
            templates_list.append({
                'id': template_key.value,
                'name': config['name'],
                'description': config['description']
            })
        return templates_list
    
    def create_custom_template(
        self,
        template_id: str,
        name: str,
        description: str,
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Create a custom report template.
        
        Args:
            template_id: Unique template identifier
            name: Template name
            description: Template description
            config: Template configuration
            
        Returns:
            Dict with created template
            
        Raises:
            TemplateError: If template creation fails
        """
        # Validate required config fields
        required_fields = [
            'include_patient_info',
            'include_analysis_summary',
            'include_analysis_history',
            'include_trends',
            'include_statistics',
            'anonymize'
        ]
        
        for field in required_fields:
            if field not in config:
                raise TemplateError(f"Missing required field: {field}")
        
        # Create template
        custom_template = {
            'name': name,
            'description': description,
            **config
        }
        
        # Store template (in production, this would be persisted to database)
        self.templates[template_id] = custom_template
        
        logger.info("Custom template created", template_id=template_id)
        
        return {
            'id': template_id,
            'name': name,
            'description': description,
            'config': config
        }
    
    def generate_report_with_template(
        self,
        patient_id: str,
        template_name: str,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Generate report using specified template.
        
        Args:
            patient_id: Patient UUID
            template_name: Template name
            db: Database session (optional)
            
        Returns:
            Dict with generated report
            
        Raises:
            TemplateError: If report generation fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Get template configuration
            template_config = self.get_template(template_name)
            
            # Get patient
            patient = db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                raise TemplateError(f"Patient {patient_id} not found")
            
            # Build report based on template
            report = {
                'report_id': f"RPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                'generated_at': datetime.utcnow().isoformat(),
                'template': template_config['name']
            }
            
            # Add components based on template
            if template_config['include_patient_info']:
                if template_config['anonymize']:
                    report['patient_info'] = patient.anonymize_for_research()
                else:
                    report['patient_info'] = self.report_service._get_patient_info(patient)
            
            if template_config['include_analysis_summary']:
                report['analysis_summary'] = self.report_service._get_analysis_summary(patient, db)
            
            if template_config['include_analysis_history']:
                history = self.report_service._get_analysis_history(patient, db)
                if template_config.get('history_limit'):
                    history = history[:template_config['history_limit']]
                report['analysis_history'] = history
            
            if template_config['include_trends']:
                report['trends'] = self.report_service._calculate_trends(patient, db)
            
            if template_config['include_statistics']:
                report['statistics'] = self.report_service._calculate_statistics(patient, db)
            
            logger.info(
                "Report generated with template",
                patient_id=patient_id,
                template=template_name
            )
            
            return report
            
        except Exception as e:
            logger.error("Failed to generate report with template", exc_info=e)
            raise TemplateError(f"Failed to generate report: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def batch_generate_reports(
        self,
        patient_ids: List[str],
        template_name: str,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Generate reports for multiple patients using template.
        
        Args:
            patient_ids: List of patient UUIDs
            template_name: Template name
            db: Database session (optional)
            
        Returns:
            Dict with batch results
            
        Raises:
            TemplateError: If batch generation fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            batch_id = f"BATCH-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
            
            results = {
                'batch_id': batch_id,
                'generated_at': datetime.utcnow().isoformat(),
                'template': template_name,
                'total_patients': len(patient_ids),
                'successful': 0,
                'failed': 0,
                'reports': [],
                'errors': []
            }
            
            for patient_id in patient_ids:
                try:
                    report = self.generate_report_with_template(
                        patient_id=patient_id,
                        template_name=template_name,
                        db=db
                    )
                    results['reports'].append(report)
                    results['successful'] += 1
                except Exception as e:
                    results['errors'].append({
                        'patient_id': patient_id,
                        'error': str(e)
                    })
                    results['failed'] += 1
            
            logger.info(
                "Batch report generation completed",
                batch_id=batch_id,
                successful=results['successful'],
                failed=results['failed']
            )
            
            return results
            
        except Exception as e:
            logger.error("Failed to generate batch reports", exc_info=e)
            raise TemplateError(f"Failed to generate batch reports: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def batch_export_csv(
        self,
        patient_ids: List[str],
        anonymize: bool = False,
        include_analyses: bool = True,
        db: Optional[Session] = None
    ) -> str:
        """
        Batch export multiple patients to CSV.
        
        Args:
            patient_ids: List of patient UUIDs
            anonymize: Remove PII for research
            include_analyses: Include analysis results
            db: Database session (optional)
            
        Returns:
            CSV content as string
            
        Raises:
            TemplateError: If export fails
        """
        try:
            csv_content = self.report_service.export_to_csv(
                patient_ids=patient_ids,
                include_analyses=include_analyses,
                anonymize=anonymize,
                db=db
            )
            
            logger.info(
                "Batch CSV export completed",
                patient_count=len(patient_ids),
                anonymize=anonymize
            )
            
            return csv_content
            
        except ReportError as e:
            raise TemplateError(f"Failed to export CSV: {str(e)}")


# Global service instance
_template_service: Optional[ReportTemplateService] = None


def get_template_service() -> ReportTemplateService:
    """Get or create the global template service instance."""
    global _template_service
    
    if _template_service is None:
        _template_service = ReportTemplateService()
    
    return _template_service
