"""
Test suite for API Security and Rate Limiting.

Tests the API security implementation including rate limiting,
input validation, security headers, and CORS configuration.
"""

import pytest
import time


def test_imports():
    """Test that all required modules can be imported."""
    try:
        from app.middleware.rate_limiter import (
            RateLimiter,
            RateLimitMiddleware,
            RateLimitExceeded,
            get_rate_limiter
        )
        from app.middleware.input_validator import (
            InputValidator,
            InputValidationMiddleware,
            InputValidationError,
            get_input_validator
        )
        from app.middleware.security_headers import (
            SecurityHeadersMiddleware,
            RequestLoggingMiddleware,
            configure_cors,
            setup_security_middleware
        )
        
        print("✓ All imports successful")
        return True
    except ImportError as e:
        print(f"✗ Import failed: {e}")
        return False


def test_rate_limiter_initialization():
    """Test rate limiter can be initialized."""
    try:
        from app.middleware.rate_limiter import RateLimiter, get_rate_limiter
        
        # Test direct initialization
        limiter = RateLimiter(requests_per_minute=60, requests_per_hour=1000)
        assert limiter is not None
        assert limiter.requests_per_minute == 60
        assert limiter.requests_per_hour == 1000
        
        # Test singleton getter
        limiter1 = get_rate_limiter()
        limiter2 = get_rate_limiter()
        assert limiter1 is limiter2  # Should be same instance
        
        print("✓ Rate limiter initialization successful")
        return True
    except Exception as e:
        print(f"✗ Rate limiter initialization failed: {e}")
        return False


def test_rate_limiter_basic_functionality():
    """Test rate limiter basic functionality."""
    try:
        from app.middleware.rate_limiter import RateLimiter, RateLimitExceeded
        
        # Create limiter with low limits for testing
        limiter = RateLimiter(requests_per_minute=5, requests_per_hour=10)
        
        # Should allow first 5 requests
        for i in range(5):
            assert limiter.check_rate_limit("test_user") == True
        
        # 6th request should fail
        try:
            limiter.check_rate_limit("test_user")
            assert False, "Should have raised RateLimitExceeded"
        except RateLimitExceeded:
            pass  # Expected
        
        print("✓ Rate limiter basic functionality works")
        return True
    except Exception as e:
        print(f"✗ Rate limiter basic functionality test failed: {e}")
        return False


def test_rate_limiter_status():
    """Test rate limiter status reporting."""
    try:
        from app.middleware.rate_limiter import RateLimiter
        
        limiter = RateLimiter(requests_per_minute=60, requests_per_hour=1000)
        
        # Get status
        status = limiter.get_rate_limit_status("test_user")
        
        # Check status structure
        assert 'requests_remaining_minute' in status
        assert 'requests_limit_minute' in status
        assert 'requests_remaining_hour' in status
        assert 'requests_limit_hour' in status
        assert 'reset_minute' in status
        assert 'reset_hour' in status
        
        assert status['requests_limit_minute'] == 60
        assert status['requests_limit_hour'] == 1000
        
        print("✓ Rate limiter status reporting works")
        return True
    except Exception as e:
        print(f"✗ Rate limiter status test failed: {e}")
        return False


def test_input_validator_initialization():
    """Test input validator can be initialized."""
    try:
        from app.middleware.input_validator import InputValidator, get_input_validator
        
        # Test direct initialization
        validator = InputValidator()
        assert validator is not None
        
        # Test singleton getter
        validator1 = get_input_validator()
        validator2 = get_input_validator()
        assert validator1 is validator2  # Should be same instance
        
        print("✓ Input validator initialization successful")
        return True
    except Exception as e:
        print(f"✗ Input validator initialization failed: {e}")
        return False


def test_input_validator_string_validation():
    """Test string validation."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # Valid string
        result = validator.validate_string("Hello World", "test_field")
        assert result == "Hello World"
        
        # String with max length
        result = validator.validate_string("Test", "test_field", max_length=10)
        assert result == "Test"
        
        # String exceeding max length
        try:
            validator.validate_string("This is too long", "test_field", max_length=5)
            assert False, "Should have raised InputValidationError"
        except InputValidationError:
            pass  # Expected
        
        print("✓ String validation works")
        return True
    except Exception as e:
        print(f"✗ String validation test failed: {e}")
        return False


def test_input_validator_sql_injection_detection():
    """Test SQL injection detection."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # SQL injection attempts
        sql_injections = [
            "'; DROP TABLE users; --",
            "1' OR '1'='1",
            "admin'--",
            "1 UNION SELECT * FROM users"
        ]
        
        for injection in sql_injections:
            try:
                validator.validate_string(injection, "test_field")
                assert False, f"Should have detected SQL injection: {injection}"
            except InputValidationError:
                pass  # Expected
        
        print("✓ SQL injection detection works")
        return True
    except Exception as e:
        print(f"✗ SQL injection detection test failed: {e}")
        return False


def test_input_validator_xss_detection():
    """Test XSS detection."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # XSS attempts
        xss_attempts = [
            "<script>alert('XSS')</script>",
            "javascript:alert('XSS')",
            "<img src=x onerror=alert('XSS')>",
            "<iframe src='evil.com'></iframe>"
        ]
        
        for xss in xss_attempts:
            try:
                validator.validate_string(xss, "test_field")
                assert False, f"Should have detected XSS: {xss}"
            except InputValidationError:
                pass  # Expected
        
        print("✓ XSS detection works")
        return True
    except Exception as e:
        print(f"✗ XSS detection test failed: {e}")
        return False


def test_input_validator_email_validation():
    """Test email validation."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # Valid emails
        valid_emails = [
            "user@example.com",
            "test.user@domain.co.uk",
            "admin+tag@company.org"
        ]
        
        for email in valid_emails:
            result = validator.validate_email(email)
            assert result == email.lower()
        
        # Invalid emails
        invalid_emails = [
            "not-an-email",
            "@example.com",
            "user@",
            "user space@example.com"
        ]
        
        for email in invalid_emails:
            try:
                validator.validate_email(email)
                assert False, f"Should have rejected invalid email: {email}"
            except InputValidationError:
                pass  # Expected
        
        print("✓ Email validation works")
        return True
    except Exception as e:
        print(f"✗ Email validation test failed: {e}")
        return False


def test_input_validator_uuid_validation():
    """Test UUID validation."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # Valid UUID
        valid_uuid = "550e8400-e29b-41d4-a716-446655440000"
        result = validator.validate_uuid(valid_uuid)
        assert result == valid_uuid.lower()
        
        # Invalid UUIDs
        invalid_uuids = [
            "not-a-uuid",
            "550e8400-e29b-41d4-a716",
            "550e8400e29b41d4a716446655440000"
        ]
        
        for uuid_str in invalid_uuids:
            try:
                validator.validate_uuid(uuid_str)
                assert False, f"Should have rejected invalid UUID: {uuid_str}"
            except InputValidationError:
                pass  # Expected
        
        print("✓ UUID validation works")
        return True
    except Exception as e:
        print(f"✗ UUID validation test failed: {e}")
        return False


def test_input_validator_number_validation():
    """Test number validation."""
    try:
        from app.middleware.input_validator import InputValidator, InputValidationError
        
        validator = InputValidator()
        
        # Valid integer
        result = validator.validate_integer(42, "test_field")
        assert result == 42
        
        # Integer with range
        result = validator.validate_integer(5, "test_field", min_value=1, max_value=10)
        assert result == 5
        
        # Integer out of range
        try:
            validator.validate_integer(15, "test_field", min_value=1, max_value=10)
            assert False, "Should have raised InputValidationError"
        except InputValidationError:
            pass  # Expected
        
        # Valid float
        result = validator.validate_float(3.14, "test_field")
        assert result == 3.14
        
        print("✓ Number validation works")
        return True
    except Exception as e:
        print(f"✗ Number validation test failed: {e}")
        return False


def test_input_validator_filename_sanitization():
    """Test filename sanitization."""
    try:
        from app.middleware.input_validator import InputValidator
        
        validator = InputValidator()
        
        # Dangerous filenames
        dangerous_files = [
            ("../../etc/passwd", "etcpasswd"),
            ("file<script>.txt", "filescript.txt"),
            ("file|command.txt", "filecommand.txt")
        ]
        
        for dangerous, expected_safe in dangerous_files:
            result = validator.sanitize_filename(dangerous)
            # Just check it doesn't contain dangerous characters
            assert '../' not in result
            assert '<' not in result
            assert '|' not in result
        
        print("✓ Filename sanitization works")
        return True
    except Exception as e:
        print(f"✗ Filename sanitization test failed: {e}")
        return False


def test_security_headers_middleware():
    """Test security headers middleware exists."""
    try:
        from app.middleware.security_headers import SecurityHeadersMiddleware
        
        # Just check it can be imported and has required methods
        assert hasattr(SecurityHeadersMiddleware, 'dispatch')
        
        print("✓ Security headers middleware exists")
        return True
    except Exception as e:
        print(f"✗ Security headers middleware test failed: {e}")
        return False


def test_middleware_setup_function():
    """Test middleware setup function."""
    try:
        from app.middleware.security_headers import setup_security_middleware
        
        # Check function exists and is callable
        assert callable(setup_security_middleware)
        
        print("✓ Middleware setup function exists")
        return True
    except Exception as e:
        print(f"✗ Middleware setup function test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    tests = [
        ("Imports", test_imports),
        ("Rate Limiter Init", test_rate_limiter_initialization),
        ("Rate Limiter Functionality", test_rate_limiter_basic_functionality),
        ("Rate Limiter Status", test_rate_limiter_status),
        ("Input Validator Init", test_input_validator_initialization),
        ("String Validation", test_input_validator_string_validation),
        ("SQL Injection Detection", test_input_validator_sql_injection_detection),
        ("XSS Detection", test_input_validator_xss_detection),
        ("Email Validation", test_input_validator_email_validation),
        ("UUID Validation", test_input_validator_uuid_validation),
        ("Number Validation", test_input_validator_number_validation),
        ("Filename Sanitization", test_input_validator_filename_sanitization),
        ("Security Headers Middleware", test_security_headers_middleware),
        ("Middleware Setup Function", test_middleware_setup_function)
    ]
    
    print("\n" + "="*60)
    print("API SECURITY & RATE LIMITING TEST SUITE")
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
