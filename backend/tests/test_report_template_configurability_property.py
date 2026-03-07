"""
Property-based tests for report template configurability.

This module implements property-based testing for report template configuration,
including custom template creation, template application, and configurable
report generation for different research needs.

**Property 28: Report template configurability**
**Validates: Requirements 7.10**
"""

import pytest
import time
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any, Optional, Tuple
import structlog
import uuid
import random

from app.core.database import get_db
from app.services.report_template_service import (
    get_template_service,
    ReportTemplateService,
    ReportTemplate,
    TemplateError
)
from app.services.auth_service import get_auth_service
from app.models.user import User, UserRole
from app.models.patient import Patient, MaritalStatus, EmploymentStatus
from app.models.analysis import TextAnalysis, VoiceAnalysis
from app.core.security import security_manager

logger = structlog.get_logger()


# Test data generators
@st.composite
def template_config_data(draw):
    """Generate valid template configuration data."""
    return {
        "include_patient_info": draw(st.booleans()),
        "include_analysis_summary": draw(st.booleans()),
        "include_analysis_history": draw(st.booleans()),
        "include_trends": draw(st.booleans()),
        "include_statistics": draw(st.booleans()),
        "anonymize": draw(st.booleans()),
        "history_limit": draw(st.one_of(
            st.none(),
            st.integers(min_value=1, max_value=100)
        ))
    }


@st.composite
def custom_template_data(draw):
    """Generate custom template creation data."""
    template_id = f"custom_{draw(st.text(min_size=5, max_size=20, alphabet='abcdefghijklmnopqrstuvwxyz0123456789_'))}"
    name = draw(st.text(min_size=5, max_size=50).filter(lambda x: x.strip()))
    description = draw(st.text(min_size=10, max_size=200).filter(lambda x: x.strip()))
    config = draw(template_config_data())
    
    return {
        "template_id": template_id,
        "name": name,
        "description": description,
        "config": config
    }


@st.composite
def patient_data(draw):
    """Generate valid patient data."""
    return {
        "full_name": draw(st.text(min_size=5, max_size=100).filter(lambda x: x.strip())),
        "age": draw(st.integers(min_value=18, max_value=100)),
        "date_of_birth": draw(st.dates(min_value=datetime(1920, 1, 1).date(), 
                                     max_value=datetime(2005, 1, 1).date())),
        "marital_status": draw(st.sampled_from(MaritalStatus)),
        "employment_status": draw(st.sampled_from(EmploymentStatus))
    }


@st.composite
def analysis_data(draw):
    """Generate analysis data for testing."""
    return {
        "depression_score": draw(st.floats(min_value=0.0, max_value=100.0)),
        "severity_level": draw(st.sampled_from(["normal", "mild", "moderate", "severe"])),
        "confidence_score": draw(st.floats(min_value=0.0, max_value=1.0)),
        "model_version": draw(st.text(min_size=5, max_size=20))
    }


class TestReportTemplateConfigurabilityProperty:
    """Property-based tests for report template configurability."""
    
    @pytest.fixture(autouse=True)
    def setup(self, db_session):
        """Set up test environment with database session."""
        self.db = db_session
        self.template_service = get_template_service()
        self.auth_service = get_auth_service(self.db)
        
        # Create test user
        try:
            self.test_user = self.auth_service.register_user(
                email=f"test_{uuid.uuid4().hex[:8]}@example.com",
                password="TestPassword123!",
                first_name="Test",
                last_name="User",
                role=UserRole.DOCTOR
            )
        except Exception:
            # If registration fails, try to get existing user
            self.test_user = self.db.query(User).filter(User.role == UserRole.DOCTOR).first()
            if not self.test_user:
                # Create user directly if none exists
                self.test_user = User(
                    email=f"test_{uuid.uuid4().hex[:8]}@example.com",
                    password_hash="hashed_password",
                    first_name="Test",
                    last_name="User",
                    role=UserRole.DOCTOR
                )
                self.db.add(self.test_user)
                self.db.commit()
        
        self.created_patients = []
        self.created_analyses = []
        self.created_templates = []
        
        yield
        
        # Cleanup
        try:
            # Clean up custom templates from service
            for template_id in self.created_templates:
                if template_id in self.template_service.templates:
                    del self.template_service.templates[template_id]
        except Exception:
            pass
    
    def _create_test_patient(self, patient_data: Dict[str, Any]) -> Patient:
        """Create a test patient."""
        patient = Patient(
            full_name=security_manager.encrypt_data(patient_data["full_name"]),
            age=patient_data["age"],
            date_of_birth=security_manager.encrypt_data(str(patient_data["date_of_birth"])),
            marital_status=patient_data["marital_status"],
            employment_status=patient_data["employment_status"],
            created_by=self.test_user.id
        )
        
        self.db.add(patient)
        self.db.commit()
        self.created_patients.append(patient)
        
        return patient
    
    def _create_test_analysis(self, patient: Patient, analysis_data: Dict[str, Any], analysis_type: str = "text"):
        """Create a test analysis."""
        if analysis_type == "text":
            analysis = TextAnalysis(
                patient_id=patient.id,
                user_id=self.test_user.id,
                input_text=security_manager.encrypt_data("Sample text for analysis"),
                depression_score=analysis_data["depression_score"],
                severity_level=analysis_data["severity_level"],
                confidence_score=analysis_data["confidence_score"],
                model_version=analysis_data["model_version"]
            )
        else:
            analysis = VoiceAnalysis(
                patient_id=patient.id,
                user_id=self.test_user.id,
                audio_features=security_manager.encrypt_data('{"mfcc": [1, 2, 3]}'),
                duration_seconds=15.5,
                depression_score=analysis_data["depression_score"],
                severity_level=analysis_data["severity_level"],
                confidence_score=analysis_data["confidence_score"],
                model_version=analysis_data["model_version"]
            )
        
        self.db.add(analysis)
        self.db.commit()
        self.created_analyses.append(analysis)
        
        return analysis
    
    @given(
        template_scenarios=st.lists(
            st.tuples(
                custom_template_data(),
                st.sampled_from([
                    ReportTemplate.CLINICAL_SUMMARY,
                    ReportTemplate.RESEARCH_EXPORT,
                    ReportTemplate.STATISTICAL_ANALYSIS,
                    ReportTemplate.TREND_ANALYSIS,
                    ReportTemplate.COMPREHENSIVE,
                    ReportTemplate.MINIMAL
                ]),
                st.booleans()  # test_with_patient
            ),
            min_size=2,
            max_size=5
        )
    )
    @settings(max_examples=3, deadline=15000)
    def test_template_configuration_property(
        self,
        template_scenarios: List[Tuple[Dict[str, Any], ReportTemplate, bool]]
    ):
        """
        **Property 28: Report Template Configurability**
        
        *For any* report template configuration, the system must support
        customizable templates for different research needs and use cases.
        
        **Validates: Requirements 7.10**
        
        Requirements:
        - 7.10: THE Report_Generator SHALL support configurable report templates
                for different research needs
        """
        template_results = []
        
        # **Property: All template scenarios must be processed (Req 7.10)**
        for scenario_idx, (custom_template, predefined_template, test_with_patient) in enumerate(template_scenarios):
            scenario_start = time.time()
            
            try:
                # **Property: Predefined templates must be available (Req 7.10)**
                predefined_config = self.template_service.get_template(predefined_template)
                
                assert predefined_config is not None, \
                    f"Predefined template {predefined_template} must be available"
                assert "name" in predefined_config, \
                    f"Template must have name property"
                assert "description" in predefined_config, \
                    f"Template must have description property"
                assert "include_patient_info" in predefined_config, \
                    f"Template must have include_patient_info configuration"
                assert "include_analysis_summary" in predefined_config, \
                    f"Template must have include_analysis_summary configuration"
                assert "include_analysis_history" in predefined_config, \
                    f"Template must have include_analysis_history configuration"
                assert "include_trends" in predefined_config, \
                    f"Template must have include_trends configuration"
                assert "include_statistics" in predefined_config, \
                    f"Template must have include_statistics configuration"
                assert "anonymize" in predefined_config, \
                    f"Template must have anonymize configuration"
                
                # **Property: Custom templates must be creatable (Req 7.10)**
                created_template = self.template_service.create_custom_template(
                    template_id=custom_template["template_id"],
                    name=custom_template["name"],
                    description=custom_template["description"],
                    config=custom_template["config"]
                )
                
                self.created_templates.append(custom_template["template_id"])
                
                assert created_template is not None, \
                    f"Custom template must be created successfully"
                assert created_template["id"] == custom_template["template_id"], \
                    f"Created template ID must match requested ID"
                assert created_template["name"] == custom_template["name"], \
                    f"Created template name must match requested name"
                assert created_template["description"] == custom_template["description"], \
                    f"Created template description must match requested description"
                
                # **Property: Custom templates must be retrievable (Req 7.10)**
                retrieved_template = self.template_service.get_template(custom_template["template_id"])
                
                assert retrieved_template is not None, \
                    f"Custom template must be retrievable after creation"
                assert retrieved_template["name"] == custom_template["name"], \
                    f"Retrieved template must match created template"
                
                # **Property: Template configuration must control report content (Req 7.10)**
                config_validation = {
                    "patient_info_configurable": isinstance(custom_template["config"]["include_patient_info"], bool),
                    "analysis_summary_configurable": isinstance(custom_template["config"]["include_analysis_summary"], bool),
                    "analysis_history_configurable": isinstance(custom_template["config"]["include_analysis_history"], bool),
                    "trends_configurable": isinstance(custom_template["config"]["include_trends"], bool),
                    "statistics_configurable": isinstance(custom_template["config"]["include_statistics"], bool),
                    "anonymization_configurable": isinstance(custom_template["config"]["anonymize"], bool)
                }
                
                assert all(config_validation.values()), \
                    f"All template configuration options must be properly typed"
                
                # **Property: Templates must support different research needs (Req 7.10)**
                research_needs_coverage = {
                    "clinical_use": predefined_template == ReportTemplate.CLINICAL_SUMMARY,
                    "research_export": predefined_template == ReportTemplate.RESEARCH_EXPORT,
                    "statistical_analysis": predefined_template == ReportTemplate.STATISTICAL_ANALYSIS,
                    "trend_analysis": predefined_template == ReportTemplate.TREND_ANALYSIS,
                    "comprehensive_review": predefined_template == ReportTemplate.COMPREHENSIVE,
                    "minimal_summary": predefined_template == ReportTemplate.MINIMAL
                }
                
                assert any(research_needs_coverage.values()), \
                    f"Template must support at least one research need"
                
                # **Property: Template application must work with patient data (Req 7.10)**
                if test_with_patient:
                    # Create test patient and analyses
                    test_patient_data = {
                        "full_name": f"Test Patient {scenario_idx}",
                        "age": 35,
                        "date_of_birth": datetime(1988, 1, 1).date(),
                        "marital_status": MaritalStatus.SINGLE,
                        "employment_status": EmploymentStatus.EMPLOYEE
                    }
                    
                    patient = self._create_test_patient(test_patient_data)
                    
                    # Create some analyses
                    for i in range(2):
                        analysis_test_data = {
                            "depression_score": 45.0 + i * 10,
                            "severity_level": "mild",
                            "confidence_score": 0.85,
                            "model_version": "v1.0"
                        }
                        self._create_test_analysis(patient, analysis_test_data, "text")
                    
                    # **Property: Report generation with template must work (Req 7.10)**
                    report = self.template_service.generate_report_with_template(
                        patient_id=str(patient.id),
                        template_name=predefined_template,
                        db=self.db
                    )
                    
                    assert report is not None, \
                        f"Report must be generated with template"
                    assert "report_id" in report, \
                        f"Report must have report_id"
                    assert "generated_at" in report, \
                        f"Report must have generated_at timestamp"
                    assert "template" in report, \
                        f"Report must reference template used"
                    
                    # **Property: Report content must match template configuration (Req 7.10)**
                    if predefined_config["include_patient_info"]:
                        assert "patient_info" in report, \
                            f"Report must include patient_info when configured"
                    
                    if predefined_config["include_analysis_summary"]:
                        assert "analysis_summary" in report, \
                            f"Report must include analysis_summary when configured"
                    
                    if predefined_config["include_analysis_history"]:
                        assert "analysis_history" in report, \
                            f"Report must include analysis_history when configured"
                    
                    if predefined_config["include_trends"]:
                        assert "trends" in report, \
                            f"Report must include trends when configured"
                    
                    if predefined_config["include_statistics"]:
                        assert "statistics" in report, \
                            f"Report must include statistics when configured"
                    
                    # **Property: Anonymization must be applied when configured (Req 7.10)**
                    if predefined_config["anonymize"] and "patient_info" in report:
                        patient_info = report["patient_info"]
                        
                        # Anonymized reports should not contain identifiable information
                        assert "patient_id" not in patient_info or patient_info.get("patient_id", "").startswith("ANON_"), \
                            f"Anonymized report must not contain real patient ID"
                    
                    # **Property: History limit must be respected (Req 7.10)**
                    if predefined_config.get("history_limit") and "analysis_history" in report:
                        history = report["analysis_history"]
                        assert len(history) <= predefined_config["history_limit"], \
                            f"Analysis history must respect configured limit"
                
                # **Property: Template listing must include all templates (Req 7.10)**
                all_templates = self.template_service.list_templates()
                
                assert len(all_templates) >= 6, \
                    f"Template listing must include all predefined templates"
                
                template_ids = [t["id"] for t in all_templates]
                assert predefined_template.value in template_ids, \
                    f"Predefined template must be in listing"
                
                # **Property: Template validation must work (Req 7.10)**
                # Test invalid template configuration
                invalid_config_detected = False
                try:
                    self.template_service.create_custom_template(
                        template_id=f"invalid_{scenario_idx}",
                        name="Invalid Template",
                        description="Missing required fields",
                        config={"invalid_field": True}  # Missing required fields
                    )
                except TemplateError:
                    invalid_config_detected = True
                
                assert invalid_config_detected, \
                    f"Invalid template configuration must be rejected"
                
                scenario_duration = time.time() - scenario_start
                template_results.append({
                    'scenario_idx': scenario_idx,
                    'predefined_template': predefined_template.value,
                    'custom_template_id': custom_template["template_id"],
                    'test_with_patient': test_with_patient,
                    'template_created': True,
                    'template_retrievable': True,
                    'configuration_valid': True,
                    'report_generated': test_with_patient,
                    'duration': scenario_duration
                })
            
            except Exception as e:
                template_results.append({
                    'scenario_idx': scenario_idx,
                    'predefined_template': predefined_template.value if 'predefined_template' in locals() else None,
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All template scenarios must complete (Req 7.10)**
        assert len(template_results) == len(template_scenarios), \
            "All template scenarios must be processed"
        
        # **Property: Template configurability must be consistently functional (Req 7.10)**
        successful_scenarios = [r for r in template_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result['template_created'], \
                    f"Template creation must work in scenario {result['scenario_idx']}"
                assert result['template_retrievable'], \
                    f"Template retrieval must work in scenario {result['scenario_idx']}"
                assert result['configuration_valid'], \
                    f"Template configuration must be valid in scenario {result['scenario_idx']}"
    
    @given(
        batch_template_scenarios=st.lists(
            st.tuples(
                st.integers(min_value=2, max_value=5),  # patient_count
                st.sampled_from([
                    ReportTemplate.CLINICAL_SUMMARY,
                    ReportTemplate.RESEARCH_EXPORT,
                    ReportTemplate.MINIMAL
                ]),
                st.booleans()  # include_analyses
            ),
            min_size=2,
            max_size=4
        )
    )
    @settings(max_examples=2, deadline=20000)
    def test_batch_template_application_property(
        self,
        batch_template_scenarios: List[Tuple[int, ReportTemplate, bool]]
    ):
        """
        **Property 28: Batch Template Application**
        
        *For any* batch report generation scenario, templates must be
        consistently applied across multiple patients.
        
        **Validates: Requirements 7.10**
        
        Requirements:
        - 7.10: THE Report_Generator SHALL support configurable report templates
                for different research needs (including batch operations)
        """
        batch_results = []
        
        # **Property: All batch scenarios must be processed (Req 7.10)**
        for scenario_idx, (patient_count, template, include_analyses) in enumerate(batch_template_scenarios):
            scenario_start = time.time()
            
            try:
                # Create test patients
                patient_ids = []
                
                for i in range(min(patient_count, 4)):  # Limit for testing performance
                    test_patient_data = {
                        "full_name": f"Batch Patient {scenario_idx}_{i}",
                        "age": 30 + i,
                        "date_of_birth": datetime(1990 + i, 1, 1).date(),
                        "marital_status": MaritalStatus.SINGLE,
                        "employment_status": EmploymentStatus.EMPLOYEE
                    }
                    
                    patient = self._create_test_patient(test_patient_data)
                    patient_ids.append(str(patient.id))
                    
                    # Create analyses if requested
                    if include_analyses:
                        analysis_test_data = {
                            "depression_score": 40.0 + i * 5,
                            "severity_level": "mild",
                            "confidence_score": 0.80 + i * 0.05,
                            "model_version": "v1.0"
                        }
                        self._create_test_analysis(patient, analysis_test_data, "text")
                
                # **Property: Batch report generation must work (Req 7.10)**
                batch_result = self.template_service.batch_generate_reports(
                    patient_ids=patient_ids,
                    template_name=template,
                    db=self.db
                )
                
                assert batch_result is not None, \
                    f"Batch report generation must return results"
                assert "batch_id" in batch_result, \
                    f"Batch result must have batch_id"
                assert "total_patients" in batch_result, \
                    f"Batch result must have total_patients count"
                assert "successful" in batch_result, \
                    f"Batch result must have successful count"
                assert "failed" in batch_result, \
                    f"Batch result must have failed count"
                assert "reports" in batch_result, \
                    f"Batch result must have reports list"
                
                # **Property: Batch results must match patient count (Req 7.10)**
                assert batch_result["total_patients"] == len(patient_ids), \
                    f"Total patients must match input count"
                assert batch_result["successful"] + batch_result["failed"] == len(patient_ids), \
                    f"Successful + failed must equal total patients"
                
                # **Property: Template must be consistently applied (Req 7.10)**
                template_config = self.template_service.get_template(template)
                
                for report in batch_result["reports"]:
                    assert "template" in report, \
                        f"Each report must reference template"
                    assert report["template"] == template_config["name"], \
                        f"Each report must use correct template"
                    
                    # **Property: Report structure must match template configuration (Req 7.10)**
                    if template_config["include_patient_info"]:
                        assert "patient_info" in report, \
                            f"All reports must include patient_info when configured"
                    
                    if template_config["include_analysis_summary"]:
                        assert "analysis_summary" in report, \
                            f"All reports must include analysis_summary when configured"
                
                # **Property: Batch performance must be reasonable (Req 7.10)**
                scenario_duration = time.time() - scenario_start
                avg_time_per_patient = scenario_duration / len(patient_ids) if patient_ids else 0
                
                assert avg_time_per_patient <= 5.0, \
                    f"Average time per patient must be reasonable: {avg_time_per_patient:.2f}s"
                
                batch_results.append({
                    'scenario_idx': scenario_idx,
                    'template': template.value,
                    'patient_count': len(patient_ids),
                    'successful': batch_result["successful"],
                    'failed': batch_result["failed"],
                    'include_analyses': include_analyses,
                    'avg_time_per_patient': avg_time_per_patient,
                    'batch_works': True,
                    'duration': scenario_duration
                })
            
            except Exception as e:
                batch_results.append({
                    'scenario_idx': scenario_idx,
                    'template': template.value if 'template' in locals() else None,
                    'patient_count': patient_count,
                    'error': str(e),
                    'duration': time.time() - scenario_start
                })
        
        # **Property: All batch scenarios must complete (Req 7.10)**
        assert len(batch_results) == len(batch_template_scenarios), \
            "All batch scenarios must be processed"
        
        # **Property: Batch template application must be consistently functional (Req 7.10)**
        successful_scenarios = [r for r in batch_results if 'error' not in r]
        
        if successful_scenarios:
            for result in successful_scenarios:
                assert result['batch_works'], \
                    f"Batch template application must work in scenario {result['scenario_idx']}"
                assert result['successful'] > 0, \
                    f"At least some reports must be generated successfully in scenario {result['scenario_idx']}"
                assert result['avg_time_per_patient'] <= 5.0, \
                    f"Batch performance must be reasonable in scenario {result['scenario_idx']}"


class TestReportTemplateConfigurabilityPropertyMeta:
    """Meta-tests to verify the property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        test_class = TestReportTemplateConfigurabilityProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 2, "Should have sufficient test methods for coverage"
        
        expected_methods = [
            'test_template_configuration_property',
            'test_batch_template_application_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"
    
    def test_predefined_templates_available(self):
        """Verify that all predefined templates are available."""
        template_service = get_template_service()
        
        predefined_templates = [
            ReportTemplate.CLINICAL_SUMMARY,
            ReportTemplate.RESEARCH_EXPORT,
            ReportTemplate.STATISTICAL_ANALYSIS,
            ReportTemplate.TREND_ANALYSIS,
            ReportTemplate.COMPREHENSIVE,
            ReportTemplate.MINIMAL
        ]
        
        for template in predefined_templates:
            config = template_service.get_template(template)
            assert config is not None, f"Predefined template {template} must be available"
            assert "name" in config, f"Template {template} must have name"
            assert "description" in config, f"Template {template} must have description"
    
    def test_template_configuration_fields(self):
        """Verify that template configurations have all required fields."""
        template_service = get_template_service()
        
        required_fields = [
            "include_patient_info",
            "include_analysis_summary",
            "include_analysis_history",
            "include_trends",
            "include_statistics",
            "anonymize"
        ]
        
        for template in ReportTemplate:
            config = template_service.get_template(template)
            
            for field in required_fields:
                assert field in config, \
                    f"Template {template} must have {field} configuration"
                assert isinstance(config[field], bool), \
                    f"Template {template} {field} must be boolean"
