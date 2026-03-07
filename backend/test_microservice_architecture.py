"""
Tests for Microservice Architecture (Task 13.1)

Tests service discovery, health checks, monitoring, and inter-service communication.
Validates Requirements: 8.1, 8.3, 8.4
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import Mock, patch, AsyncMock
from fastapi.testclient import TestClient

from app.main import app
from app.services.health_service import HealthCheckService, health_service
from app.services.service_discovery import ServiceRegistry, ServiceClient


class TestHealthCheckService:
    """Test health check service functionality."""
    
    @pytest.fixture
    def health_check_service(self):
        """Create health check service instance."""
        return HealthCheckService()
    
    @pytest.mark.asyncio
    async def test_check_database_healthy(self, health_check_service, db_session):
        """Test database health check when database is healthy."""
        # The db_session fixture is async, so we can use it directly
        result = await health_check_service.check_database(db_session)
        
        assert result["status"] == "healthy"
        assert "latency_ms" in result
        assert result["latency_ms"] > 0
        # Pool info might not be available in test environment
        if "pool_size" in result:
            assert "connections_in_use" in result
            assert "connections_available" in result
    
    @pytest.mark.asyncio
    async def test_check_redis_healthy(self, health_check_service):
        """Test Redis health check when Redis is available."""
        with patch("redis.asyncio.from_url") as mock_redis:
            mock_client = AsyncMock()
            mock_client.ping = AsyncMock()
            mock_client.info = AsyncMock(return_value={
                "redis_version": "7.0.0",
                "connected_clients": 5,
                "used_memory_human": "1.5M"
            })
            mock_client.close = AsyncMock()
            mock_redis.return_value = mock_client
            
            result = await health_check_service.check_redis()
            
            assert result["status"] == "healthy"
            assert "latency_ms" in result
            assert result["version"] == "7.0.0"
            assert result["connected_clients"] == 5
    
    @pytest.mark.asyncio
    async def test_check_redis_unhealthy(self, health_check_service):
        """Test Redis health check when Redis is unavailable."""
        with patch("redis.asyncio.from_url", side_effect=Exception("Connection failed")):
            result = await health_check_service.check_redis()
            
            assert result["status"] == "unhealthy"
            assert "error" in result
    
    @pytest.mark.asyncio
    async def test_check_ai_models_healthy(self, health_check_service):
        """Test AI model health check when models are loaded."""
        mock_model_service = Mock()
        mock_model_service.text_model = Mock()
        mock_model_service.voice_model = Mock()
        mock_model_service.text_model_version = "1.0.0"
        mock_model_service.voice_model_version = "1.0.0"
        mock_model_service.device = Mock()
        mock_model_service.device.type = "cpu"
        
        result = await health_check_service.check_ai_models(mock_model_service)
        
        assert result["status"] == "healthy"
        assert result["text_model"]["loaded"] is True
        assert result["voice_model"]["loaded"] is True
        assert result["device"] == "cpu"
        assert result["gpu_available"] is False
    
    @pytest.mark.asyncio
    async def test_check_ai_models_degraded(self, health_check_service):
        """Test AI model health check when no models are loaded."""
        mock_model_service = Mock()
        mock_model_service.text_model = None
        mock_model_service.voice_model = None
        mock_model_service.text_model_version = None
        mock_model_service.voice_model_version = None
        mock_model_service.device = Mock()
        mock_model_service.device.type = "cpu"
        
        result = await health_check_service.check_ai_models(mock_model_service)
        
        assert result["status"] == "degraded"
        assert result["text_model"]["loaded"] is False
        assert result["voice_model"]["loaded"] is False
    
    @pytest.mark.asyncio
    async def test_check_disk_space(self, health_check_service):
        """Test disk space check."""
        result = await health_check_service.check_disk_space()
        
        assert "status" in result
        assert result["status"] in ["healthy", "warning", "unknown"]
        
        if "paths" in result:
            for path_name, path_info in result["paths"].items():
                if "error" not in path_info:
                    assert "total_gb" in path_info
                    assert "used_gb" in path_info
                    assert "free_gb" in path_info
                    assert "percent_used" in path_info
    
    @pytest.mark.asyncio
    async def test_check_memory(self, health_check_service):
        """Test memory usage check."""
        result = await health_check_service.check_memory()
        
        assert "status" in result
        assert result["status"] in ["healthy", "warning", "unknown"]
        
        if result["status"] != "unknown":
            assert "total_gb" in result
            assert "available_gb" in result
            assert "used_gb" in result
            assert "percent_used" in result
            assert result["percent_used"] >= 0
            assert result["percent_used"] <= 100
    
    @pytest.mark.asyncio
    async def test_liveness_check(self, health_check_service):
        """Test liveness check."""
        result = await health_check_service.liveness_check()
        
        assert result["status"] == "alive"
        assert "timestamp" in result
        assert "uptime_seconds" in result
        assert result["uptime_seconds"] >= 0
    
    @pytest.mark.asyncio
    async def test_readiness_check_ready(self, health_check_service, db_session):
        """Test readiness check when service is ready."""
        mock_model_service = Mock()
        mock_model_service.text_model = Mock()
        mock_model_service.voice_model = None
        mock_model_service.text_model_version = "1.0.0"
        mock_model_service.voice_model_version = None
        mock_model_service.device = Mock()
        mock_model_service.device.type = "cpu"
        
        result = await health_check_service.readiness_check(db_session, mock_model_service)
        
        assert result["status"] == "ready"
        assert result["database"] == "healthy"
        assert result["models_loaded"] is True
    
    @pytest.mark.asyncio
    async def test_readiness_check_not_ready(self, health_check_service, db_session):
        """Test readiness check when service is not ready."""
        mock_model_service = Mock()
        mock_model_service.text_model = None
        mock_model_service.voice_model = None
        mock_model_service.text_model_version = None
        mock_model_service.voice_model_version = None
        mock_model_service.device = Mock()
        mock_model_service.device.type = "cpu"
        
        result = await health_check_service.readiness_check(db_session, mock_model_service)
        
        assert result["status"] == "not_ready"
        assert result["models_loaded"] is False


class TestServiceDiscovery:
    """Test service discovery and registry functionality."""
    
    @pytest.fixture
    def service_registry(self):
        """Create service registry instance."""
        return ServiceRegistry()
    
    def test_register_service(self, service_registry):
        """Test service registration."""
        service_registry.register_service(
            name="test-service",
            url="http://localhost:8001",
            health_endpoint="/health",
            metadata={"version": "1.0.0"}
        )
        
        service = service_registry.get_service("test-service")
        
        assert service is not None
        assert service["url"] == "http://localhost:8001"
        assert service["health_endpoint"] == "/health"
        assert service["metadata"]["version"] == "1.0.0"
        assert service["status"] == "unknown"
        assert service["consecutive_failures"] == 0
    
    def test_unregister_service(self, service_registry):
        """Test service unregistration."""
        service_registry.register_service(
            name="test-service",
            url="http://localhost:8001"
        )
        
        assert service_registry.get_service("test-service") is not None
        
        service_registry.unregister_service("test-service")
        
        assert service_registry.get_service("test-service") is None
    
    def test_get_all_services(self, service_registry):
        """Test getting all services."""
        service_registry.register_service("service1", "http://localhost:8001")
        service_registry.register_service("service2", "http://localhost:8002")
        
        services = service_registry.get_all_services()
        
        assert len(services) == 2
        assert "service1" in services
        assert "service2" in services
    
    @pytest.mark.asyncio
    async def test_check_service_health_success(self, service_registry):
        """Test successful service health check."""
        service_registry.register_service(
            name="test-service",
            url="http://localhost:8001",
            health_endpoint="/health"
        )
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = Mock()
            mock_response.status_code = 200
            
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.get = AsyncMock(return_value=mock_response)
            mock_client.return_value = mock_context
            
            result = await service_registry.check_service_health("test-service")
            
            assert result is True
            
            service = service_registry.get_service("test-service")
            assert service["status"] == "healthy"
            assert service["consecutive_failures"] == 0
            assert service["last_success"] is not None
    
    @pytest.mark.asyncio
    async def test_check_service_health_failure(self, service_registry):
        """Test failed service health check."""
        service_registry.register_service(
            name="test-service",
            url="http://localhost:8001",
            health_endpoint="/health"
        )
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.get = AsyncMock(
                side_effect=Exception("Connection refused")
            )
            mock_client.return_value = mock_context
            
            result = await service_registry.check_service_health("test-service")
            
            assert result is False
            
            service = service_registry.get_service("test-service")
            assert service["status"] == "unhealthy"
            assert service["consecutive_failures"] == 1
    
    def test_get_healthy_services(self, service_registry):
        """Test getting list of healthy services."""
        service_registry.register_service("service1", "http://localhost:8001")
        service_registry.register_service("service2", "http://localhost:8002")
        
        # Manually set statuses
        service_registry.services["service1"]["status"] = "healthy"
        service_registry.services["service2"]["status"] = "unhealthy"
        
        healthy = service_registry.get_healthy_services()
        
        assert len(healthy) == 1
        assert "service1" in healthy
        assert "service2" not in healthy


class TestServiceClient:
    """Test service client for inter-service communication."""
    
    @pytest.fixture
    def service_registry(self):
        """Create service registry instance."""
        registry = ServiceRegistry()
        registry.register_service(
            name="test-service",
            url="http://localhost:8001",
            health_endpoint="/health"
        )
        registry.services["test-service"]["status"] = "healthy"
        return registry
    
    @pytest.fixture
    def service_client(self, service_registry):
        """Create service client instance."""
        return ServiceClient(service_registry)
    
    @pytest.mark.asyncio
    async def test_call_service_get_success(self, service_client):
        """Test successful GET request to service."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"result": "success"}
            mock_response.raise_for_status = Mock()
            
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.get = AsyncMock(return_value=mock_response)
            mock_client.return_value = mock_context
            
            result = await service_client.call_service(
                service_name="test-service",
                endpoint="/api/data",
                method="GET"
            )
            
            assert result == {"result": "success"}
    
    @pytest.mark.asyncio
    async def test_call_service_post_success(self, service_client):
        """Test successful POST request to service."""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = Mock()
            mock_response.status_code = 201
            mock_response.json.return_value = {"id": 123}
            mock_response.raise_for_status = Mock()
            
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.post = AsyncMock(return_value=mock_response)
            mock_client.return_value = mock_context
            
            result = await service_client.call_service(
                service_name="test-service",
                endpoint="/api/data",
                method="POST",
                data={"name": "test"}
            )
            
            assert result == {"id": 123}
    
    @pytest.mark.asyncio
    async def test_call_service_not_found(self, service_client):
        """Test calling non-existent service."""
        result = await service_client.call_service(
            service_name="non-existent",
            endpoint="/api/data"
        )
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_call_service_with_retry(self, service_client):
        """Test service call with retry on failure."""
        service_client.max_retries = 2
        service_client.retry_delay = 0.1
        
        with patch("httpx.AsyncClient") as mock_client:
            # First call fails, second succeeds
            mock_response_fail = Mock()
            mock_response_fail.raise_for_status = Mock(side_effect=Exception("Timeout"))
            
            mock_response_success = Mock()
            mock_response_success.status_code = 200
            mock_response_success.json.return_value = {"result": "success"}
            mock_response_success.raise_for_status = Mock()
            
            mock_context = AsyncMock()
            mock_context.__aenter__.return_value.get = AsyncMock(
                side_effect=[mock_response_fail, mock_response_success]
            )
            mock_client.return_value = mock_context
            
            result = await service_client.call_service(
                service_name="test-service",
                endpoint="/api/data"
            )
            
            assert result == {"result": "success"}


class TestHealthEndpoints:
    """Test health check API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)
    
    def test_health_endpoint(self, client):
        """Test basic health endpoint."""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "alive"
        assert "timestamp" in data
        assert "uptime_seconds" in data
    
    def test_liveness_endpoint(self, client):
        """Test liveness probe endpoint."""
        response = client.get("/health/live")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "alive"
        assert "uptime_seconds" in data
    
    def test_services_endpoint(self, client):
        """Test services listing endpoint."""
        response = client.get("/services")
        
        assert response.status_code == 200
        data = response.json()
        
        assert "services" in data
        assert "healthy_count" in data
        assert "total_count" in data
        assert "timestamp" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
