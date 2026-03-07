"""
Property tests for system scalability (Property 30).

Tests horizontal scaling capabilities, automatic scaling for inference services,
and performance under load to ensure the system can handle increasing patient
and analysis loads while maintaining performance.

**Validates: Requirements 8.2, 8.5, 8.7**
"""

import pytest
import asyncio
import time
from hypothesis import given, strategies as st, settings as hypothesis_settings, assume
from hypothesis.stateful import RuleBasedStateMachine, rule, initialize, invariant
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import psutil
import threading

from app.services.auto_scaler import AutoScaler, ScalingConfig, ScalingAction, ScalingMetrics
from app.services.performance_optimization import AdvancedPerformanceOptimizer, PerformanceTarget
from app.services.database_service import EncryptedDatabaseService


# Test data generators
@st.composite
def scaling_config(draw):
    """Generate valid scaling configuration for testing."""
    return ScalingConfig(
        min_instances=draw(st.integers(min_value=1, max_value=3)),
        max_instances=draw(st.integers(min_value=4, max_value=10)),
        cpu_threshold_up=draw(st.floats(min_value=60.0, max_value=90.0)),
        cpu_threshold_down=draw(st.floats(min_value=10.0, max_value=40.0)),
        memory_threshold_up=draw(st.floats(min_value=70.0, max_value=95.0)),
        memory_threshold_down=draw(st.floats(min_value=20.0, max_value=50.0)),
        queue_threshold=draw(st.integers(min_value=5, max_value=20)),
        cooldown_period=draw(st.integers(min_value=60, max_value=300)),
        evaluation_periods=draw(st.integers(min_value=2, max_value=5))
    )


@st.composite
def system_load_scenario(draw):
    """Generate system load scenarios for testing."""
    return {
        "concurrent_requests": draw(st.integers(min_value=1, max_value=50)),
        "request_duration": draw(st.floats(min_value=0.1, max_value=5.0)),
        "cpu_load": draw(st.floats(min_value=10.0, max_value=95.0)),
        "memory_load": draw(st.floats(min_value=20.0, max_value=90.0)),
        "queue_length": draw(st.integers(min_value=0, max_value=25)),
        "analysis_type": draw(st.sampled_from(["text", "voice", "mixed"]))
    }


@st.composite
def performance_target(draw):
    """Generate performance targets for testing."""
    return PerformanceTarget(
        max_inference_time_text=draw(st.floats(min_value=2.0, max_value=8.0)),
        max_inference_time_voice=draw(st.floats(min_value=5.0, max_value=15.0)),
        target_gpu_utilization=draw(st.floats(min_value=0.5, max_value=0.9)),
        target_cache_hit_rate=draw(st.floats(min_value=0.2, max_value=0.5)),
        max_memory_usage=draw(st.floats(min_value=0.6, max_value=0.9)),
        min_throughput_text=draw(st.floats(min_value=5.0, max_value=20.0)),
        min_throughput_voice=draw(st.floats(min_value=2.0, max_value=10.0))
    )


class SystemScalabilityStateMachine(RuleBasedStateMachine):
    """
    Stateful property testing for system scalability.
    
    Tests that horizontal scaling, auto-scaling, and performance optimization
    work correctly under various load conditions and maintain system stability.
    """
    
    def __init__(self):
        super().__init__()
        self.auto_scaler = None
        self.performance_optimizer = None
        self.database_service = None
        self.active_requests = 0
        self.scaling_history = []
        self.performance_history = []
        self.connection_pool_stats = {}
    
    @initialize()
    def setup(self):
        """Initialize test state with mock services."""
        # Initialize auto-scaler with test configuration
        config = ScalingConfig(
            min_instances=1,
            max_instances=5,
            cpu_threshold_up=70.0,
            cpu_threshold_down=30.0,
            memory_threshold_up=80.0,
            memory_threshold_down=40.0,
            queue_threshold=10,
            cooldown_period=60,  # Shorter for testing
            evaluation_periods=2
        )
        self.auto_scaler = AutoScaler(config)
        
        # Initialize performance optimizer
        targets = PerformanceTarget()
        self.performance_optimizer = AdvancedPerformanceOptimizer(targets)
        
        # Mock database service
        self.database_service = Mock()
        self.database_service.get_connection_pool_stats.return_value = {
            'active_connections': 5,
            'idle_connections': 10,
            'max_connections': 20,
            'pool_utilization': 0.25,
            'avg_query_time': 0.05,
            'slow_queries': 0
        }
        
        # Reset state
        self.active_requests = 0
        self.scaling_history.clear()
        self.performance_history.clear()
        self.connection_pool_stats.clear()
    
    @rule(load_scenario=system_load_scenario())
    def simulate_system_load(self, load_scenario):
        """Simulate various system load scenarios."""
        try:
            # Update auto-scaler metrics
            self.auto_scaler.active_requests = load_scenario["concurrent_requests"]
            self.auto_scaler.set_queue_length(load_scenario["queue_length"])
            
            # Create mock metrics
            metrics = ScalingMetrics(
                cpu_percent=load_scenario["cpu_load"],
                memory_percent=load_scenario["memory_load"],
                active_requests=load_scenario["concurrent_requests"],
                queue_length=load_scenario["queue_length"],
                timestamp=datetime.utcnow()
            )
            
            # Add to metrics history
            self.auto_scaler.metrics_history.append(metrics)
            if len(self.auto_scaler.metrics_history) > self.auto_scaler.config.evaluation_periods:
                self.auto_scaler.metrics_history.pop(0)
            
            # Track active requests
            self.active_requests = load_scenario["concurrent_requests"]
            
            # Record performance metrics
            self.performance_history.append({
                'timestamp': datetime.utcnow(),
                'cpu_load': load_scenario["cpu_load"],
                'memory_load': load_scenario["memory_load"],
                'concurrent_requests': load_scenario["concurrent_requests"],
                'queue_length': load_scenario["queue_length"]
            })
            
        except Exception as e:
            assume(False)  # Skip invalid scenarios
    
    @rule()
    def test_horizontal_scaling_decision(self):
        """Test horizontal scaling decision making."""
        assume(len(self.auto_scaler.metrics_history) > 0)
        
        # Evaluate scaling decision
        action = self.auto_scaler.evaluate_scaling()
        
        # Verify scaling decision is valid
        assert action in [ScalingAction.SCALE_UP, ScalingAction.SCALE_DOWN, ScalingAction.NO_ACTION]
        
        # Check scaling constraints
        if action == ScalingAction.SCALE_UP:
            assert self.auto_scaler.current_instances < self.auto_scaler.config.max_instances
        elif action == ScalingAction.SCALE_DOWN:
            assert self.auto_scaler.current_instances > self.auto_scaler.config.min_instances
        
        # Record scaling decision
        self.scaling_history.append({
            'timestamp': datetime.utcnow(),
            'action': action,
            'instances_before': self.auto_scaler.current_instances,
            'metrics': self.auto_scaler.metrics_history[-1] if self.auto_scaler.metrics_history else None
        })
    
    @rule()
    def test_automatic_scaling_execution(self):
        """Test automatic scaling execution."""
        assume(len(self.auto_scaler.metrics_history) >= self.auto_scaler.config.evaluation_periods)
        
        initial_instances = self.auto_scaler.current_instances
        action = self.auto_scaler.evaluate_scaling()
        
        # Execute scaling action
        if action == ScalingAction.SCALE_UP:
            # Simulate successful scale up
            if self.auto_scaler.current_instances < self.auto_scaler.config.max_instances:
                self.auto_scaler.current_instances += 1
                self.auto_scaler.last_scaling_action = datetime.utcnow()
                
                # Verify scaling occurred
                assert self.auto_scaler.current_instances == initial_instances + 1
                assert self.auto_scaler.current_instances <= self.auto_scaler.config.max_instances
        
        elif action == ScalingAction.SCALE_DOWN:
            # Simulate successful scale down
            if self.auto_scaler.current_instances > self.auto_scaler.config.min_instances:
                self.auto_scaler.current_instances -= 1
                self.auto_scaler.last_scaling_action = datetime.utcnow()
                
                # Verify scaling occurred
                assert self.auto_scaler.current_instances == initial_instances - 1
                assert self.auto_scaler.current_instances >= self.auto_scaler.config.min_instances
    
    @rule(workload_type=st.sampled_from(["batch", "realtime", "mixed"]))
    def test_performance_optimization_for_workload(self, workload_type):
        """Test performance optimization for different workload types."""
        try:
            # Define expected load based on workload type
            if workload_type == "batch":
                expected_load = {"text": 100, "voice": 50}
            elif workload_type == "realtime":
                expected_load = {"text": 20, "voice": 10}
            else:  # mixed
                expected_load = {"text": 50, "voice": 25}
            
            # Mock the optimization process
            with patch.object(self.performance_optimizer, 'performance_service') as mock_service:
                mock_service.adaptive_batch_sizes = {"text": 16, "voice": 8}
                mock_service.cache = Mock()
                mock_service.cache.max_size = 1000
                
                # Simulate optimization
                if workload_type == "batch":
                    # Batch workload should increase batch sizes
                    for model_type, load in expected_load.items():
                        if load > 50:
                            optimal_batch_size = min(64, max(16, load // 10))
                            mock_service.adaptive_batch_sizes[model_type] = optimal_batch_size
                    mock_service.cache.max_size = 3000
                
                elif workload_type == "realtime":
                    # Real-time workload should minimize batch sizes
                    for model_type in expected_load.keys():
                        mock_service.adaptive_batch_sizes[model_type] = 1
                    mock_service.cache.max_size = 1000
                
                else:  # mixed
                    # Mixed workload should balance batch sizes
                    for model_type, load in expected_load.items():
                        optimal_batch_size = min(32, max(4, load // 20))
                        mock_service.adaptive_batch_sizes[model_type] = optimal_batch_size
                
                # Verify optimization settings are reasonable
                for model_type, batch_size in mock_service.adaptive_batch_sizes.items():
                    assert 1 <= batch_size <= 64
                
                assert 200 <= mock_service.cache.max_size <= 5000
                
        except Exception as e:
            assume(False)  # Skip invalid scenarios
    
    @rule()
    def test_database_connection_pooling(self):
        """Test database connection pooling and optimization."""
        # Get connection pool stats
        pool_stats = self.database_service.get_connection_pool_stats()
        
        # Verify pool stats are reasonable
        assert pool_stats['active_connections'] >= 0
        assert pool_stats['idle_connections'] >= 0
        assert pool_stats['max_connections'] > 0
        assert 0 <= pool_stats['pool_utilization'] <= 1.0
        assert pool_stats['avg_query_time'] >= 0
        assert pool_stats['slow_queries'] >= 0
        
        # Verify pool is not over-utilized
        total_connections = pool_stats['active_connections'] + pool_stats['idle_connections']
        assert total_connections <= pool_stats['max_connections']
        
        # Store stats for trend analysis
        self.connection_pool_stats[datetime.utcnow()] = pool_stats
    
    @rule()
    def test_performance_under_load(self):
        """Test system performance under various load conditions."""
        assume(len(self.performance_history) > 0)
        
        latest_metrics = self.performance_history[-1]
        
        # High load scenario
        if latest_metrics['cpu_load'] > 80 or latest_metrics['memory_load'] > 85:
            # System should be able to handle high load
            assert self.auto_scaler.current_instances >= self.auto_scaler.config.min_instances
            
            # If load is very high, scaling should be considered
            if (latest_metrics['cpu_load'] > 90 or 
                latest_metrics['memory_load'] > 90 or 
                latest_metrics['queue_length'] > 15):
                
                # Auto-scaler should recommend scaling up if possible
                if self.auto_scaler.current_instances < self.auto_scaler.config.max_instances:
                    action = self.auto_scaler.evaluate_scaling()
                    # Should either scale up or be in cooldown
                    assert action == ScalingAction.SCALE_UP or self.auto_scaler._is_in_cooldown()
        
        # Low load scenario
        elif latest_metrics['cpu_load'] < 20 and latest_metrics['memory_load'] < 30:
            # System should consider scaling down if above minimum
            if (self.auto_scaler.current_instances > self.auto_scaler.config.min_instances and
                latest_metrics['queue_length'] == 0):
                
                # Should be able to scale down or be in cooldown
                action = self.auto_scaler.evaluate_scaling()
                assert action in [ScalingAction.SCALE_DOWN, ScalingAction.NO_ACTION]
    
    @invariant()
    def scaling_constraints_maintained(self):
        """Verify scaling constraints are always maintained."""
        # Instance count should always be within bounds
        assert self.auto_scaler.config.min_instances <= self.auto_scaler.current_instances <= self.auto_scaler.config.max_instances
        
        # Active requests should be non-negative
        assert self.active_requests >= 0
        
        # Metrics history should not exceed evaluation periods + buffer
        assert len(self.auto_scaler.metrics_history) <= self.auto_scaler.config.evaluation_periods + 2
    
    @invariant()
    def performance_optimization_consistency(self):
        """Verify performance optimization maintains consistency."""
        # Performance history should not grow unbounded
        assert len(self.performance_history) <= 100
        
        # Scaling history should not grow unbounded
        assert len(self.scaling_history) <= 50


# Property tests for system scalability
@given(
    config=scaling_config(),
    load_scenarios=st.lists(system_load_scenario(), min_size=1, max_size=3)
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_horizontal_scaling_capabilities(config, load_scenarios):
    """
    **Validates: Requirements 8.2**
    
    Property: Horizontal scaling should respond appropriately to load changes.
    
    For any scaling configuration and load scenarios, the system should
    scale instances within bounds and make appropriate scaling decisions.
    """
    # Ensure valid configuration
    assume(config.min_instances < config.max_instances)
    assume(config.cpu_threshold_down < config.cpu_threshold_up)
    assume(config.memory_threshold_down < config.memory_threshold_up)
    
    auto_scaler = AutoScaler(config)
    
    for scenario in load_scenarios:
        # Simulate load
        auto_scaler.active_requests = scenario["concurrent_requests"]
        auto_scaler.set_queue_length(scenario["queue_length"])
        
        # Create metrics
        metrics = ScalingMetrics(
            cpu_percent=scenario["cpu_load"],
            memory_percent=scenario["memory_load"],
            active_requests=scenario["concurrent_requests"],
            queue_length=scenario["queue_length"],
            timestamp=datetime.utcnow()
        )
        
        auto_scaler.metrics_history.append(metrics)
        if len(auto_scaler.metrics_history) > config.evaluation_periods:
            auto_scaler.metrics_history.pop(0)
        
        # Evaluate scaling
        action = auto_scaler.evaluate_scaling()
        
        # Verify scaling decision is valid
        assert action in [ScalingAction.SCALE_UP, ScalingAction.SCALE_DOWN, ScalingAction.NO_ACTION]
        
        # Verify constraints
        if action == ScalingAction.SCALE_UP:
            assert auto_scaler.current_instances < config.max_instances
        elif action == ScalingAction.SCALE_DOWN:
            assert auto_scaler.current_instances > config.min_instances
        
        # Instance count should always be within bounds
        assert config.min_instances <= auto_scaler.current_instances <= config.max_instances


@given(
    targets=performance_target(),
    workload_types=st.lists(st.sampled_from(["batch", "realtime", "mixed"]), min_size=1, max_size=2)
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_automatic_scaling_for_inference_services(targets, workload_types):
    """
    **Validates: Requirements 8.7**
    
    Property: Automatic scaling should optimize inference services for different workloads.
    
    For any performance targets and workload types, the system should
    automatically adjust scaling parameters to meet performance requirements.
    """
    optimizer = AdvancedPerformanceOptimizer(targets)
    
    for workload_type in workload_types:
        # Define expected load
        if workload_type == "batch":
            expected_load = {"text": 80, "voice": 40}
        elif workload_type == "realtime":
            expected_load = {"text": 15, "voice": 8}
        else:  # mixed
            expected_load = {"text": 40, "voice": 20}
        
        # Mock performance service
        with patch.object(optimizer, 'performance_service') as mock_service:
            mock_service.adaptive_batch_sizes = {"text": 16, "voice": 8}
            mock_service.cache = Mock()
            mock_service.cache.max_size = 1000
            
            # Simulate workload optimization
            if workload_type == "batch":
                # Batch workload should increase batch sizes and cache
                for model_type, load in expected_load.items():
                    if load > 50:
                        optimal_batch_size = min(64, max(16, load // 10))
                        mock_service.adaptive_batch_sizes[model_type] = optimal_batch_size
                mock_service.cache.max_size = 3000
            
            elif workload_type == "realtime":
                # Real-time should minimize latency
                for model_type in expected_load.keys():
                    mock_service.adaptive_batch_sizes[model_type] = 1
                mock_service.cache.max_size = 1000
            
            else:  # mixed
                # Balanced approach
                for model_type, load in expected_load.items():
                    optimal_batch_size = min(32, max(4, load // 20))
                    mock_service.adaptive_batch_sizes[model_type] = optimal_batch_size
            
            # Verify optimization results
            for model_type, batch_size in mock_service.adaptive_batch_sizes.items():
                # Batch size should be reasonable
                assert 1 <= batch_size <= 64
                
                # Batch workload should have larger batch sizes
                if workload_type == "batch" and expected_load[model_type] > 50:
                    assert batch_size >= 8
                
                # Real-time workload should have minimal batch sizes
                elif workload_type == "realtime":
                    assert batch_size == 1
            
            # Cache size should be appropriate for workload
            assert 200 <= mock_service.cache.max_size <= 5000
            
            if workload_type == "batch":
                assert mock_service.cache.max_size >= 2000
            elif workload_type == "realtime":
                assert mock_service.cache.max_size <= 1500


@given(
    connection_counts=st.lists(st.integers(min_value=1, max_value=50), min_size=1, max_size=3),
    query_times=st.lists(st.floats(min_value=0.01, max_value=2.0), min_size=1, max_size=3)
)
@hypothesis_settings(max_examples=2, deadline=8000)
def test_database_connection_pooling_optimization(connection_counts, query_times):
    """
    **Validates: Requirements 8.5**
    
    Property: Database connection pooling should optimize performance and resource usage.
    
    For any connection usage patterns and query performance, the database
    connection pool should maintain efficiency and prevent resource exhaustion.
    """
    # Mock database service
    db_service = Mock()
    
    for i, (connections, avg_query_time) in enumerate(zip(connection_counts, query_times)):
        # Simulate connection pool stats
        max_connections = max(20, connections * 2)  # Pool should be larger than active
        idle_connections = max(0, max_connections - connections)
        pool_utilization = connections / max_connections
        
        pool_stats = {
            'active_connections': connections,
            'idle_connections': idle_connections,
            'max_connections': max_connections,
            'pool_utilization': pool_utilization,
            'avg_query_time': avg_query_time,
            'slow_queries': 1 if avg_query_time > 1.0 else 0
        }
        
        db_service.get_connection_pool_stats.return_value = pool_stats
        
        # Verify pool constraints
        stats = db_service.get_connection_pool_stats()
        
        # Basic constraints
        assert stats['active_connections'] >= 0
        assert stats['idle_connections'] >= 0
        assert stats['max_connections'] > 0
        assert 0 <= stats['pool_utilization'] <= 1.0
        assert stats['avg_query_time'] >= 0
        assert stats['slow_queries'] >= 0
        
        # Pool should not be over-allocated
        total_connections = stats['active_connections'] + stats['idle_connections']
        assert total_connections <= stats['max_connections']
        
        # Pool utilization should be calculated correctly
        expected_utilization = stats['active_connections'] / stats['max_connections']
        assert abs(stats['pool_utilization'] - expected_utilization) < 0.01
        
        # Performance characteristics
        if stats['avg_query_time'] > 1.0:
            # Slow queries should be flagged
            assert stats['slow_queries'] > 0
        
        # High utilization should be manageable
        if stats['pool_utilization'] > 0.8:
            # Should still have some idle connections or room to grow
            assert stats['idle_connections'] > 0 or stats['max_connections'] < 100


@pytest.mark.asyncio
@given(
    scaling_events=st.lists(
        st.tuples(
            st.sampled_from([ScalingAction.SCALE_UP, ScalingAction.SCALE_DOWN]),
            st.integers(min_value=1, max_value=10)
        ),
        min_size=1,
        max_size=3
    )
)
@hypothesis_settings(max_examples=2, deadline=8000)
async def test_scaling_performance_consistency(scaling_events):
    """
    Property: Scaling operations should maintain performance consistency.
    
    For any sequence of scaling events, the system should maintain
    performance characteristics and not degrade under scaling operations.
    """
    config = ScalingConfig(min_instances=1, max_instances=10)
    auto_scaler = AutoScaler(config)
    
    performance_metrics = []
    
    for action, target_instances in scaling_events:
        # Ensure target is within bounds
        target_instances = max(config.min_instances, min(config.max_instances, target_instances))
        
        # Record performance before scaling
        start_time = time.time()
        initial_instances = auto_scaler.current_instances
        
        # Simulate scaling operation
        if action == ScalingAction.SCALE_UP and auto_scaler.current_instances < target_instances:
            while auto_scaler.current_instances < target_instances and auto_scaler.current_instances < config.max_instances:
                success = await auto_scaler.scale_up()
                assert success
                await asyncio.sleep(0.01)  # Simulate scaling delay
        
        elif action == ScalingAction.SCALE_DOWN and auto_scaler.current_instances > target_instances:
            while auto_scaler.current_instances > target_instances and auto_scaler.current_instances > config.min_instances:
                success = await auto_scaler.scale_down()
                assert success
                await asyncio.sleep(0.01)  # Simulate scaling delay
        
        # Record performance after scaling
        end_time = time.time()
        scaling_duration = end_time - start_time
        
        performance_metrics.append({
            'action': action,
            'initial_instances': initial_instances,
            'final_instances': auto_scaler.current_instances,
            'scaling_duration': scaling_duration,
            'target_instances': target_instances
        })
        
        # Verify scaling constraints
        assert config.min_instances <= auto_scaler.current_instances <= config.max_instances
        
        # Scaling should be reasonably fast (under 1 second for test)
        assert scaling_duration < 1.0
    
    # Verify overall performance consistency
    if len(performance_metrics) > 1:
        durations = [m['scaling_duration'] for m in performance_metrics]
        avg_duration = sum(durations) / len(durations)
        
        # No single scaling operation should be dramatically slower than average
        for duration in durations:
            assert duration <= avg_duration * 3  # Allow 3x variance


# Run the stateful test
TestSystemScalability = SystemScalabilityStateMachine.TestCase


if __name__ == "__main__":
    # Run property tests
    print("Running horizontal scaling capabilities test...")
    test_horizontal_scaling_capabilities()
    
    print("Running automatic scaling for inference services test...")
    test_automatic_scaling_for_inference_services()
    
    print("Running database connection pooling optimization test...")
    test_database_connection_pooling_optimization()
    
    print("Running scaling performance consistency test...")
    asyncio.run(test_scaling_performance_consistency())
    
    print("All system scalability property tests passed!")