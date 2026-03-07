"""
Test suite for Security Infrastructure.

Tests the security infrastructure implementation including backup/recovery,
HIPAA compliance validation, and security alerting.
"""

import pytest


def test_imports():
    """Test that all required modules can be imported."""
    try:
        from app.services.security_infrastructure_service import (
            BackupService,
            HIPAAComplianceService,
            SecurityAlertService,
            SecurityInfrastructureService,
            SecurityError,
            get_backup_service,
            get_hipaa_service,
            get_alert_service,
            get_security_infrastructure_service
        )
        from app.api.security import router as security_router
        
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False


def test_backup_service_initialization():
    """Test backup service can be initialized."""
    try:
        from app.services.security_infrastructure_service import (
            BackupService,
            get_backup_service
        )
        
        # Test direct initialization
        service = BackupService()
        assert service is not None
        assert service.backup_dir is not None
        
        # Test singleton getter
        service1 = get_backup_service()
        service2 = get_backup_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ Backup service initialization successful")
        return True
    except Exception as e:
        print(f"✗ Backup service initialization failed: {e}")
        return False


def test_hipaa_service_initialization():
    """Test HIPAA service can be initialized."""
    try:
        from app.services.security_infrastructure_service import (
            HIPAAComplianceService,
            get_hipaa_service
        )
        
        # Test direct initialization
        service = HIPAAComplianceService()
        assert service is not None
        
        # Test singleton getter
        service1 = get_hipaa_service()
        service2 = get_hipaa_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ HIPAA service initialization successful")
        return True
    except Exception as e:
        print(f"✗ HIPAA service initialization failed: {e}")
        return False


def test_alert_service_initialization():
    """Test alert service can be initialized."""
    try:
        from app.services.security_infrastructure_service import (
            SecurityAlertService,
            get_alert_service
        )
        
        # Test direct initialization
        service = SecurityAlertService()
        assert service is not None
        assert service.alert_threshold is not None
        
        # Test singleton getter
        service1 = get_alert_service()
        service2 = get_alert_service()
        assert service1 is service2  # Should be same instance
        
        print("✓ Alert service initialization successful")
        return True
    except Exception as e:
        print(f"✗ Alert service initialization failed: {e}")
        return False


def test_backup_service_methods():
    """Test backup service has all required methods."""
    try:
        from app.services.security_infrastructure_service import BackupService
        
        service = BackupService()
        
        # Check all required methods exist
        assert hasattr(service, 'create_backup')
        assert hasattr(service, 'restore_backup')
        assert hasattr(service, 'list_backups')
        assert hasattr(service, 'delete_backup')
        
        # Check methods are callable
        assert callable(service.create_backup)
        assert callable(service.restore_backup)
        assert callable(service.list_backups)
        assert callable(service.delete_backup)
        
        print("✓ Backup service has all required methods")
        return True
    except Exception as e:
        print(f"✗ Backup service methods test failed: {e}")
        return False


def test_hipaa_service_methods():
    """Test HIPAA service has all required methods."""
    try:
        from app.services.security_infrastructure_service import HIPAAComplianceService
        
        service = HIPAAComplianceService()
        
        # Check all required methods exist
        assert hasattr(service, 'validate_compliance')
        assert hasattr(service, '_check_encryption_at_rest')
        assert hasattr(service, '_check_encryption_in_transit')
        assert hasattr(service, '_check_access_controls')
        assert hasattr(service, '_check_audit_logging')
        assert hasattr(service, '_check_data_backup')
        
        # Check methods are callable
        assert callable(service.validate_compliance)
        
        print("✓ HIPAA service has all required methods")
        return True
    except Exception as e:
        print(f"✗ HIPAA service methods test failed: {e}")
        return False


def test_alert_service_methods():
    """Test alert service has all required methods."""
    try:
        from app.services.security_infrastructure_service import SecurityAlertService
        
        service = SecurityAlertService()
        
        # Check all required methods exist
        assert hasattr(service, 'generate_alert')
        assert hasattr(service, 'check_failed_login_attempts')
        assert hasattr(service, 'check_unauthorized_access')
        assert hasattr(service, 'check_large_data_export')
        
        # Check methods are callable
        assert callable(service.generate_alert)
        assert callable(service.check_failed_login_attempts)
        assert callable(service.check_unauthorized_access)
        assert callable(service.check_large_data_export)
        
        print("✓ Alert service has all required methods")
        return True
    except Exception as e:
        print(f"✗ Alert service methods test failed: {e}")
        return False


def test_hipaa_compliance_validation():
    """Test HIPAA compliance validation."""
    try:
        from app.services.security_infrastructure_service import HIPAAComplianceService
        
        service = HIPAAComplianceService()
        results = service.validate_compliance()
        
        # Check validation results structure
        assert 'validated_at' in results
        assert 'overall_status' in results
        assert 'checks' in results
        assert isinstance(results['checks'], list)
        assert len(results['checks']) > 0
        
        # Check each compliance check
        for check in results['checks']:
            assert 'check' in check
            assert 'requirement' in check
            assert 'status' in check
            assert 'details' in check
        
        print("✓ HIPAA compliance validation works correctly")
        return True
    except Exception as e:
        print(f"✗ HIPAA compliance validation test failed: {e}")
        return False


def test_alert_generation():
    """Test security alert generation."""
    try:
        from app.services.security_infrastructure_service import SecurityAlertService
        
        service = SecurityAlertService()
        alert = service.generate_alert(
            alert_type='test_alert',
            severity='medium',
            message='Test alert message',
            details={'test': 'data'}
        )
        
        # Check alert structure
        assert 'alert_id' in alert
        assert 'alert_type' in alert
        assert 'severity' in alert
        assert 'message' in alert
        assert 'details' in alert
        assert 'generated_at' in alert
        assert 'status' in alert
        
        assert alert['alert_type'] == 'test_alert'
        assert alert['severity'] == 'medium'
        assert alert['message'] == 'Test alert message'
        
        print("✓ Alert generation works correctly")
        return True
    except Exception as e:
        print(f"✗ Alert generation test failed: {e}")
        return False


def test_alert_thresholds():
    """Test alert threshold checking."""
    try:
        from app.services.security_infrastructure_service import SecurityAlertService
        
        service = SecurityAlertService()
        
        # Test failed login threshold
        alert = service.check_failed_login_attempts('user123', 5)
        assert alert is not None  # Should trigger alert
        
        alert = service.check_failed_login_attempts('user123', 3)
        assert alert is None  # Should not trigger alert
        
        # Test unauthorized access threshold
        alert = service.check_unauthorized_access('user123', 'resource', 3)
        assert alert is not None  # Should trigger alert
        
        # Test large export threshold
        alert = service.check_large_data_export('user123', 100)
        assert alert is not None  # Should trigger alert
        
        print("✓ Alert thresholds work correctly")
        return True
    except Exception as e:
        print(f"✗ Alert thresholds test failed: {e}")
        return False


def test_security_api_endpoints():
    """Test security API has all required endpoints."""
    try:
        from app.api.security import router
        
        # Get all routes
        routes = [route.path for route in router.routes]
        
        # Check required endpoints exist
        assert any('/backup/create' in route for route in routes)
        assert any('/backup/restore' in route for route in routes)
        assert any('/backup/list' in route for route in routes)
        assert any('/compliance/hipaa' in route for route in routes)
        assert any('/alerts/generate' in route for route in routes)
        assert any('/status' in route for route in routes)
        
        print("✓ Security API has all required endpoints")
        return True
    except Exception as e:
        print(f"✗ Security API endpoints test failed: {e}")
        return False


def test_security_error_handling():
    """Test security error class."""
    try:
        from app.services.security_infrastructure_service import SecurityError
        
        # Test error can be raised and caught
        try:
            raise SecurityError("Test error")
        except SecurityError as e:
            assert str(e) == "Test error"
        
        print("✓ Security error handling works")
        return True
    except Exception as e:
        print(f"✗ Security error handling test failed: {e}")
        return False


def test_security_infrastructure_service():
    """Test comprehensive security infrastructure service."""
    try:
        from app.services.security_infrastructure_service import (
            SecurityInfrastructureService,
            get_security_infrastructure_service
        )
        
        # Test initialization
        service = SecurityInfrastructureService()
        assert service is not None
        assert service.backup_service is not None
        assert service.hipaa_service is not None
        assert service.alert_service is not None
        
        # Test get_security_status
        status = service.get_security_status()
        assert 'timestamp' in status
        assert 'hipaa_compliance' in status
        assert 'backup_status' in status
        assert 'alert_system' in status
        
        # Test singleton
        service1 = get_security_infrastructure_service()
        service2 = get_security_infrastructure_service()
        assert service1 is service2
        
        print("✓ Security infrastructure service works correctly")
        return True
    except Exception as e:
        print(f"✗ Security infrastructure service test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Imports", test_imports),
        ("Backup Service Init", test_backup_service_initialization),
        ("HIPAA Service Init", test_hipaa_service_initialization),
        ("Alert Service Init", test_alert_service_initialization),
        ("Backup Service Methods", test_backup_service_methods),
        ("HIPAA Service Methods", test_hipaa_service_methods),
        ("Alert Service Methods", test_alert_service_methods),
        ("HIPAA Compliance Validation", test_hipaa_compliance_validation),
        ("Alert Generation", test_alert_generation),
        ("Alert Thresholds", test_alert_thresholds),
        ("Security API Endpoints", test_security_api_endpoints),
        ("Security Error Handling", test_security_error_handling),
        ("Security Infrastructure Service", test_security_infrastructure_service)
    ]
    
    print("\n" + "="*60)
    print("SECURITY INFRASTRUCTURE TEST SUITE")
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
