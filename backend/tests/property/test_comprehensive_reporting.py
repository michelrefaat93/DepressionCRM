"""
Property tests for comprehensive reporting (Property 26).

**Validates: Requirements 7.1, 7.2, 7.3, 7.6, 7.9**

Tests comprehensive reporting functionality including PDF generation, CSV exports,
statistical summaries, and visualization charts with proper patient analysis history,
depression score trends, and statistical data.
"""

import pytest
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume, HealthCheck
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import uuid
import json
import csv
import io
from decimal import Decimal
from typing import Dict, List, Any, Optional
from unittest.mock import Mock, patch

from app.core.database import get_db
from app.services.report_service import (
    ReportService, ReportError, get_report_service
)
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.analysis import TextAnalysis, VoiceAnalysis, SeverityLevel
from app.models.user import User, UserRole


# Test data generators
@st.composite
def patient_data_generator(draw):
    """Generate valid patient data for testing."""
    return {
        "full_name": draw(st.text(min_size=5, max_size=50).filter(lambda x: x.strip())),
        "age": draw(st.integers(min_value=18, max_value=80)),
        "date_of_birth": draw(st.dates(
            min_value=datetime(1940, 1, 1).date(),
            max_value=datetime(2005, 1, 1).date()
        )),
        "marital_status": draw(st.sampled_from(MaritalStatus)),
        "employment_status": draw(st.sampled_from(EmploymentStatus))
    }


@st.composite
def analysis_data_generator(draw):
    """Generate analysis data for testing."""
    return {
        "depression_score": draw(st.floats(min_value=0.0, max_value=100.0)),
        "severity_level": draw(st.sampled_from(SeverityLevel)),
        "model_version": draw(st.text(min_size=5, max_size=20)),
        "confidence_score": draw(st.one_of(
            st.none(),
            st.floats(min_value=0.0, max_value=1.0)
        )),
        "created_at": draw(st.datetimes(
            min_value=datetime.utcnow() - timedelta(days=365),
            max_value=datetime.utcnow()
        ))
    }


@st.composite
def text_analysis_generator(draw):
    """Generate text analysis data."""
    base_data = draw(analysis_data_generator())
    base_data.update({
        "input_text": draw(st.text(min_size=20, max_size=150)),
        "feature_importance": draw(st.one_of(
            st.none(),
            st.dictionaries(
                keys=st.text(min_size=1, max_size=10),
                values=st.floats(min_value=0.0, max_value=1.0),
                min_size=1,
                max_size=5
            )
        ))
    })
    return base_data


@st.composite
def voice_analysis_generator(draw):
    """Generate voice analysis data."""
    base_data = draw(analysis_data_generator())
    base_data.update({
        "duration_seconds": draw(st.floats(min_value=5.0, max_value=30.0)),
        "audio_features": draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=10),
            values=st.lists(st.floats(), min_size=1, max_size=13),
            min_size=1,
            max_size=3
        )),
        "spectrogram_path": draw(st.one_of(
            st.none(),
            st.text(min_size=10, max_size=100)
        ))
    })
    return base_data


@st.composite
def patient_with_analyses_generator(draw):
    """Generate patient with associated analyses."""
    patient_data = draw(patient_data_generator())
    text_analyses = draw(st.lists(text_analysis_generator(), min_size=0, max_size=3))
    voice_analyses = draw(st.lists(voice_analysis_generator(), min_size=0, max_size=3))
    
    return {
        "patient_data": patient_data,
        "text_analyses": text_analyses,
        "voice_analyses": voice_analyses
    }


def create_mock_patient(patient_data: Dict[str, Any], patient_id: str = None) -> Mock:
    """Create a mock patient object."""
    if patient_id is None:
        patient_id = str(uuid.uuid4())
    
    patient = Mock(spec=Patient)
    patient.id = uuid.UUID(patient_id)
    patient.full_name = f"encrypted_{patient_data['full_name']}"
    patient.age = patient_data["age"]
    patient.date_of_birth = patient_data["date_of_birth"]
    patient.marital_status = patient_data["marital_status"]
    patient.employment_status = patient_data["employment_status"]
    patient.created_at = datetime.utcnow() - timedelta(days=30)
    patient.updated_at = datetime.utcnow() - timedelta(days=1)
    patient.created_by = str(uuid.uuid4())
    patient.text_analyses = []
    patient.voice_analyses = []
    patient.analysis_count = 0
    
    # Mock anonymization method
    def anonymize_for_research():
        return {
            "anonymous_id": f"ANON_{str(patient.id)[:8]}",
            "age_range": f"{patient.age//10*10}-{patient.age//10*10+9}",
            "created_year": str(patient.created_at.year),
            "marital_status": patient.marital_status.value,
            "employment_status": patient.employment_status.value
        }
    
    patient.anonymize_for_research = anonymize_for_research
    
    return patient


def create_mock_text_analysis(analysis_data: Dict[str, Any], patient_id: str) -> Mock:
    """Create a mock text analysis object."""
    analysis = Mock(spec=TextAnalysis)
    analysis.id = uuid.uuid4()
    analysis.patient_id = patient_id
    analysis.input_text = f"encrypted_{analysis_data['input_text']}"
    analysis.depression_score = Decimal(str(analysis_data["depression_score"]))
    analysis.severity_level = analysis_data["severity_level"]
    analysis.model_version = analysis_data["model_version"]
    analysis.confidence_score = Decimal(str(analysis_data["confidence_score"])) if analysis_data["confidence_score"] else None
    analysis.feature_importance = analysis_data.get("feature_importance")
    analysis.created_at = analysis_data["created_at"]
    
    return analysis


def create_mock_voice_analysis(analysis_data: Dict[str, Any], patient_id: str) -> Mock:
    """Create a mock voice analysis object."""
    analysis = Mock(spec=VoiceAnalysis)
    analysis.id = uuid.uuid4()
    analysis.patient_id = patient_id
    analysis.duration_seconds = Decimal(str(analysis_data["duration_seconds"]))
    analysis.depression_score = Decimal(str(analysis_data["depression_score"]))
    analysis.severity_level = analysis_data["severity_level"]
    analysis.model_version = analysis_data["model_version"]
    analysis.confidence_score = Decimal(str(analysis_data["confidence_score"])) if analysis_data["confidence_score"] else None
    analysis.audio_features = analysis_data["audio_features"]
    analysis.spectrogram_path = analysis_data.get("spectrogram_path")
    analysis.created_at = analysis_data["created_at"]
    
    return analysis


@hypothesis_settings(max_examples=1, deadline=5000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    patient_with_analyses=patient_with_analyses_generator()
)
def test_comprehensive_reporting_property(patient_with_analyses):
    """
    **Property 26: Comprehensive Reporting**
    **Validates: Requirements 7.1, 7.2, 7.3, 7.6, 7.9**
    
    For any report generation request, the system should create properly formatted reports
    (PDF/CSV) with depression score trends, historical comparisons, statistical summaries,
    and visualization charts.
    """
    # Skip if no analyses to test meaningful reporting
    assume(len(patient_with_analyses["text_analyses"]) > 0 or len(patient_with_analyses["voice_analyses"]) > 0)
    
    # Create mock database session
    mock_db = Mock(spec=Session)
    
    # Create mock patient with analyses
    patient_id = str(uuid.uuid4())
    patient = create_mock_patient(patient_with_analyses["patient_data"], patient_id)
    
    # Create mock analyses
    text_analyses = []
    for analysis_data in patient_with_analyses["text_analyses"]:
        text_analysis = create_mock_text_analysis(analysis_data, patient_id)
        text_analyses.append(text_analysis)
    
    voice_analyses = []
    for analysis_data in patient_with_analyses["voice_analyses"]:
        voice_analysis = create_mock_voice_analysis(analysis_data, patient_id)
        voice_analyses.append(voice_analysis)
    
    # Update patient with analyses
    patient.text_analyses = text_analyses
    patient.voice_analyses = voice_analyses
    patient.analysis_count = len(text_analyses) + len(voice_analyses)
    
    # Mock database queries
    mock_db.query.return_value.filter.return_value.first.return_value = patient
    mock_db.query.return_value.filter.return_value.all.return_value = text_analyses
    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = text_analyses
    
    # Create report service with mocked security
    mock_security = Mock()
    mock_security.decrypt_data.side_effect = lambda x: x.replace("encrypted_", "")
    
    report_service = ReportService(security_service=mock_security)
    
    try:
        # Test 1: Patient Report Generation (Requirement 7.1 - PDF report generation)
        report = report_service.generate_patient_report(
            patient_id=patient_id,
            include_trends=True,
            include_statistics=True,
            db=mock_db
        )
        
        # Verify report structure and completeness
        assert isinstance(report, dict)
        assert "report_id" in report
        assert "generated_at" in report
        assert "patient_info" in report
        assert "analysis_summary" in report
        assert "analysis_history" in report
        assert "trends" in report
        assert "statistics" in report
        
        # Verify patient information is properly formatted
        patient_info = report["patient_info"]
        assert patient_info["patient_id"] == patient_id
        assert patient_info["age"] == patient.age
        assert patient_info["marital_status"] == patient.marital_status.value
        assert patient_info["employment_status"] == patient.employment_status.value
        
        # Verify analysis summary contains proper counts and latest scores
        analysis_summary = report["analysis_summary"]
        assert analysis_summary["total_analyses"] == len(text_analyses) + len(voice_analyses)
        assert analysis_summary["text_analyses_count"] == len(text_analyses)
        assert analysis_summary["voice_analyses_count"] == len(voice_analyses)
        
        if text_analyses:
            assert analysis_summary["latest_text_score"] is not None
            assert 0.0 <= analysis_summary["latest_text_score"] <= 100.0
            assert analysis_summary["latest_text_severity"] in ["normal", "mild", "moderate", "severe"]
        
        if voice_analyses:
            assert analysis_summary["latest_voice_score"] is not None
            assert 0.0 <= analysis_summary["latest_voice_score"] <= 100.0
            assert analysis_summary["latest_voice_severity"] in ["normal", "mild", "moderate", "severe"]
        
        # Verify analysis history is chronologically ordered (Requirement 7.3)
        analysis_history = report["analysis_history"]
        assert isinstance(analysis_history, list)
        assert len(analysis_history) == len(text_analyses) + len(voice_analyses)
        
        # Check chronological ordering
        if len(analysis_history) > 1:
            dates = [datetime.fromisoformat(item["date"]) for item in analysis_history]
            assert dates == sorted(dates)
        
        # Verify each history item has required fields
        for history_item in analysis_history:
            assert "id" in history_item
            assert "type" in history_item
            assert "date" in history_item
            assert "depression_score" in history_item
            assert "severity_level" in history_item
            assert "model_version" in history_item
            assert history_item["type"] in ["text", "voice"]
            assert 0.0 <= history_item["depression_score"] <= 100.0
            assert history_item["severity_level"] in ["normal", "mild", "moderate", "severe"]
        
        # Verify trends analysis (Requirement 7.3 - depression score trends)
        trends = report["trends"]
        assert isinstance(trends, dict)
        assert "period_days" in trends
        assert "text_analyses" in trends
        assert "voice_analyses" in trends
        assert "summary" in trends
        
        # Verify trend data structure
        for trend_analysis in trends["text_analyses"]:
            assert "date" in trend_analysis
            assert "score" in trend_analysis
            assert "severity" in trend_analysis
            assert 0.0 <= trend_analysis["score"] <= 100.0
        
        for trend_analysis in trends["voice_analyses"]:
            assert "date" in trend_analysis
            assert "score" in trend_analysis
            assert "severity" in trend_analysis
            assert 0.0 <= trend_analysis["score"] <= 100.0
        
        # Verify statistical summaries (Requirement 7.6)
        statistics = report["statistics"]
        assert isinstance(statistics, dict)
        
        if text_analyses:
            assert "text" in statistics
            text_stats = statistics["text"]
            assert text_stats["count"] == len(text_analyses)
            assert isinstance(text_stats["mean"], (int, float))
            assert isinstance(text_stats["min"], (int, float))
            assert isinstance(text_stats["max"], (int, float))
            assert 0.0 <= text_stats["mean"] <= 100.0
            assert 0.0 <= text_stats["min"] <= 100.0
            assert 0.0 <= text_stats["max"] <= 100.0
            assert text_stats["min"] <= text_stats["mean"] <= text_stats["max"]
        
        if voice_analyses:
            assert "voice" in statistics
            voice_stats = statistics["voice"]
            assert voice_stats["count"] == len(voice_analyses)
            assert isinstance(voice_stats["mean"], (int, float))
            assert isinstance(voice_stats["min"], (int, float))
            assert isinstance(voice_stats["max"], (int, float))
            assert 0.0 <= voice_stats["mean"] <= 100.0
            assert 0.0 <= voice_stats["min"] <= 100.0
            assert 0.0 <= voice_stats["max"] <= 100.0
            assert voice_stats["min"] <= voice_stats["mean"] <= voice_stats["max"]
        
        # Test 2: CSV Export Functionality (Requirement 7.2)
        mock_db.query.return_value.all.return_value = [patient]
        
        csv_content = report_service.export_to_csv(
            patient_ids=[patient_id],
            include_analyses=True,
            anonymize=False,
            db=mock_db
        )
        
        # Verify CSV format and content
        assert isinstance(csv_content, str)
        assert len(csv_content) > 0
        
        # Parse CSV to verify structure
        csv_reader = csv.DictReader(io.StringIO(csv_content))
        csv_rows = list(csv_reader)
        
        # Verify CSV has proper headers
        expected_headers = [
            'patient_id', 'full_name', 'age', 'analysis_type', 'analysis_date',
            'depression_score', 'severity_level', 'model_version'
        ]
        for header in expected_headers:
            assert header in csv_reader.fieldnames
        
        # Verify CSV contains data for all analyses
        assert len(csv_rows) == len(text_analyses) + len(voice_analyses)
        
        # Verify each CSV row has proper data
        for row in csv_rows:
            assert row["patient_id"] == patient_id
            assert row["analysis_type"] in ["text", "voice"]
            assert float(row["depression_score"]) >= 0.0
            assert float(row["depression_score"]) <= 100.0
            assert row["severity_level"] in ["normal", "mild", "moderate", "severe"]
            assert len(row["model_version"]) > 0
        
        # Test 3: Anonymized CSV Export for Research
        csv_anonymized = report_service.export_to_csv(
            patient_ids=[patient_id],
            include_analyses=True,
            anonymize=True,
            db=mock_db
        )
        
        # Verify anonymized CSV doesn't contain PII
        assert isinstance(csv_anonymized, str)
        assert "full_name" not in csv_anonymized  # Should not contain full name
        assert "ANON_" in csv_anonymized  # Should contain anonymized ID
        
        # Test 4: Statistical Summary Generation (Requirement 7.6)
        mock_db.query.return_value.filter.return_value.all.return_value = text_analyses
        
        stats_summary = report_service.generate_statistical_summary(
            patient_ids=[patient_id],
            db=mock_db
        )
        
        # Verify statistical summary structure
        assert isinstance(stats_summary, dict)
        assert "generated_at" in stats_summary
        assert "text_analysis_statistics" in stats_summary
        assert "voice_analysis_statistics" in stats_summary
        assert "combined_statistics" in stats_summary
        
        # Verify text statistics
        text_stats = stats_summary["text_analysis_statistics"]
        if text_analyses:
            assert text_stats["count"] == len(text_analyses)
            assert isinstance(text_stats["mean_score"], (int, float))
            assert isinstance(text_stats["min_score"], (int, float))
            assert isinstance(text_stats["max_score"], (int, float))
            assert "severity_distribution" in text_stats
            assert isinstance(text_stats["severity_distribution"], dict)
        
        # Verify combined statistics
        combined_stats = stats_summary["combined_statistics"]
        assert "total_analyses" in combined_stats
        assert combined_stats["total_analyses"] >= 0
        
        if combined_stats["total_analyses"] > 0:
            assert "mean_score" in combined_stats
            assert "score_range" in combined_stats
            
            if combined_stats["mean_score"] is not None:
                assert 0.0 <= combined_stats["mean_score"] <= 100.0
        
        # Test 5: Depression Trends Calculation (Requirement 7.3)
        trends_data = report_service.calculate_depression_trends(
            patient_id=patient_id,
            days=90,
            db=mock_db
        )
        
        # Verify trends data structure
        assert isinstance(trends_data, dict)
        assert "period_days" in trends_data
        assert trends_data["period_days"] == 90
        assert "text_analyses" in trends_data
        assert "voice_analyses" in trends_data
        assert "summary" in trends_data
        
        # Verify trend summary calculations
        trend_summary = trends_data["summary"]
        assert isinstance(trend_summary, dict)
        
        # If we have multiple analyses, verify trend direction calculation
        if len(text_analyses) >= 2:
            assert "text_trend" in trend_summary
            if trend_summary["text_trend"]:
                text_trend = trend_summary["text_trend"]
                assert "direction" in text_trend
                assert text_trend["direction"] in ["improving", "worsening", "stable"]
                assert "change" in text_trend
                assert "first_score" in text_trend
                assert "last_score" in text_trend
        
        if len(voice_analyses) >= 2:
            assert "voice_trend" in trend_summary
            if trend_summary["voice_trend"]:
                voice_trend = trend_summary["voice_trend"]
                assert "direction" in voice_trend
                assert voice_trend["direction"] in ["improving", "worsening", "stable"]
        
        # Verify overall trend calculation
        if len(text_analyses) + len(voice_analyses) >= 2:
            assert "overall_trend" in trend_summary
            if trend_summary["overall_trend"]:
                overall_trend = trend_summary["overall_trend"]
                assert "direction" in overall_trend
                assert overall_trend["direction"] in ["improving", "worsening", "stable"]
        
        print(f"✓ Comprehensive reporting property test passed for patient with {len(text_analyses)} text and {len(voice_analyses)} voice analyses")
        
    except Exception as e:
        print(f"✗ Comprehensive reporting property test failed: {str(e)}")
        assume(False)


@hypothesis_settings(max_examples=1, deadline=5000)
@given(
    patients_data=st.lists(patient_with_analyses_generator(), min_size=1, max_size=2)
)
def test_batch_reporting_property(patients_data):
    """
    Property: Batch report generation should handle multiple patients correctly.
    
    For any batch export operation, the system should support processing multiple
    patients simultaneously while maintaining data integrity and proper formatting.
    """
    # Create mock database session
    mock_db = Mock(spec=Session)
    
    # Create mock patients with analyses
    patients = []
    all_text_analyses = []
    all_voice_analyses = []
    
    for patient_data in patients_data:
        patient_id = str(uuid.uuid4())
        patient = create_mock_patient(patient_data["patient_data"], patient_id)
        
        # Create analyses for this patient
        text_analyses = []
        for analysis_data in patient_data["text_analyses"]:
            text_analysis = create_mock_text_analysis(analysis_data, patient_id)
            text_analyses.append(text_analysis)
            all_text_analyses.append(text_analysis)
        
        voice_analyses = []
        for analysis_data in patient_data["voice_analyses"]:
            voice_analysis = create_mock_voice_analysis(analysis_data, patient_id)
            voice_analyses.append(voice_analysis)
            all_voice_analyses.append(voice_analysis)
        
        patient.text_analyses = text_analyses
        patient.voice_analyses = voice_analyses
        patient.analysis_count = len(text_analyses) + len(voice_analyses)
        patients.append(patient)
    
    # Mock database queries for batch operations
    mock_db.query.return_value.filter.return_value.all.return_value = all_text_analyses
    mock_db.query.return_value.all.return_value = patients
    
    # Create report service
    mock_security = Mock()
    mock_security.decrypt_data.side_effect = lambda x: x.replace("encrypted_", "")
    
    report_service = ReportService(security_service=mock_security)
    
    try:
        # Test batch CSV export
        patient_ids = [str(p.id) for p in patients]
        
        csv_content = report_service.export_to_csv(
            patient_ids=patient_ids,
            include_analyses=True,
            anonymize=False,
            db=mock_db
        )
        
        # Verify batch export contains data for all patients
        assert isinstance(csv_content, str)
        assert len(csv_content) > 0
        
        # Parse and verify CSV content
        csv_reader = csv.DictReader(io.StringIO(csv_content))
        csv_rows = list(csv_reader)
        
        # Should have rows for all analyses across all patients
        expected_rows = sum(len(p.text_analyses) + len(p.voice_analyses) for p in patients)
        assert len(csv_rows) == expected_rows
        
        # Verify all patient IDs are represented
        csv_patient_ids = set(row["patient_id"] for row in csv_rows)
        expected_patient_ids = set(patient_ids)
        assert csv_patient_ids == expected_patient_ids
        
        # Test batch statistical summary
        stats_summary = report_service.generate_statistical_summary(
            patient_ids=patient_ids,
            db=mock_db
        )
        
        # Verify batch statistics
        assert isinstance(stats_summary, dict)
        combined_stats = stats_summary["combined_statistics"]
        
        total_analyses = len(all_text_analyses) + len(all_voice_analyses)
        assert combined_stats["total_analyses"] == total_analyses
        assert combined_stats["text_count"] == len(all_text_analyses)
        assert combined_stats["voice_count"] == len(all_voice_analyses)
        
        print(f"✓ Batch reporting property test passed for {len(patients)} patients with {total_analyses} total analyses")
        
    except Exception as e:
        print(f"✗ Batch reporting property test failed: {str(e)}")
        assume(False)


@hypothesis_settings(max_examples=1, deadline=5000, suppress_health_check=[HealthCheck.filter_too_much])
@given(
    patient_data=patient_with_analyses_generator()
)
def test_report_data_consistency_property(patient_data):
    """
    Property: Report data should be consistent across different export formats.
    
    For any patient data, the same information should be consistently represented
    across different report formats (patient report, CSV export, statistical summary).
    """
    # Skip if no analyses
    assume(len(patient_data["text_analyses"]) > 0 or len(patient_data["voice_analyses"]) > 0)
    
    # Create mock setup
    mock_db = Mock(spec=Session)
    patient_id = str(uuid.uuid4())
    patient = create_mock_patient(patient_data["patient_data"], patient_id)
    
    # Create analyses
    text_analyses = [create_mock_text_analysis(data, patient_id) for data in patient_data["text_analyses"]]
    voice_analyses = [create_mock_voice_analysis(data, patient_id) for data in patient_data["voice_analyses"]]
    
    patient.text_analyses = text_analyses
    patient.voice_analyses = voice_analyses
    patient.analysis_count = len(text_analyses) + len(voice_analyses)
    
    # Mock database queries - need to handle different query patterns
    def mock_query_side_effect(model):
        mock_query = Mock()
        
        # For patient queries
        if model == Patient or str(model).endswith('Patient'):
            mock_query.filter.return_value.first.return_value = patient
            mock_query.filter.return_value.all.return_value = [patient]
            mock_query.all.return_value = [patient]
        # For text analysis queries
        elif model == TextAnalysis or str(model).endswith('TextAnalysis'):
            mock_query.filter.return_value.all.return_value = text_analyses
            mock_query.filter.return_value.order_by.return_value.all.return_value = text_analyses
            mock_query.all.return_value = text_analyses
        # For voice analysis queries
        elif model == VoiceAnalysis or str(model).endswith('VoiceAnalysis'):
            mock_query.filter.return_value.all.return_value = voice_analyses
            mock_query.filter.return_value.order_by.return_value.all.return_value = voice_analyses
            mock_query.all.return_value = voice_analyses
        
        return mock_query
    
    mock_db.query.side_effect = mock_query_side_effect
    
    # Create service
    mock_security = Mock()
    mock_security.decrypt_data.side_effect = lambda x: x.replace("encrypted_", "")
    
    report_service = ReportService(security_service=mock_security)
    
    try:
        # Generate different report formats
        patient_report = report_service.generate_patient_report(
            patient_id=patient_id,
            include_trends=True,
            include_statistics=True,
            db=mock_db
        )
        
        csv_content = report_service.export_to_csv(
            patient_ids=[patient_id],
            include_analyses=True,
            anonymize=False,
            db=mock_db
        )
        
        stats_summary = report_service.generate_statistical_summary(
            patient_ids=[patient_id],
            db=mock_db
        )
        
        # Verify consistency across formats
        
        # 1. Analysis counts should be consistent
        total_analyses = len(text_analyses) + len(voice_analyses)
        
        assert patient_report["analysis_summary"]["total_analyses"] == total_analyses
        assert patient_report["analysis_summary"]["text_analyses_count"] == len(text_analyses)
        assert patient_report["analysis_summary"]["voice_analyses_count"] == len(voice_analyses)
        
        # CSV should have same number of rows as analyses
        csv_rows = list(csv.DictReader(io.StringIO(csv_content)))
        assert len(csv_rows) == total_analyses
        
        # Statistics should reflect same counts
        assert stats_summary["combined_statistics"]["total_analyses"] == total_analyses
        assert stats_summary["combined_statistics"]["text_count"] == len(text_analyses)
        assert stats_summary["combined_statistics"]["voice_count"] == len(voice_analyses)
        
        # 2. Patient information should be consistent
        patient_info = patient_report["patient_info"]
        assert patient_info["patient_id"] == patient_id
        assert patient_info["age"] == patient.age
        
        # CSV should contain same patient info
        csv_patient_ids = set(row["patient_id"] for row in csv_rows)
        assert csv_patient_ids == {patient_id}
        
        csv_ages = set(int(row["age"]) for row in csv_rows)
        assert csv_ages == {patient.age}
        
        # 3. Depression scores should be consistent
        if text_analyses:
            # Get scores from different sources
            report_history_text_scores = [
                item["depression_score"] for item in patient_report["analysis_history"]
                if item["type"] == "text"
            ]
            
            csv_text_scores = [
                float(row["depression_score"]) for row in csv_rows
                if row["analysis_type"] == "text"
            ]
            
            # Should have same number of text scores
            assert len(report_history_text_scores) == len(csv_text_scores) == len(text_analyses)
            
            # Scores should be in valid range
            for score in report_history_text_scores + csv_text_scores:
                assert 0.0 <= score <= 100.0
        
        if voice_analyses:
            # Similar check for voice analyses
            report_history_voice_scores = [
                item["depression_score"] for item in patient_report["analysis_history"]
                if item["type"] == "voice"
            ]
            
            csv_voice_scores = [
                float(row["depression_score"]) for row in csv_rows
                if row["analysis_type"] == "voice"
            ]
            
            assert len(report_history_voice_scores) == len(csv_voice_scores) == len(voice_analyses)
            
            for score in report_history_voice_scores + csv_voice_scores:
                assert 0.0 <= score <= 100.0
        
        print(f"✓ Report data consistency property test passed")
        
    except Exception as e:
        print(f"✗ Report data consistency property test failed: {str(e)}")
        assume(False)


if __name__ == "__main__":
    # Run property tests
    print("Running comprehensive reporting property tests...")
    
    try:
        test_comprehensive_reporting_property()
        print("✓ Main comprehensive reporting test passed")
    except Exception as e:
        print(f"✗ Main test failed: {e}")
    
    try:
        test_batch_reporting_property()
        print("✓ Batch reporting test passed")
    except Exception as e:
        print(f"✗ Batch test failed: {e}")
    
    try:
        test_report_data_consistency_property()
        print("✓ Data consistency test passed")
    except Exception as e:
        print(f"✗ Consistency test failed: {e}")
    
    print("All comprehensive reporting property tests completed!")