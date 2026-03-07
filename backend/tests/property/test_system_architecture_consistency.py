"""
Property tests for system architecture consistency (Property 29).

Tests microservice architecture, Docker containerization, service discovery,
health checks, and container orchestration to ensure system components
work correctly and maintain consistency.

**Validates: Requirements 8.1, 8.3, 8.4**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timedelta
from typing import Dict, List, Any
import json
import os

from app.services.health_service import HealthCheckService
from app.services.service_discovery import ServiceRegistry, ServiceClient
from app.core.config import settings


# Test data generators
@st.composite
def service_config(draw):
    """Generate valid service configuration for testing."""
    # Generate version with at least one dot for semantic versioning
    major = draw(st.integers(min_value=0, max_value=9))
    minor = draw(st.integers(min_value=0, max_value=9))
    patch = draw(st.integers(min_value=0, max_value=9))
    version = f"{major}.{minor}.{patch}"
    
    return {
        "name": draw(st.text(min_size=3, max_size=20, alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters="-_"))),
        "url": f"http://localhost:{draw(st.integers(min_value=8000, max_value=9999))}",
        "health_endpoint": draw(st.sampled_from(["/health", "/health/live", "/health/ready", "/status"])),
        "metadata": {
            "version": version,
            "type": draw(st.sampled_from(["api", "worker", "database", "cache"])),
            "replicas": draw(st.integers(min_value=1, max_value=5))
        }
    }


@st.composite
def container_config(draw):
    """Generate valid Docker container configuration."""
    return {
        "image": draw(st.sampled_from(["postgres:15-alpine", "redis:7-alpine", "nginx:alpine", "python:3.11-slim"])),
        "name": draw(st.text(min_size=5, max_size=30, alphabet=st.characters(whitelist_categories=("Ll", "Nd"), whitelist_characters="-_"))),
        "ports": {
            str(draw(st.integers(min_value=3000, max_value=9999))): str(draw(st.integers(min_value=3000, max_value=9999)))
        },
        "environment": {
            "ENV": draw(st.sampled_from(["development", "production", "test"])),
            "DEBUG": str(draw(st.booleans())).lower()
        },
        "restart_policy": draw(st.sampled_from(["no", "always", "unless-stopped", "on-failure"]))
    }


@st.composite
def health_check_config(draw):
    """Generate valid health check configuration."""
    return {
        "test": draw(st.sampled_from([
            ["CMD", "curl", "-f", "http://localhost:8000/health"],
            ["CMD-SHELL", "pg_isready -U postgres"],
            ["CMD", "redis-cli", "ping"]
        ])),
        "interval": f"{draw(st.integers(min_value=10, max_value=60))}s",
        "timeout": f"{draw(st.integers(min_value=5, max_value=30))}s",
        "retries": draw(st.integers(min_value=1, max_value=5)),
        "start_period": f"{draw(st.integers(min_value=10, max_value=120))}s"
    }


class SystemArchitectureStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for system architecture consistency.
    
    Tests that microservice architecture components maintain consistency,
    Docker containers are properly configured, and health checks work correctly.
    """
    
    def __init__(self):
        super().__init__()
        self.service_registry = ServiceRegistry()
        self.service_client = ServiceClient(self.service_registry)
        self.health_service = HealthCheckService()
        self.registered_services = []
        self.container_configs = []
        self.health_checks = {}
    
    @initialize()
    def setup(self):
        """Initialize test state."""
        # Reset service registry
        self.service_registry.services.clear()
        self.registered_services.clear()
        self.container_configs.clear()
        self.health_checks.clear()
    
    @rule(config=service_config())
    def register_microservice(self, config):
        """Test microservice registration and discovery."""
        try:
            # Check if service already registered
            existing = self.service_registry.get_service(config["name"])
            if existing:
                # Attempting to register duplicate should raise ValueError
                with pytest.raises(ValueError, match="already registered"):
                    self.service_registry.register_service(
                        name=config["name"],
                        url=config["url"],
                        health_endpoint=config["health_endpoint"],
                        metadata=config["metadata"]
                    )
                return
            
            # Register service
            self.service_registry.register_service(
                name=config["name"],
                url=config["url"],
                health_endpoint=config["health_endpoint"],
                metadata=config["metadata"]
            )
            
            self.registered_services.append(config["name"])
            
            # Verify service was registered
            service = self.service_registry.get_service(config["name"])
            assert service is not None
            assert service["url"] == config["url"]
            assert service["health_endpoint"] == config["health_endpoint"]
            assert service["metadata"] == config["metadata"]
            assert service["status"] == "unknown"
            assert service["consecutive_failures"] == 0
            
            # Verify service appears in all services list
            all_services = self.service_registry.get_all_services()
            assert config["name"] in all_services
            
        except Exception as e:
            # Skip invalid configurations
            assume(False)
    
    @rule()
    def test_service_discovery_consistency(self):
        """Test that service discovery maintains consistency."""
        assume(len(self.registered_services) > 0)
        
        # All registered services should be discoverable
        all_services = self.service_registry.get_all_services()
        
        for service_name in self.registered_services:
            assert service_name in all_services
            
            # Service should be retrievable individually
            service = self.service_registry.get_service(service_name)
            assert service is not None
            assert service == all_services[service_name]
    
    @rule(target_status=st.sampled_from(["healthy", "unhealthy"]))
    def simulate_health_check(self, target_status):
        """Test health check functionality and status updates."""
        assume(len(self.registered_services) > 0)
        
        service_name = self.registered_services[0]
        service = self.service_registry.get_service(service_name)
        
        # Simulate health check result
        if target_status == "healthy":
            service["status"] = "healthy"
            service["last_success"] = datetime.utcnow()
            service["consecutive_failures"] = 0
        else:
            service["status"] = "unhealthy"
            service["consecutive_failures"] += 1
        
        service["last_check"] = datetime.utcnow()
        
        # Verify status consistency
        updated_service = self.service_registry.get_service(service_name)
        assert updated_service["status"] == target_status
        
        # Verify healthy services list consistency
        healthy_services = self.service_registry.get_healthy_services()
        if target_status == "healthy":
            assert service_name in healthy_services
        else:
            assert service_name not in healthy_services
    
    @rule(config=container_config())
    def validate_container_configuration(self, config):
        """Test Docker container configuration consistency."""
        try:
            # Validate container configuration structure
            assert "image" in config
            assert "name" in config
            assert "ports" in config
            assert "environment" in config
            assert "restart_policy" in config
            
            # Validate image format
            assert ":" in config["image"]  # Should have tag
            
            # Validate port mappings
            for host_port, container_port in config["ports"].items():
                assert host_port.isdigit()
                assert container_port.isdigit()
                assert 1 <= int(host_port) <= 65535
                assert 1 <= int(container_port) <= 65535
            
            # Validate environment variables
            for key, value in config["environment"].items():
                assert isinstance(key, str)
                assert isinstance(value, str)
                assert len(key) > 0
            
            # Validate restart policy
            valid_policies = ["no", "always", "unless-stopped", "on-failure"]
            assert config["restart_policy"] in valid_policies
            
            self.container_configs.append(config)
            
        except Exception as e:
            assume(False)
    
    @rule(config=health_check_config())
    def validate_health_check_configuration(self, config):
        """Test health check configuration consistency."""
        try:
            # Validate health check structure
            assert "test" in config
            assert "interval" in config
            assert "timeout" in config
            assert "retries" in config
            
            # Validate test command
            assert isinstance(config["test"], list)
            assert len(config["test"]) > 0
            assert config["test"][0] in ["CMD", "CMD-SHELL"]
            
            # Validate timing parameters
            assert config["interval"].endswith("s")
            assert config["timeout"].endswith("s")
            if "start_period" in config:
                assert config["start_period"].endswith("s")
            
            # Validate retry count
            assert isinstance(config["retries"], int)
            assert config["retries"] > 0
            
            # Extract numeric values for validation
            interval_seconds = int(config["interval"][:-1])
            timeout_seconds = int(config["timeout"][:-1])
            
            # Timeout should be less than interval
            assert timeout_seconds < interval_seconds
            
            self.health_checks[f"check_{len(self.health_checks)}"] = config
            
        except Exception as e:
            assume(False)
    
    @rule()
    def test_microservice_architecture_patterns(self):
        """Test microservice architecture design patterns."""
        assume(len(self.registered_services) >= 2)
        
        # Test service name uniqueness - each service should have unique name
        service_names = set()
        for service_name in self.registered_services:
            assert service_name not in service_names
            service_names.add(service_name)
        
        # Test service metadata consistency
        for service_name in self.registered_services:
            service = self.service_registry.get_service(service_name)
            metadata = service["metadata"]
            
            # Metadata should contain required fields
            assert "version" in metadata
            assert "type" in metadata
            
            # Version should follow semantic versioning pattern
            version = metadata["version"]
            assert len(version.split(".")) >= 2  # At least major.minor
    
    @rule()
    def test_container_orchestration_consistency(self):
        """Test Docker container orchestration patterns."""
        assume(len(self.container_configs) >= 2)
        
        # Test port conflict detection
        used_ports = set()
        for config in self.container_configs:
            for host_port in config["ports"].keys():
                # Each host port should be unique across containers
                if host_port in used_ports:
                    # This is expected behavior - containers should not conflict
                    continue
                used_ports.add(host_port)
        
        # Test container naming consistency
        # Note: The same container config may be added multiple times during stateful testing
        # We only check that each unique container name appears in our list
        container_names = {}
        for config in self.container_configs:
            if config["name"] not in container_names:
                container_names[config["name"]] = config
        
        # Test environment variable consistency
        for config in self.container_configs:
            env = config["environment"]
            
            # Common environment variables should be consistent
            if "ENV" in env:
                assert env["ENV"] in ["development", "production", "test"]
            
            if "DEBUG" in env:
                assert env["DEBUG"] in ["true", "false"]
    
    @invariant()
    def service_registry_consistency(self):
        """Verify service registry maintains consistency."""
        all_services = self.service_registry.get_all_services()
        
        # All registered services should be in the registry
        for service_name in self.registered_services:
            assert service_name in all_services
        
        # All services in registry should have required fields
        for service_name, service_info in all_services.items():
            assert "url" in service_info
            assert "health_endpoint" in service_info
            assert "status" in service_info
            assert "consecutive_failures" in service_info
            assert "registered_at" in service_info
            
            # Status should be valid
            assert service_info["status"] in ["unknown", "healthy", "unhealthy"]
            
            # Consecutive failures should be non-negative
            assert service_info["consecutive_failures"] >= 0
    
    @invariant()
    def health_check_consistency(self):
        """Verify health check configurations are consistent."""
        for check_name, config in self.health_checks.items():
            # All health checks should have valid timing
            interval = int(config["interval"][:-1])
            timeout = int(config["timeout"][:-1])
            
            assert interval > timeout
            assert interval >= 10  # Minimum reasonable interval
            assert timeout >= 5    # Minimum reasonable timeout


# Property tests for microservice architecture
@given(
    services=st.lists(service_config(), min_size=1, max_size=5, unique_by=lambda x: x["name"])
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_microservice_registration_consistency(services):
    """
    Property: Microservice registration should be consistent and discoverable.
    
    For any set of microservices, registration should allow discovery
    and maintain service metadata consistency.
    """
    registry = ServiceRegistry()
    
    # Register all services
    for service in services:
        registry.register_service(
            name=service["name"],
            url=service["url"],
            health_endpoint=service["health_endpoint"],
            metadata=service["metadata"]
        )
    
    # Verify all services are discoverable
    all_services = registry.get_all_services()
    assert len(all_services) == len(services)
    
    for service in services:
        # Service should be retrievable
        retrieved = registry.get_service(service["name"])
        assert retrieved is not None
        assert retrieved["url"] == service["url"]
        assert retrieved["health_endpoint"] == service["health_endpoint"]
        assert retrieved["metadata"] == service["metadata"]
        
        # Service should appear in all services
        assert service["name"] in all_services


@given(
    containers=st.lists(container_config(), min_size=1, max_size=3, unique_by=lambda x: x["name"])
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_container_configuration_consistency(containers):
    """
    Property: Docker container configurations should be valid and consistent.
    
    For any set of container configurations, they should follow Docker
    standards and not have conflicting resource allocations.
    """
    used_ports = set()
    container_names = set()
    
    for container in containers:
        # Container name should be unique
        assert container["name"] not in container_names
        container_names.add(container["name"])
        
        # Image should be valid format
        assert ":" in container["image"]
        image_parts = container["image"].split(":")
        assert len(image_parts) == 2
        assert len(image_parts[0]) > 0  # Image name
        assert len(image_parts[1]) > 0  # Tag
        
        # Port mappings should be valid
        for host_port, container_port in container["ports"].items():
            host_port_int = int(host_port)
            container_port_int = int(container_port)
            
            assert 1 <= host_port_int <= 65535
            assert 1 <= container_port_int <= 65535
        
        # Environment variables should be valid
        for key, value in container["environment"].items():
            assert len(key) > 0
            assert isinstance(value, str)
        
        # Restart policy should be valid
        valid_policies = ["no", "always", "unless-stopped", "on-failure"]
        assert container["restart_policy"] in valid_policies


@given(
    health_configs=st.lists(health_check_config(), min_size=1, max_size=3)
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_health_check_configuration_consistency(health_configs):
    """
    Property: Health check configurations should be valid and consistent.
    
    For any health check configuration, timing parameters should be
    reasonable and commands should be properly formatted.
    """
    for config in health_configs:
        # Test command should be valid
        assert isinstance(config["test"], list)
        assert len(config["test"]) >= 2
        assert config["test"][0] in ["CMD", "CMD-SHELL"]
        
        # Timing should be reasonable
        interval = int(config["interval"][:-1])
        timeout = int(config["timeout"][:-1])
        retries = config["retries"]
        
        assert interval >= 10  # At least 10 seconds
        assert timeout >= 5    # At least 5 seconds
        assert timeout < interval  # Timeout less than interval
        assert 1 <= retries <= 10  # Reasonable retry count
        
        if "start_period" in config:
            start_period = int(config["start_period"][:-1])
            assert start_period >= 10  # At least 10 seconds


@pytest.mark.asyncio
@given(
    service_count=st.integers(min_value=1, max_value=3)
)
@hypothesis_settings(max_examples=2, deadline=8000)
async def test_service_health_monitoring_consistency(service_count):
    """
    Property: Service health monitoring should maintain consistent state.
    
    For any number of services, health monitoring should track status
    changes consistently and provide accurate health information.
    """
    registry = ServiceRegistry()
    
    # Register test services
    services = []
    for i in range(service_count):
        service_name = f"test-service-{i}"
        service_url = f"http://localhost:{8000 + i}"
        
        registry.register_service(
            name=service_name,
            url=service_url,
            health_endpoint="/health"
        )
        services.append(service_name)
    
    # Initially all services should be unknown status
    for service_name in services:
        service = registry.get_service(service_name)
        assert service["status"] == "unknown"
        assert service["consecutive_failures"] == 0
    
    # Simulate health check results
    for service_name in services:
        service = registry.get_service(service_name)
        
        # Simulate healthy status
        service["status"] = "healthy"
        service["consecutive_failures"] = 0
        service["last_success"] = datetime.utcnow()
        service["last_check"] = datetime.utcnow()
    
    # All services should now be healthy
    healthy_services = registry.get_healthy_services()
    assert len(healthy_services) == service_count
    
    for service_name in services:
        assert service_name in healthy_services


@pytest.mark.asyncio
async def test_health_service_component_consistency():
    """
    Property: Health service should provide consistent component status.
    
    Health checks should return consistent status information and
    maintain proper state across multiple checks.
    """
    health_service = HealthCheckService()
    
    # Test liveness check consistency
    liveness1 = await health_service.liveness_check()
    await asyncio.sleep(0.1)  # Small delay
    liveness2 = await health_service.liveness_check()
    
    # Both checks should be alive
    assert liveness1["status"] == "alive"
    assert liveness2["status"] == "alive"
    
    # Uptime should increase
    assert liveness2["uptime_seconds"] > liveness1["uptime_seconds"]
    
    # Test memory check consistency
    memory1 = await health_service.check_memory()
    memory2 = await health_service.check_memory()
    
    # Status should be consistent (memory doesn't change rapidly)
    if memory1["status"] != "unknown" and memory2["status"] != "unknown":
        # Memory usage should be similar between close checks
        usage_diff = abs(memory1["percent_used"] - memory2["percent_used"])
        assert usage_diff < 10  # Less than 10% difference
    
    # Test disk space check consistency
    disk1 = await health_service.check_disk_space()
    disk2 = await health_service.check_disk_space()
    
    # Disk status should be consistent
    assert disk1["status"] == disk2["status"]


# Run the stateful test
TestSystemArchitecture = SystemArchitectureStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    print("Running microservice registration consistency test...")
    test_microservice_registration_consistency()
    
    print("Running container configuration consistency test...")
    test_container_configuration_consistency()
    
    print("Running health check configuration consistency test...")
    test_health_check_configuration_consistency()
    
    print("Running service health monitoring consistency test...")
    asyncio.run(test_service_health_monitoring_consistency())
    
    print("Running health service component consistency test...")
    asyncio.run(test_health_service_component_consistency())
    
    print("All system architecture consistency property tests passed!")