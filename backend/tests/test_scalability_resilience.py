"""
Tests for Scalability and Resilience Features

Tests auto-scaling, circuit breakers, graceful degradation, and deployment management.
"""

import pytest
import asyncio
from datetime import datetime

from app.services.auto_scaler import AutoScaler, ScalingConfig, ScalingAction
from app.services.circuit_breaker import CircuitBreaker, CircuitState, CircuitBreakerRegistry
from app.services.graceful_degradation import GracefulDegradationService, ServiceMode
from app.services.deployment_manager import DeploymentManager


class TestAutoScaler:
    """Test auto-scaling functionality."""
    
    def test_auto_scaler_initialization(self):
        """Test auto-scaler initializes with correct configuration."""
        config = ScalingConfig(
            min_instances=2,
            max_instances=5,
            cpu_threshold_up=80.0,
            cpu_threshold_down=20.0
        )
        
        scaler = AutoScaler(config)
        
        assert scaler.current_instances == config.min_instances
        assert scaler.config.max_instances == 5
        assert scaler.active_requests == 0
    
    def test_collect_metrics(self):
        """Test metrics collection."""
        scaler = AutoScaler()
        
        metrics = scaler.collect_metrics()
        
        assert metrics.cpu_percent >= 0
        assert metrics.memory_percent >= 0
        assert metrics.active_requests == 0
        assert metrics.queue_length == 0
    
    @pytest.mark.asyncio
    async def test_scale_up(self):
        """Test scaling up."""
        config = ScalingConfig(min_instances=1, max_instances=5)
        scaler = AutoScaler(config)
        
        initial_instances = scaler.current_instances
        success = await scaler.scale_up()
        
        assert success
        assert scaler.current_instances == initial_instances + 1
    
    @pytest.mark.asyncio
    async def test_scale_down(self):
        """Test scaling down."""
        config = ScalingConfig(min_instances=1, max_instances=5)
        scaler = AutoScaler(config)
        
        # Scale up first
        await scaler.scale_up()
        await scaler.scale_up()
        
        initial_instances = scaler.current_instances
        success = await scaler.scale_down()
        
        assert success
        assert scaler.current_instances == initial_instances - 1
    
    @pytest.mark.asyncio
    async def test_cannot_scale_below_minimum(self):
        """Test cannot scale below minimum instances."""
        config = ScalingConfig(min_instances=2, max_instances=5)
        scaler = AutoScaler(config)
        
        success = await scaler.scale_down()
        
        assert not success
        assert scaler.current_instances == config.min_instances
    
    @pytest.mark.asyncio
    async def test_cannot_scale_above_maximum(self):
        """Test cannot scale above maximum instances."""
        config = ScalingConfig(min_instances=1, max_instances=2)
        scaler = AutoScaler(config)
        
        await scaler.scale_up()
        success = await scaler.scale_up()
        
        assert not success
        assert scaler.current_instances == config.max_instances
    
    def test_request_tracking(self):
        """Test request tracking for auto-scaling."""
        scaler = AutoScaler()
        
        scaler.increment_active_requests()
        assert scaler.active_requests == 1
        
        scaler.increment_active_requests()
        assert scaler.active_requests == 2
        
        scaler.decrement_active_requests()
        assert scaler.active_requests == 1
    
    def test_queue_length_tracking(self):
        """Test queue length tracking."""
        scaler = AutoScaler()
        
        scaler.set_queue_length(10)
        assert scaler.queue_length == 10
        
        scaler.set_queue_length(0)
        assert scaler.queue_length == 0


class TestCircuitBreaker:
    """Test circuit breaker functionality."""
    
    def test_circuit_breaker_initialization(self):
        """Test circuit breaker initializes correctly."""
        breaker = CircuitBreaker(
            name="test_service",
            failure_threshold=3,
            recovery_timeout=30
        )
        
        assert breaker.name == "test_service"
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0
    
    @pytest.mark.asyncio
    async def test_successful_call(self):
        """Test successful function call through circuit breaker."""
        breaker = CircuitBreaker("test")
        
        async def success_func():
            return "success"
        
        result = await breaker.call(success_func)
        
        assert result == "success"
        assert breaker.state == CircuitState.CLOSED
        assert breaker.failure_count == 0
    
    @pytest.mark.asyncio
    async def test_circuit_opens_after_failures(self):
        """Test circuit opens after threshold failures."""
        breaker = CircuitBreaker("test", failure_threshold=3)
        
        async def failing_func():
            raise Exception("Service failed")
        
        # Trigger failures
        for _ in range(3):
            try:
                await breaker.call(failing_func)
            except Exception:
                pass
        
        assert breaker.state == CircuitState.OPEN
        assert breaker.failure_count == 3
    
    @pytest.mark.asyncio
    async def test_open_circuit_rejects_calls(self):
        """Test open circuit rejects calls immediately."""
        breaker = CircuitBreaker("test", failure_threshold=2)
        
        async def failing_func():
            raise Exception("Service failed")
        
        # Open the circuit
        for _ in range(2):
            try:
                await breaker.call(failing_func)
            except Exception:
                pass
        
        # Try to call through open circuit
        with pytest.raises(Exception, match="Circuit breaker .* is OPEN"):
            await breaker.call(failing_func)
    
    @pytest.mark.asyncio
    async def test_fallback_function(self):
        """Test fallback function is called when circuit is open."""
        breaker = CircuitBreaker("test", failure_threshold=2)
        
        async def failing_func():
            raise Exception("Service failed")
        
        async def fallback_func():
            return "fallback_result"
        
        # Open the circuit
        for _ in range(2):
            try:
                await breaker.call(failing_func)
            except Exception:
                pass
        
        # Call with fallback
        result = await breaker.call(failing_func, fallback=fallback_func)
        
        assert result == "fallback_result"
    
    def test_circuit_breaker_registry(self):
        """Test circuit breaker registry."""
        registry = CircuitBreakerRegistry()
        
        breaker1 = registry.register("service1", failure_threshold=5)
        breaker2 = registry.register("service2", failure_threshold=3)
        
        assert breaker1.name == "service1"
        assert breaker2.name == "service2"
        assert registry.get("service1") == breaker1
        assert registry.get("service2") == breaker2


class TestGracefulDegradation:
    """Test graceful degradation functionality."""
    
    def test_service_registration(self):
        """Test service registration."""
        service = GracefulDegradationService()
        
        service.register_service("test_service")
        
        assert service.get_service_mode("test_service") == ServiceMode.FULL
    
    def test_set_service_mode(self):
        """Test setting service mode."""
        service = GracefulDegradationService()
        service.register_service("test_service")
        
        service.set_service_mode("test_service", ServiceMode.DEGRADED)
        
        assert service.get_service_mode("test_service") == ServiceMode.DEGRADED
    
    def test_service_availability_check(self):
        """Test service availability checking."""
        service = GracefulDegradationService()
        service.register_service("test_service")
        
        assert service.is_service_available("test_service")
        
        service.set_service_mode("test_service", ServiceMode.UNAVAILABLE)
        
        assert not service.is_service_available("test_service")
    
    @pytest.mark.asyncio
    async def test_execute_with_fallback_success(self):
        """Test successful execution with fallback available."""
        service = GracefulDegradationService()
        service.register_service("test_service")
        
        async def primary_func():
            return "primary_result"
        
        async def fallback_func():
            return "fallback_result"
        
        service.fallback_handlers["test_service"] = fallback_func
        
        result = await service.execute_with_fallback(
            "test_service",
            primary_func
        )
        
        assert result == "primary_result"
    
    @pytest.mark.asyncio
    async def test_execute_with_fallback_on_failure(self):
        """Test fallback is used when primary fails."""
        service = GracefulDegradationService()
        service.register_service("test_service")
        
        async def failing_func():
            raise Exception("Primary failed")
        
        async def fallback_func():
            return "fallback_result"
        
        service.fallback_handlers["test_service"] = fallback_func
        
        result = await service.execute_with_fallback(
            "test_service",
            failing_func
        )
        
        assert result == "fallback_result"
        # Service should be degraded after failure
        assert service.get_service_mode("test_service") == ServiceMode.DEGRADED
    
    def test_system_status(self):
        """Test system status reporting."""
        service = GracefulDegradationService()
        service.register_service("service1")
        service.register_service("service2")
        service.register_service("service3")
        
        service.set_service_mode("service2", ServiceMode.DEGRADED)
        service.set_service_mode("service3", ServiceMode.UNAVAILABLE)
        
        status = service.get_system_status()
        
        assert status["total_services"] == 3
        assert status["full_services"] == 1
        assert status["unavailable_services"] == 1
        assert status["overall_mode"] == ServiceMode.DEGRADED.value


class TestDeploymentManager:
    """Test deployment management functionality."""
    
    def test_deployment_manager_initialization(self):
        """Test deployment manager initializes correctly."""
        manager = DeploymentManager()
        
        assert manager.active_environment == "blue"
        assert manager.get_standby_environment() == "green"
        assert "blue" in manager.deployments
        assert "green" in manager.deployments
    
    @pytest.mark.asyncio
    async def test_deploy_to_standby(self):
        """Test deploying to standby environment."""
        manager = DeploymentManager()
        
        success = await manager.deploy_to_standby("1.1.0")
        
        assert success
        standby = manager.get_standby_environment()
        assert manager.deployments[standby].version == "1.1.0"
        assert manager.deployments[standby].health_status == "healthy"
    
    @pytest.mark.asyncio
    async def test_switch_traffic(self):
        """Test switching traffic between environments."""
        manager = DeploymentManager()
        
        # Deploy to standby first
        await manager.deploy_to_standby("1.1.0")
        
        # Switch traffic
        success = await manager.switch_traffic(percentage=100)
        
        assert success
        assert manager.active_environment == "green"
        assert manager.deployments["green"].traffic_percentage == 100
        assert manager.deployments["blue"].traffic_percentage == 0
    
    @pytest.mark.asyncio
    async def test_blue_green_deployment(self):
        """Test complete blue-green deployment."""
        manager = DeploymentManager()
        
        initial_env = manager.active_environment
        
        success = await manager.blue_green_deploy("1.1.0")
        
        assert success
        assert manager.active_environment != initial_env
        new_env = manager.active_environment
        assert manager.deployments[new_env].version == "1.1.0"
        assert manager.deployments[new_env].traffic_percentage == 100
    
    @pytest.mark.asyncio
    async def test_rollback(self):
        """Test deployment rollback."""
        manager = DeploymentManager()
        
        # Deploy new version
        await manager.blue_green_deploy("1.1.0")
        current_env = manager.active_environment
        
        # Rollback
        success = await manager.rollback()
        
        assert success
        assert manager.active_environment != current_env
    
    def test_deployment_status(self):
        """Test getting deployment status."""
        manager = DeploymentManager()
        
        status = manager.get_deployment_status()
        
        assert "active_environment" in status
        assert "environments" in status
        assert "blue" in status["environments"]
        assert "green" in status["environments"]
        assert "deployment_history" in status


@pytest.mark.asyncio
async def test_integration_auto_scaling_with_circuit_breaker():
    """Test integration between auto-scaling and circuit breakers."""
    scaler = AutoScaler(ScalingConfig(min_instances=1, max_instances=3))
    breaker = CircuitBreaker("test_service", failure_threshold=2)
    
    # Simulate high load
    for _ in range(5):
        scaler.increment_active_requests()
    
    # Collect metrics
    metrics = scaler.collect_metrics()
    assert metrics.active_requests == 5
    
    # Simulate service failure
    async def failing_service():
        raise Exception("Service overloaded")
    
    for _ in range(2):
        try:
            await breaker.call(failing_service)
        except Exception:
            pass
    
    # Circuit should be open
    assert breaker.state == CircuitState.OPEN
    
    # Auto-scaler should scale up
    await scaler.scale_up()
    assert scaler.current_instances == 2


@pytest.mark.asyncio
async def test_integration_graceful_degradation_with_deployment():
    """Test integration between graceful degradation and deployment."""
    degradation = GracefulDegradationService()
    deployment = DeploymentManager()
    
    # Register service
    degradation.register_service("api_service")
    
    # Deploy new version
    success = await deployment.deploy_to_standby("2.0.0")
    assert success
    
    # If deployment fails health check, degrade service
    if not success:
        degradation.set_service_mode("api_service", ServiceMode.DEGRADED)
    
    # Check system status
    system_status = degradation.get_system_status()
    deployment_status = deployment.get_deployment_status()
    
    assert "overall_mode" in system_status
    assert "active_environment" in deployment_status


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
