"""
Test suite for Consent Management and GDPR Compliance.

Tests the consent service and GDPR service implementations
including consent operations, data deletion, export, and rectification.
"""

import pytest
from datetime import datetime


def test_imports():
    """Test that all required modules can be imported."""
    try:
        from app.services.consent_service import (
            ConsentService,
            ConsentType,
            ConsentStatus,
            ConsentError,
            get_consent_service
        )
        from app.services.gdpr_service import (
            GDPRService,
            GDPRRequestType,
            GDPRError,
            get_gdpr_service
        )
        from app.api.consent import router as consent_router
        from app.api.gdpr import router as gdpr_router
        
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False


def test_consent_service_initialization():
    """Test consent service can be initialized."""
    try:
        from app.services.consent_service import ConsentService, get_consent_service
        
        # Test direct initialization
        service = ConsentService()
        assert service is not None
        assert service.security_service is not None
        
        # Test singleton getter
        service1 = get_consent_service()
        service2 = get_consent_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ Consent service initialization successful")
        return True
    except Exception as e:
        print(f"✗ Consent service initialization failed: {e}")
        return False


def test_gdpr_service_initialization():
    """Test GDPR service can be initialized."""
    try:
        from app.services.gdpr_service import GDPRService, get_gdpr_service
        
        # Test direct initialization
        service = GDPRService()
        assert service is not None
        assert service.security_service is not None
        
        # Test singleton getter
        service1 = get_gdpr_service()
        service2 = get_gdpr_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ GDPR service initialization successful")
        return True
    except Exception as e:
        print(f"✗ GDPR service initialization failed: {e}")
        return False


def test_consent_types_and_status():
    """Test consent type and status enums."""
    try:
        from app.services.consent_service import ConsentType, ConsentStatus
        
        # Test ConsentType enum
        assert ConsentType.RESEARCH == "research"
        assert ConsentType.DATA_SHARING == "data_sharing"
        assert ConsentType.ANALYSIS == "analysis"
        assert ConsentType.STORAGE == "storage"
        assert ConsentType.EXPORT == "export"
        
        # Test ConsentStatus enum
        assert ConsentStatus.GRANTED == "granted"
        assert ConsentStatus.DENIED == "denied"
        assert ConsentStatus.REVOKED == "revoked"
        assert ConsentStatus.PENDING == "pending"
        
        print("✓ Consent types and status enums correct")
        return True
    except Exception as e:
        print(f"✗ Consent types/status test failed: {e}")
        return False


def test_gdpr_request_types():
    """Test GDPR request type enum."""
    try:
        from app.services.gdpr_service import GDPRRequestType
        
        assert GDPRRequestType.RIGHT_TO_ACCESS == "right_to_access"
        assert GDPRRequestType.RIGHT_TO_DELETION == "right_to_deletion"
        assert GDPRRequestType.RIGHT_TO_RECTIFICATION == "right_to_rectification"
        assert GDPRRequestType.RIGHT_TO_PORTABILITY == "right_to_portability"
        assert GDPRRequestType.RIGHT_TO_RESTRICTION == "right_to_restriction"
        
        print("✓ GDPR request types correct")
        return True
    except Exception as e:
        print(f"✗ GDPR request types test failed: {e}")
        return False


def test_consent_service_methods():
    """Test consent service has all required methods."""
    try:
        from app.services.consent_service import ConsentService
        
        service = ConsentService()
        
        # Check all required methods exist
        assert hasattr(service, 'grant_consent')
        assert hasattr(service, 'revoke_consent')
        assert hasattr(service, 'check_consent')
        assert hasattr(service, 'get_consent_status')
        assert hasattr(service, 'require_consent_acknowledgment')
        assert hasattr(service, '_log_consent_event')
        
        # Check methods are callable
        assert callable(service.grant_consent)
        assert callable(service.revoke_consent)
        assert callable(service.check_consent)
        assert callable(service.get_consent_status)
        assert callable(service.require_consent_acknowledgment)
        
        print("✓ Consent service has all required methods")
        return True
    except Exception as e:
        print(f"✗ Consent service methods test failed: {e}")
        return False


def test_gdpr_service_methods():
    """Test GDPR service has all required methods."""
    try:
        from app.services.gdpr_service import GDPRService
        
        service = GDPRService()
        
        # Check all required methods exist
        assert hasattr(service, 'delete_patient_data')
        assert hasattr(service, 'export_patient_data')
        assert hasattr(service, 'rectify_patient_data')
        assert hasattr(service, 'apply_data_retention_policy')
        assert hasattr(service, '_log_gdpr_event')
        
        # Check methods are callable
        assert callable(service.delete_patient_data)
        assert callable(service.export_patient_data)
        assert callable(service.rectify_patient_data)
        assert callable(service.apply_data_retention_policy)
        
        print("✓ GDPR service has all required methods")
        return True
    except Exception as e:
        print(f"✗ GDPR service methods test failed: {e}")
        return False


def test_consent_api_endpoints():
    """Test consent API has all required endpoints."""
    try:
        from app.api.consent import router
        
        # Get all routes
        routes = [route.path for route in router.routes]
        
        # Check required endpoints exist
        assert any('/grant' in route for route in routes)
        assert any('/revoke' in route for route in routes)
        assert any('/check' in route for route in routes)
        assert any('/status' in route for route in routes)
        
        print("✓ Consent API has all required endpoints")
        return True
    except Exception as e:
        print(f"✗ Consent API endpoints test failed: {e}")
        return False


def test_gdpr_api_endpoints():
    """Test GDPR API has all required endpoints."""
    try:
        from app.api.gdpr import router
        
        # Get all routes
        routes = [route.path for route in router.routes]
        
        # Check required endpoints exist
        assert any('/delete' in route for route in routes)
        assert any('/export' in route for route in routes)
        assert any('/rectify' in route for route in routes)
        assert any('/retention-policy' in route for route in routes)
        
        print("✓ GDPR API has all required endpoints")
        return True
    except Exception as e:
        print(f"✗ GDPR API endpoints test failed: {e}")
        return False


def test_consent_error_handling():
    """Test consent error class."""
    try:
        from app.services.consent_service import ConsentError
        
        # Test error can be raised and caught
        try:
            raise ConsentError("Test error")
        except ConsentError as e:
            assert str(e) == "Test error"
        
        print("✓ Consent error handling works")
        return True
    except Exception as e:
        print(f"✗ Consent error handling test failed: {e}")
        return False


def test_gdpr_error_handling():
    """Test GDPR error class."""
    try:
        from app.services.gdpr_service import GDPRError
        
        # Test error can be raised and caught
        try:
            raise GDPRError("Test error")
        except GDPRError as e:
            assert str(e) == "Test error"
        
        print("✓ GDPR error handling works")
        return True
    except Exception as e:
        print(f"✗ GDPR error handling test failed: {e}")
        return False


def test_api_request_models():
    """Test API request/response models are properly defined."""
    try:
        from app.api.consent import (
            ConsentGrantRequest,
            ConsentRevokeRequest,
            ConsentCheckRequest,
            ConsentStatusResponse,
            ConsentOperationResponse
        )
        from app.api.gdpr import (
            DeletePatientRequest,
            ExportPatientRequest,
            RectifyPatientRequest,
            RetentionPolicyRequest,
            DeletePatientResponse,
            RectifyPatientResponse
        )
        
        # Test consent models can be instantiated
        from app.services.consent_service import ConsentType
        grant_req = ConsentGrantRequest(
            patient_id="test-id",
            consent_type=ConsentType.RESEARCH,
            purpose="test"
        )
        assert grant_req.patient_id == "test-id"
        
        # Test GDPR models can be instantiated
        delete_req = DeletePatientRequest(
            patient_id="test-id",
            reason="test",
            hard_delete=False
        )
        assert delete_req.patient_id == "test-id"
        
        print("✓ API request/response models work correctly")
        return True
    except Exception as e:
        print(f"✗ API models test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Imports", test_imports),
        ("Consent Service Init", test_consent_service_initialization),
        ("GDPR Service Init", test_gdpr_service_initialization),
        ("Consent Types/Status", test_consent_types_and_status),
        ("GDPR Request Types", test_gdpr_request_types),
        ("Consent Service Methods", test_consent_service_methods),
        ("GDPR Service Methods", test_gdpr_service_methods),
        ("Consent API Endpoints", test_consent_api_endpoints),
        ("GDPR API Endpoints", test_gdpr_api_endpoints),
        ("Consent Error Handling", test_consent_error_handling),
        ("GDPR Error Handling", test_gdpr_error_handling),
        ("API Request Models", test_api_request_models)
    ]
    
    print("\n" + "="*60)
    print("CONSENT & GDPR COMPLIANCE TEST SUITE")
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
