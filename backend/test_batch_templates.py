"""
Test suite for Batch Processing and Report Templates.

Tests the template service and batch processing implementation
including template management, batch report generation, and batch exports.
"""

import pytest


def test_imports():
    """Test that all required modules can be imported."""
    try:
        from app.services.report_template_service import (
            ReportTemplateService,
            ReportTemplate,
            TemplateError,
            get_template_service
        )
        from app.api.report_templates import router as templates_router
        
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False


def test_template_service_initialization():
    """Test template service can be initialized."""
    try:
        from app.services.report_template_service import (
            ReportTemplateService,
            get_template_service
        )
        
        # Test direct initialization
        service = ReportTemplateService()
        assert service is not None
        assert service.report_service is not None
        assert service.templates is not None
        
        # Test singleton getter
        service1 = get_template_service()
        service2 = get_template_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ Template service initialization successful")
        return True
    except Exception as e:
        print(f"✗ Template service initialization failed: {e}")
        return False


def test_report_template_enum():
    """Test report template enum values."""
    try:
        from app.services.report_template_service import ReportTemplate
        
        # Check all template types exist
        assert ReportTemplate.CLINICAL_SUMMARY == "clinical_summary"
        assert ReportTemplate.RESEARCH_EXPORT == "research_export"
        assert ReportTemplate.STATISTICAL_ANALYSIS == "statistical_analysis"
        assert ReportTemplate.TREND_ANALYSIS == "trend_analysis"
        assert ReportTemplate.COMPREHENSIVE == "comprehensive"
        assert ReportTemplate.MINIMAL == "minimal"
        
        print("✓ Report template enum correct")
        return True
    except Exception as e:
        print(f"✗ Report template enum test failed: {e}")
        return False


def test_predefined_templates():
    """Test predefined templates are initialized."""
    try:
        from app.services.report_template_service import (
            ReportTemplateService,
            ReportTemplate
        )
        
        service = ReportTemplateService()
        
        # Check all predefined templates exist
        for template_type in ReportTemplate:
            assert template_type in service.templates
            template = service.templates[template_type]
            assert 'name' in template
            assert 'description' in template
            assert 'include_patient_info' in template
            assert 'include_analysis_summary' in template
            assert 'include_analysis_history' in template
            assert 'include_trends' in template
            assert 'include_statistics' in template
            assert 'anonymize' in template
        
        print("✓ Predefined templates initialized correctly")
        return True
    except Exception as e:
        print(f"✗ Predefined templates test failed: {e}")
        return False


def test_template_service_methods():
    """Test template service has all required methods."""
    try:
        from app.services.report_template_service import ReportTemplateService
        
        service = ReportTemplateService()
        
        # Check all required methods exist
        assert hasattr(service, 'get_template')
        assert hasattr(service, 'list_templates')
        assert hasattr(service, 'create_custom_template')
        assert hasattr(service, 'generate_report_with_template')
        assert hasattr(service, 'batch_generate_reports')
        assert hasattr(service, 'batch_export_csv')
        
        # Check methods are callable
        assert callable(service.get_template)
        assert callable(service.list_templates)
        assert callable(service.create_custom_template)
        assert callable(service.generate_report_with_template)
        assert callable(service.batch_generate_reports)
        assert callable(service.batch_export_csv)
        
        print("✓ Template service has all required methods")
        return True
    except Exception as e:
        print(f"✗ Template service methods test failed: {e}")
        return False


def test_list_templates():
    """Test listing templates."""
    try:
        from app.services.report_template_service import ReportTemplateService
        
        service = ReportTemplateService()
        templates = service.list_templates()
        
        # Check templates list structure
        assert isinstance(templates, list)
        assert len(templates) > 0
        
        # Check each template has required fields
        for template in templates:
            assert 'id' in template
            assert 'name' in template
            assert 'description' in template
        
        print("✓ List templates works correctly")
        return True
    except Exception as e:
        print(f"✗ List templates test failed: {e}")
        return False


def test_get_template():
    """Test getting template by name."""
    try:
        from app.services.report_template_service import (
            ReportTemplateService,
            ReportTemplate
        )
        
        service = ReportTemplateService()
        
        # Get clinical summary template
        template = service.get_template(ReportTemplate.CLINICAL_SUMMARY)
        assert template is not None
        assert template['name'] == 'Clinical Summary'
        assert 'include_patient_info' in template
        
        # Get by string value
        template2 = service.get_template("clinical_summary")
        assert template2 is not None
        
        print("✓ Get template works correctly")
        return True
    except Exception as e:
        print(f"✗ Get template test failed: {e}")
        return False


def test_template_api_endpoints():
    """Test template API has all required endpoints."""
    try:
        from app.api.report_templates import router
        
        # Get all routes
        routes = [route.path for route in router.routes]
        
        # Check required endpoints exist
        assert any('/list' in route for route in routes)
        assert any('/create' in route for route in routes)
        assert any('/generate' in route for route in routes)
        assert any('/batch/generate' in route for route in routes)
        assert any('/batch/export/csv' in route for route in routes)
        
        print("✓ Template API has all required endpoints")
        return True
    except Exception as e:
        print(f"✗ Template API endpoints test failed: {e}")
        return False


def test_template_error_handling():
    """Test template error class."""
    try:
        from app.services.report_template_service import TemplateError
        
        # Test error can be raised and caught
        try:
            raise TemplateError("Test error")
        except TemplateError as e:
            assert str(e) == "Test error"
        
        print("✓ Template error handling works")
        return True
    except Exception as e:
        print(f"✗ Template error handling test failed: {e}")
        return False


def test_api_request_models():
    """Test API request/response models are properly defined."""
    try:
        from app.api.report_templates import (
            TemplateConfigModel,
            CreateTemplateRequest,
            GenerateWithTemplateRequest,
            BatchGenerateRequest,
            BatchExportRequest
        )
        
        # Test template config model
        config = TemplateConfigModel(
            include_patient_info=True,
            include_analysis_summary=True,
            include_analysis_history=True,
            include_trends=False,
            include_statistics=False,
            anonymize=False
        )
        assert config.include_patient_info == True
        
        # Test create template request
        create_req = CreateTemplateRequest(
            template_id="custom-1",
            name="Custom Template",
            description="Test template",
            config=config
        )
        assert create_req.template_id == "custom-1"
        
        # Test generate with template request
        gen_req = GenerateWithTemplateRequest(
            patient_id="test-id",
            template_name="clinical_summary"
        )
        assert gen_req.patient_id == "test-id"
        
        # Test batch generate request
        batch_req = BatchGenerateRequest(
            patient_ids=["id1", "id2"],
            template_name="research_export"
        )
        assert len(batch_req.patient_ids) == 2
        
        # Test batch export request
        export_req = BatchExportRequest(
            patient_ids=["id1", "id2", "id3"],
            anonymize=True,
            include_analyses=True
        )
        assert len(export_req.patient_ids) == 3
        assert export_req.anonymize == True
        
        print("✓ API request/response models work correctly")
        return True
    except Exception as e:
        print(f"✗ API models test failed: {e}")
        return False


def test_template_configurations():
    """Test template configurations are valid."""
    try:
        from app.services.report_template_service import (
            ReportTemplateService,
            ReportTemplate
        )
        
        service = ReportTemplateService()
        
        # Test research export template (should anonymize)
        research_template = service.get_template(ReportTemplate.RESEARCH_EXPORT)
        assert research_template['anonymize'] == True
        assert research_template['include_trends'] == True
        assert research_template['include_statistics'] == True
        
        # Test minimal template (should have minimal data)
        minimal_template = service.get_template(ReportTemplate.MINIMAL)
        assert minimal_template['include_analysis_history'] == False
        assert minimal_template['include_trends'] == False
        assert minimal_template['include_statistics'] == False
        
        # Test comprehensive template (should have everything)
        comprehensive_template = service.get_template(ReportTemplate.COMPREHENSIVE)
        assert comprehensive_template['include_patient_info'] == True
        assert comprehensive_template['include_analysis_summary'] == True
        assert comprehensive_template['include_analysis_history'] == True
        assert comprehensive_template['include_trends'] == True
        assert comprehensive_template['include_statistics'] == True
        
        print("✓ Template configurations are valid")
        return True
    except Exception as e:
        print(f"✗ Template configurations test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Imports", test_imports),
        ("Template Service Init", test_template_service_initialization),
        ("Report Template Enum", test_report_template_enum),
        ("Predefined Templates", test_predefined_templates),
        ("Template Service Methods", test_template_service_methods),
        ("List Templates", test_list_templates),
        ("Get Template", test_get_template),
        ("Template API Endpoints", test_template_api_endpoints),
        ("Template Error Handling", test_template_error_handling),
        ("API Request Models", test_api_request_models),
        ("Template Configurations", test_template_configurations)
    ]
    
    print("\n" + "="*60)
    print("BATCH PROCESSING & TEMPLATES TEST SUITE")
    print("="*60 + "\n")
    
    results = []
    for test_name, test_func in tests:
        print(f"Running: {test_name}")
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"✗ {test_name} crashed: {e}")
            results.append((test_name, False))
        print()
    
    # Summary
    print("="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed!")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
    
    return passed == total


if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
