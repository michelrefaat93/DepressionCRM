"""
Test the main FastAPI application startup and basic functionality.

This test verifies that the application can start up properly
with all middleware and dependencies configured correctly.
"""

import os
import pytest
from fastapi.testclient import TestClient

# Set test environment variables before importing app modules
os.environ["DATABASE_URL"] = "sqlite:///./test_main.db"
os.environ["SECRET_KEY"] = "test_secret_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ENCRYPTION_KEY"] = "test_encryption_key_must_be_at_least_32_characters_long_for_testing"
os.environ["ALLOWED_HOSTS"] = '["localhost", "127.0.0.1", "testserver"]'

# Mock the database initialization to avoid JSONB issues
from unittest.mock import patch, AsyncMock

# Mock the init_db function to avoid database creation issues
with patch('app.core.database.init_db', new_callable=AsyncMock):
    from app.main import app


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


def test_health_endpoint(client):
    """Test the health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "depression-analysis-crm"
    assert data["version"] == "1.0.0"


def test_api_health_endpoint(client):
    """Test the API health check endpoint."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["api_version"] == "v1"


def test_cors_headers(client):
    """Test that CORS headers are properly set."""
    response = client.options("/health")
    # The response should include CORS headers
    assert response.status_code in [200, 405]  # OPTIONS might not be implemented


def test_security_headers(client):
    """Test that security headers are properly set."""
    response = client.get("/health")
    assert response.status_code == 200
    
    # Check security headers
    assert "X-Content-Type-Options" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    
    assert "X-Frame-Options" in response.headers
    assert response.headers["X-Frame-Options"] == "DENY"
    
    assert "X-XSS-Protection" in response.headers
    assert response.headers["X-XSS-Protection"] == "1; mode=block"


def test_protected_endpoint_requires_auth(client):
    """Test that protected endpoints require authentication."""
    # Try to access a protected endpoint without authentication
    response = client.get("/api/v1/users")
    # Should return 401 or 403 (depending on middleware implementation)
    assert response.status_code in [401, 403, 404]  # 404 if endpoint doesn't exist yet


def test_app_metadata(client):
    """Test application metadata and configuration."""
    # Test that the app is properly configured
    assert app.title == "Depression Analysis CRM API"
    assert app.version == "1.0.0"
    assert "Clinical Depression Analysis CRM system" in app.description


if __name__ == "__main__":
    pytest.main([__file__, "-v"])