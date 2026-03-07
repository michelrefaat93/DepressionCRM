"""
Test suite for Report Generation Service.

Tests the report service implementation including patient reports,
CSV export, trends analysis, and statistical summaries.
"""

import pytest


def test_imports():
    """Test that all required modules can be imported."""
    try:
        from app.services.report_service import (
            ReportService,
            ReportError,
            get_report_service
        )
        from app.api.reports import router as reports_router
        
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False


def test_report_service_initialization():
    """Test report service can be initialized."""
    try:
        from app.services.report_service import ReportService, get_report_service
        
        # Test direct initialization
        service = ReportService()
        assert service is not None
        assert service.security_service is not None
        
        # Test singleton getter
        service1 = get_report_service()
        service2 = get_report_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ Report service initialization successful")
        return True
    except Exception as e:
        print(f"✗ Report service initialization failed: {e}")
        return False


def test_report_service_methods():
    """Test report service has all required methods."""
    try:
        from app.services.report_service import ReportService
        
        service = ReportService()
        
        # Check all required methods exist
        assert hasattr(service, 'generate_patient_report')
        assert hasattr(service, 'export_to_csv')
        assert hasattr(service, 'calculate_depression_trends')
        assert hasattr(service, 'generate_statistical_summary')
        
        # Check methods are callable
        assert callable(service.generate_patient_report)
        assert callable(service.export_to_csv)
        assert callable(service.calculate_depression_trends)
        assert callable(service.generate_statistical_summary)
        
        # Check helper methods
        assert hasattr(service, '_get_patient_info')
        assert hasattr(service, '_get_analysis_summary')
        assert hasattr(service, '_get_analysis_history')
        assert hasattr(service, '_calculate_trends')
        assert hasattr(service, '_calculate_statistics')
        assert hasattr(service, '_export_patients_only')
        assert hasattr(service, '_export_with_analyses')
        assert hasattr(service, '_calculate_trend_summary')
        assert hasattr(service, '_calculate_analysis_statistics')
        assert hasattr(service, '_combine_statistics')
        assert hasattr(service, '_calculate_std_dev')
        
        print("✓ Report service has all required methods")
        return True
    except Exception as e:
        print(f"✗ Report service methods test failed: {e}")
        return False


def test_report_api_endpoints():
    """Test report API has all required endpoints."""
    try:
        from app.api.reports import router
        
        # Get all routes
        routes = [route.path for route in router.routes]
        
        # Check required endpoints exist
        assert any('/patient' in route for route in routes)
        assert any('/export/csv' in route for route in routes)
        assert any('/trends' in route for route in routes)
        assert any('/statistics' in route for route in routes)
        
        print("✓ Report API has all required endpoints")
        return True
    except Exception as e:
        print(f"✗ Report API endpoints test failed: {e}")
        return False


def test_report_error_handling():
    """Test report error class."""
    try:
        from app.services.report_service import ReportError
        
        # Test error can be raised and caught
        try:
            raise ReportError("Test error")
        except ReportError as e:
            assert str(e) == "Test error"
        
        print("✓ Report error handling works")
        return True
    except Exception as e:
        print(f"✗ Report error handling test failed: {e}")
        return False


def test_api_request_models():
    """Test API request/response models are properly defined."""
    try:
        from app.api.reports import (
            PatientReportRequest,
            CSVExportRequest,
            TrendsRequest,
            StatisticsRequest
        )
        
        # Test patient report request
        report_req = PatientReportRequest(
            patient_id="test-id",
            include_trends=True,
            include_statistics=True
        )
        assert report_req.patient_id == "test-id"
        assert report_req.include_trends == True
        
        # Test CSV export request
        csv_req = CSVExportRequest(
            patient_ids=["id1", "id2"],
            include_analyses=True,
            anonymize=False
        )
        assert len(csv_req.patient_ids) == 2
        
        # Test trends request
        trends_req = TrendsRequest(
            patient_id="test-id",
            days=90
        )
        assert trends_req.days == 90
        
        # Test statistics request
        stats_req = StatisticsRequest(
            patient_ids=None
        )
        assert stats_req.patient_ids is None
        
        print("✓ API request/response models work correctly")
        return True
    except Exception as e:
        print(f"✗ API models test failed: {e}")
        return False


def test_csv_export_structure():
    """Test CSV export data structure."""
    try:
        from app.services.report_service import ReportService
        
        service = ReportService()
        
        # Test helper methods exist for CSV export
        assert hasattr(service, '_export_patients_only')
        assert hasattr(service, '_export_with_analyses')
        
        print("✓ CSV export structure correct")
        return True
    except Exception as e:
        print(f"✗ CSV export structure test failed: {e}")
        return False


def test_trend_calculation_structure():
    """Test trend calculation data structure."""
    try:
        from app.services.report_service import ReportService
        
        service = ReportService()
        
        # Test trend calculation methods exist
        assert hasattr(service, 'calculate_depression_trends')
        assert hasattr(service, '_calculate_trend_summary')
        
        print("✓ Trend calculation structure correct")
        return True
    except Exception as e:
        print(f"✗ Trend calculation structure test failed: {e}")
        return False


def test_statistical_analysis_structure():
    """Test statistical analysis data structure."""
    try:
        from app.services.report_service import ReportService
        
        service = ReportService()
        
        # Test statistics methods exist
        assert hasattr(service, 'generate_statistical_summary')
        assert hasattr(service, '_calculate_analysis_statistics')
        assert hasattr(service, '_combine_statistics')
        assert hasattr(service, '_calculate_std_dev')
        
        print("✓ Statistical analysis structure correct")
        return True
    except Exception as e:
        print(f"✗ Statistical analysis structure test failed: {e}")
        return False


def test_report_data_structure():
    """Test report data structure components."""
    try:
        from app.services.report_service import ReportService
        
        service = ReportService()
        
        # Test report building methods exist
        assert hasattr(service, '_get_patient_info')
        assert hasattr(service, '_get_analysis_summary')
        assert hasattr(service, '_get_analysis_history')
        
        print("✓ Report data structure correct")
        return True
    except Exception as e:
        print(f"✗ Report data structure test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Imports", test_imports),
        ("Report Service Init", test_report_service_initialization),
        ("Report Service Methods", test_report_service_methods),
        ("Report API Endpoints", test_report_api_endpoints),
        ("Report Error Handling", test_report_error_handling),
        ("API Request Models", test_api_request_models),
        ("CSV Export Structure", test_csv_export_structure),
        ("Trend Calculation Structure", test_trend_calculation_structure),
        ("Statistical Analysis Structure", test_statistical_analysis_structure),
        ("Report Data Structure", test_report_data_structure)
    ]
    
    print("\n" + "="*60)
    print("REPORT GENERATION TEST SUITE")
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
