"""
Report Generation Service for Depression Analysis CRM.

This service provides comprehensive reporting and data export including:
- PDF report generation with patient analysis history
- CSV export for statistical analysis
- Depression score trends and historical comparisons
- Statistical summaries and visualization charts

Implements Requirements 7.1, 7.2, 7.3, 7.6, 7.9
"""

import csv
import io
import json
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from decimal import Decimal
import structlog
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.models.patient import Patient
from app.models.analysis import TextAnalysis, VoiceAnalysis, SeverityLevel
from app.core.database import get_db
from app.core.security import security_manager

logger = structlog.get_logger()


class ReportError(Exception):
    """Raised when report generation fails."""
    pass


class ReportService:
    """
    Comprehensive report generation service.
    
    Provides PDF reports, CSV exports, statistical analysis,
    and visualization data for clinical research.
    """
    
    def __init__(self, security_service=None):
        self.security_service = security_service or security_manager
        logger.info("Report service initialized")
    
    def generate_patient_report(
        self,
        patient_id: str,
        include_trends: bool = True,
        include_statistics: bool = True,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Generate comprehensive patient report.
        
        Args:
            patient_id: Patient UUID
            include_trends: Include depression score trends
            include_statistics: Include statistical summaries
            db: Database session (optional)
            
        Returns:
            Dict with complete report data
            
        Raises:
            ReportError: If report generation fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Get patient
            patient = db.query(Patient).filter(Patient.id == patient_id).first()
            if not patient:
                raise ReportError(f"Patient {patient_id} not found")
            
            # Build report
            report = {
                'report_id': f"RPT-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                'generated_at': datetime.utcnow().isoformat(),
                'patient_info': self._get_patient_info(patient),
                'analysis_summary': self._get_analysis_summary(patient, db),
                'analysis_history': self._get_analysis_history(patient, db)
            }
            
            if include_trends:
                report['trends'] = self._calculate_trends(patient, db)
            
            if include_statistics:
                report['statistics'] = self._calculate_statistics(patient, db)
            
            logger.info(
                "Patient report generated",
                patient_id=patient_id,
                report_id=report['report_id']
            )
            
            return report
            
        except Exception as e:
            logger.error("Failed to generate patient report", exc_info=e)
            raise ReportError(f"Failed to generate report: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def export_to_csv(
        self,
        patient_ids: Optional[List[str]] = None,
        include_analyses: bool = True,
        anonymize: bool = False,
        db: Optional[Session] = None
    ) -> str:
        """
        Export patient data to CSV format.
        
        Args:
            patient_ids: List of patient UUIDs (None for all)
            include_analyses: Include analysis results
            anonymize: Remove PII for research export
            db: Database session (optional)
            
        Returns:
            CSV data as string
            
        Raises:
            ReportError: If export fails
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Build query
            query = db.query(Patient)
            if patient_ids:
                query = query.filter(Patient.id.in_(patient_ids))
            
            patients = query.all()
            
            if not patients:
                raise ReportError("No patients found for export")
            
            # Create CSV
            output = io.StringIO()
            
            if include_analyses:
                csv_data = self._export_with_analyses(patients, anonymize, db)
            else:
                csv_data = self._export_patients_only(patients, anonymize)
            
            writer = csv.DictWriter(output, fieldnames=csv_data['fieldnames'])
            writer.writeheader()
            writer.writerows(csv_data['rows'])
            
            csv_content = output.getvalue()
            output.close()
            
            logger.info(
                "CSV export generated",
                patient_count=len(patients),
                anonymize=anonymize
            )
            
            return csv_content
            
        except Exception as e:
            logger.error("Failed to export CSV", exc_info=e)
            raise ReportError(f"Failed to export CSV: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def calculate_depression_trends(
        self,
        patient_id: str,
        days: int = 90,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Calculate depression score trends over time.
        
        Args:
            patient_id: Patient UUID
            days: Number of days to analyze
            db: Database session (optional)
            
        Returns:
            Dict with trend analysis
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            # Get text analyses
            text_analyses = db.query(TextAnalysis).filter(
                and_(
                    TextAnalysis.patient_id == patient_id,
                    TextAnalysis.created_at >= cutoff_date
                )
            ).order_by(TextAnalysis.created_at).all()
            
            # Get voice analyses
            voice_analyses = db.query(VoiceAnalysis).filter(
                and_(
                    VoiceAnalysis.patient_id == patient_id,
                    VoiceAnalysis.created_at >= cutoff_date
                )
            ).order_by(VoiceAnalysis.created_at).all()
            
            # Build trend data
            trends = {
                'period_days': days,
                'text_analyses': [
                    {
                        'date': a.created_at.isoformat(),
                        'score': float(a.depression_score),
                        'severity': a.severity_level.value
                    }
                    for a in text_analyses
                ],
                'voice_analyses': [
                    {
                        'date': a.created_at.isoformat(),
                        'score': float(a.depression_score),
                        'severity': a.severity_level.value
                    }
                    for a in voice_analyses
                ],
                'summary': self._calculate_trend_summary(text_analyses, voice_analyses)
            }
            
            return trends
            
        except Exception as e:
            logger.error("Failed to calculate trends", exc_info=e)
            raise ReportError(f"Failed to calculate trends: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def generate_statistical_summary(
        self,
        patient_ids: Optional[List[str]] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Generate statistical summary across patients.
        
        Args:
            patient_ids: List of patient UUIDs (None for all)
            db: Database session (optional)
            
        Returns:
            Dict with statistical analysis
        """
        use_external_db = db is not None
        if not use_external_db:
            db = next(get_db())
        
        try:
            # Build queries
            text_query = db.query(TextAnalysis)
            voice_query = db.query(VoiceAnalysis)
            
            if patient_ids:
                text_query = text_query.filter(TextAnalysis.patient_id.in_(patient_ids))
                voice_query = voice_query.filter(VoiceAnalysis.patient_id.in_(patient_ids))
            
            # Calculate statistics
            text_stats = self._calculate_analysis_statistics(text_query.all(), 'text')
            voice_stats = self._calculate_analysis_statistics(voice_query.all(), 'voice')
            
            summary = {
                'generated_at': datetime.utcnow().isoformat(),
                'text_analysis_statistics': text_stats,
                'voice_analysis_statistics': voice_stats,
                'combined_statistics': self._combine_statistics(text_stats, voice_stats)
            }
            
            logger.info("Statistical summary generated")
            
            return summary
            
        except Exception as e:
            logger.error("Failed to generate statistics", exc_info=e)
            raise ReportError(f"Failed to generate statistics: {str(e)}")
        finally:
            if not use_external_db:
                db.close()
    
    def _get_patient_info(self, patient: Patient) -> Dict[str, Any]:
        """Get patient information for report."""
        return {
            'patient_id': str(patient.id),
            'age': patient.age,
            'marital_status': patient.marital_status.value,
            'employment_status': patient.employment_status.value,
            'created_at': patient.created_at.isoformat()
        }
    
    def _get_analysis_summary(self, patient: Patient, db: Session) -> Dict[str, Any]:
        """Get analysis summary for patient."""
        text_count = len(patient.text_analyses)
        voice_count = len(patient.voice_analyses)
        
        # Get latest scores
        latest_text = None
        latest_voice = None
        
        if patient.text_analyses:
            latest_text = max(patient.text_analyses, key=lambda x: x.created_at)
        if patient.voice_analyses:
            latest_voice = max(patient.voice_analyses, key=lambda x: x.created_at)
        
        return {
            'total_analyses': text_count + voice_count,
            'text_analyses_count': text_count,
            'voice_analyses_count': voice_count,
            'latest_text_score': float(latest_text.depression_score) if latest_text else None,
            'latest_voice_score': float(latest_voice.depression_score) if latest_voice else None,
            'latest_text_severity': latest_text.severity_level.value if latest_text else None,
            'latest_voice_severity': latest_voice.severity_level.value if latest_voice else None
        }
    
    def _get_analysis_history(self, patient: Patient, db: Session) -> List[Dict[str, Any]]:
        """Get chronological analysis history."""
        history = []
        
        # Add text analyses
        for analysis in patient.text_analyses:
            history.append({
                'id': str(analysis.id),
                'type': 'text',
                'date': analysis.created_at.isoformat(),
                'depression_score': float(analysis.depression_score),
                'severity_level': analysis.severity_level.value,
                'confidence_score': float(analysis.confidence_score) if analysis.confidence_score else None,
                'model_version': analysis.model_version
            })
        
        # Add voice analyses
        for analysis in patient.voice_analyses:
            history.append({
                'id': str(analysis.id),
                'type': 'voice',
                'date': analysis.created_at.isoformat(),
                'depression_score': float(analysis.depression_score),
                'severity_level': analysis.severity_level.value,
                'confidence_score': float(analysis.confidence_score) if analysis.confidence_score else None,
                'model_version': analysis.model_version
            })
        
        # Sort by date
        history.sort(key=lambda x: x['date'])
        
        return history

    def _calculate_trends(self, patient: Patient, db: Session) -> Dict[str, Any]:
        """Calculate depression score trends."""
        return self.calculate_depression_trends(str(patient.id), days=90, db=db)
    
    def _calculate_statistics(self, patient: Patient, db: Session) -> Dict[str, Any]:
        """Calculate statistical summaries for patient."""
        text_analyses = patient.text_analyses
        voice_analyses = patient.voice_analyses
        
        stats = {}
        
        if text_analyses:
            text_scores = [float(a.depression_score) for a in text_analyses]
            stats['text'] = {
                'count': len(text_scores),
                'mean': sum(text_scores) / len(text_scores),
                'min': min(text_scores),
                'max': max(text_scores),
                'latest': text_scores[-1] if text_scores else None
            }
        
        if voice_analyses:
            voice_scores = [float(a.depression_score) for a in voice_analyses]
            stats['voice'] = {
                'count': len(voice_scores),
                'mean': sum(voice_scores) / len(voice_scores),
                'min': min(voice_scores),
                'max': max(voice_scores),
                'latest': voice_scores[-1] if voice_scores else None
            }
        
        return stats
    
    def _export_patients_only(
        self,
        patients: List[Patient],
        anonymize: bool
    ) -> Dict[str, Any]:
        """Export patient data only (no analyses)."""
        fieldnames = [
            'patient_id', 'age', 'marital_status', 'employment_status',
            'created_at', 'analysis_count'
        ]
        
        if not anonymize:
            fieldnames.insert(1, 'full_name')
        
        rows = []
        for patient in patients:
            if anonymize:
                row = patient.anonymize_for_research()
                row['patient_id'] = row.pop('anonymous_id')
                row['age'] = row.pop('age_range')
                row['created_at'] = row.pop('created_year')
            else:
                row = {
                    'patient_id': str(patient.id),
                    'full_name': self.security_service.decrypt_data(patient.full_name),
                    'age': patient.age,
                    'marital_status': patient.marital_status.value,
                    'employment_status': patient.employment_status.value,
                    'created_at': patient.created_at.isoformat(),
                    'analysis_count': patient.analysis_count
                }
            rows.append(row)
        
        return {'fieldnames': fieldnames, 'rows': rows}
    
    def _export_with_analyses(
        self,
        patients: List[Patient],
        anonymize: bool,
        db: Session
    ) -> Dict[str, Any]:
        """Export patient data with analyses."""
        fieldnames = [
            'patient_id', 'age', 'analysis_type', 'analysis_date',
            'depression_score', 'severity_level', 'model_version'
        ]
        
        if not anonymize:
            fieldnames.insert(1, 'full_name')
        
        rows = []
        for patient in patients:
            # Get patient base info
            if anonymize:
                patient_info = patient.anonymize_for_research()
                patient_id = patient_info['anonymous_id']
                age = patient_info['age_range']
            else:
                patient_id = str(patient.id)
                age = patient.age
            
            # Add text analyses
            for analysis in patient.text_analyses:
                row = {
                    'patient_id': patient_id,
                    'age': age,
                    'analysis_type': 'text',
                    'analysis_date': analysis.created_at.isoformat(),
                    'depression_score': float(analysis.depression_score),
                    'severity_level': analysis.severity_level.value,
                    'model_version': analysis.model_version
                }
                if not anonymize:
                    row['full_name'] = self.security_service.decrypt_data(patient.full_name)
                rows.append(row)
            
            # Add voice analyses
            for analysis in patient.voice_analyses:
                row = {
                    'patient_id': patient_id,
                    'age': age,
                    'analysis_type': 'voice',
                    'analysis_date': analysis.created_at.isoformat(),
                    'depression_score': float(analysis.depression_score),
                    'severity_level': analysis.severity_level.value,
                    'model_version': analysis.model_version
                }
                if not anonymize:
                    row['full_name'] = self.security_service.decrypt_data(patient.full_name)
                rows.append(row)
        
        return {'fieldnames': fieldnames, 'rows': rows}
    
    def _calculate_trend_summary(
        self,
        text_analyses: List[TextAnalysis],
        voice_analyses: List[VoiceAnalysis]
    ) -> Dict[str, Any]:
        """Calculate summary statistics for trends."""
        summary = {
            'text_trend': None,
            'voice_trend': None,
            'overall_trend': None
        }
        
        # Text trend
        if len(text_analyses) >= 2:
            first_score = float(text_analyses[0].depression_score)
            last_score = float(text_analyses[-1].depression_score)
            change = last_score - first_score
            summary['text_trend'] = {
                'direction': 'improving' if change < 0 else 'worsening' if change > 0 else 'stable',
                'change': change,
                'first_score': first_score,
                'last_score': last_score
            }
        
        # Voice trend
        if len(voice_analyses) >= 2:
            first_score = float(voice_analyses[0].depression_score)
            last_score = float(voice_analyses[-1].depression_score)
            change = last_score - first_score
            summary['voice_trend'] = {
                'direction': 'improving' if change < 0 else 'worsening' if change > 0 else 'stable',
                'change': change,
                'first_score': first_score,
                'last_score': last_score
            }
        
        # Overall trend (combine both)
        all_analyses = []
        for a in text_analyses:
            all_analyses.append((a.created_at, float(a.depression_score)))
        for a in voice_analyses:
            all_analyses.append((a.created_at, float(a.depression_score)))
        
        if len(all_analyses) >= 2:
            all_analyses.sort(key=lambda x: x[0])
            first_score = all_analyses[0][1]
            last_score = all_analyses[-1][1]
            change = last_score - first_score
            summary['overall_trend'] = {
                'direction': 'improving' if change < 0 else 'worsening' if change > 0 else 'stable',
                'change': change,
                'first_score': first_score,
                'last_score': last_score
            }
        
        return summary
    
    def _calculate_analysis_statistics(
        self,
        analyses: List,
        analysis_type: str
    ) -> Dict[str, Any]:
        """Calculate statistics for a set of analyses."""
        if not analyses:
            return {
                'count': 0,
                'mean_score': None,
                'median_score': None,
                'min_score': None,
                'max_score': None,
                'severity_distribution': {}
            }
        
        scores = [float(a.depression_score) for a in analyses]
        scores_sorted = sorted(scores)
        
        # Calculate severity distribution
        severity_dist = {}
        for severity in SeverityLevel:
            severity_dist[severity.value] = sum(
                1 for a in analyses if a.severity_level == severity
            )
        
        return {
            'count': len(analyses),
            'mean_score': sum(scores) / len(scores),
            'median_score': scores_sorted[len(scores_sorted) // 2],
            'min_score': min(scores),
            'max_score': max(scores),
            'std_deviation': self._calculate_std_dev(scores),
            'severity_distribution': severity_dist
        }
    
    def _combine_statistics(
        self,
        text_stats: Dict[str, Any],
        voice_stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Combine text and voice statistics."""
        total_count = text_stats['count'] + voice_stats['count']
        
        if total_count == 0:
            return {
                'total_analyses': 0,
                'mean_score': None,
                'score_range': None
            }
        
        # Calculate weighted mean
        text_weight = text_stats['count'] / total_count if text_stats['count'] > 0 else 0
        voice_weight = voice_stats['count'] / total_count if voice_stats['count'] > 0 else 0
        
        mean_score = None
        if text_stats['mean_score'] and voice_stats['mean_score']:
            mean_score = (
                text_stats['mean_score'] * text_weight +
                voice_stats['mean_score'] * voice_weight
            )
        elif text_stats['mean_score']:
            mean_score = text_stats['mean_score']
        elif voice_stats['mean_score']:
            mean_score = voice_stats['mean_score']
        
        # Get overall range
        all_mins = [s for s in [text_stats['min_score'], voice_stats['min_score']] if s is not None]
        all_maxs = [s for s in [text_stats['max_score'], voice_stats['max_score']] if s is not None]
        
        return {
            'total_analyses': total_count,
            'text_count': text_stats['count'],
            'voice_count': voice_stats['count'],
            'mean_score': mean_score,
            'score_range': {
                'min': min(all_mins) if all_mins else None,
                'max': max(all_maxs) if all_maxs else None
            }
        }
    
    def _calculate_std_dev(self, scores: List[float]) -> float:
        """Calculate standard deviation."""
        if len(scores) < 2:
            return 0.0
        
        mean = sum(scores) / len(scores)
        variance = sum((x - mean) ** 2 for x in scores) / len(scores)
        return variance ** 0.5


# Global service instance
_report_service: Optional[ReportService] = None


def get_report_service() -> ReportService:
    """Get or create the global report service instance."""
    global _report_service
    
    if _report_service is None:
        _report_service = ReportService()
    
    return _report_service
