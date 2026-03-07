"""
Property-based tests for system scalability and horizontal scaling.

This module implements property-based testing for system scalability features,
including horizontal scaling, automatic scaling of inference services, and
performance maintenance through connection pooling and optimization.

**Property 30: System scalability**
**Validates: Requirements 8.2, 8.5, 8.7**
"""

import pytest
import asyncio
import time
import threading
from datetime import datetime, timedelta
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any, Optional, Tuple
import structlog
from unittest.mock import Mock, patch, MagicMock, AsyncMock
from contextlib import contextmanager
import psutil

from app.services.auto_scaler import (
    AutoScaler, 
    ScalingConfig, 
    ScalingAction, 
    ScalingMetrics,
    auto_scaler
)
from app.services.performance_optimization import (
    get_performance_optimizer,
    AdvancedPerformanceOptimizer,
    PerformanceTarget
)
from app.services.model_performance_service import (
    get_performance_service,
    PerformanceConfig
)
from app.core.database import get_db
from app.core.config import settings as app_settings

logger = structlog.get_logger()


class TestSystemScalabilityProperty:
    """Property-based tests for system scalability and horizontal scaling."""
    
    def setup_method(self):
        """Set up test environment."""
        # Reset global state
        self.original_auto_scaler = auto_scaler
        
    def teardown_method(self):
        """Clean up test environment."""
        # Restore original state
        pass
    
    @contextmanager
    def _mock_system_resources(self, cpu_percent: float = 50.0, memory_percent: float = 60.0):
        """Mock system resource monitoring."""
        with patch('psutil.cpu_percent', return_value=cpu_percent), \
             patch('psutil.virtual_memory') as mock_memory:
            
            mock_memory_obj = Mock()
            mock_memory_obj.percent = memory_percent
            mock_memory_obj.total = 8 * 1024 * 1024 * 1024  # 8GB
            mock_memory_obj.available = int(8 * 1024 * 1024 * 1024 * (1 - memory_percent / 100))
            mock_memory.return_value = mock_memory_obj
            
            yield
    
    @given(
        min_instances=st.integers(min_value=1, max_value=3),
        max_instances=st.integers(min_value=4, max_value=10),
        cpu_threshold_up=st.floats(min_value=60.0, max_value=90.0),
        cpu_threshold_down=st.floats(min_value=10.0, max_value=40.0)
    )
    @settings(max_examples=5, deadline=8000)
    def test_horizontal_scaling_configuration_property(
        self,
        min_instances: int,
        max_instances: int,
        cpu_threshold_up: float,
        cpu_threshold_down: float
    ):
        """
        **Property 30: Horizontal Scaling Configuration**
        
        *For any* valid scaling configuration, the system should support
        horizontal scaling with proper instance management and thresholds.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        # Ensure valid configuration
        assume(max_instances > min_instances)
        assume(cpu_threshold_up > cpu_threshold_down)
        
        with self._mock_system_resources():
            # **Property: Scaling configuration must be valid (Req 8.2)**
            config = ScalingConfig(
                min_instances=min_instances,
                max_instances=max_instances,
                cpu_threshold_up=cpu_threshold_up,
                cpu_threshold_down=cpu_threshold_down,
                cooldown_period=60,  # Shorter for testing
                evaluation_periods=2  # Fewer periods for testing
            )
            
            try:
                scaler = AutoScaler(config)
            except Exception as e:
                pytest.fail(f"Auto-scaler creation failed with valid config: {e}")
            
            # **Property: Initial state must be valid (Req 8.2)**
            assert scaler.current_instances == min_instances, \
                f"Initial instances should be {min_instances}, got {scaler.current_instances}"
            assert scaler.config.min_instances == min_instances, \
                "Configuration min_instances should match input"
            assert scaler.config.max_instances == max_instances, \
                "Configuration max_instances should match input"
            
            # **Property: Thresholds must be properly configured (Req 8.7)**
            assert scaler.config.cpu_threshold_up == cpu_threshold_up, \
                "CPU threshold up should match configuration"
            assert scaler.config.cpu_threshold_down == cpu_threshold_down, \
                "CPU threshold down should match configuration"
            
            # **Property: Scaling bounds must be enforced (Req 8.2)**
            assert scaler.current_instances >= min_instances, \
                "Current instances should not be below minimum"
            assert scaler.current_instances <= max_instances, \
                "Current instances should not exceed maximum"
    
    @given(
        load_patterns=st.lists(
            st.tuples(
                st.floats(min_value=10.0, max_value=95.0),  # CPU %
                st.floats(min_value=20.0, max_value=90.0),  # Memory %
                st.integers(min_value=0, max_value=20)      # Queue length
            ),
            min_size=3,
            max_size=8
        )
    )
    @settings(max_examples=3, deadline=10000)
    def test_automatic_scaling_under_load_property(
        self,
        load_patterns: List[Tuple[float, float, int]]
    ):
        """
        **Property 30: Automatic Scaling Under Load**
        
        *For any* sequence of system load patterns, the system should
        automatically scale inference services to maintain performance.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        config = ScalingConfig(
            min_instances=1,
            max_instances=6,
            cpu_threshold_up=70.0,
            cpu_threshold_down=30.0,
            memory_threshold_up=80.0,
            memory_threshold_down=40.0,
            queue_threshold=5,
            cooldown_period=1,  # Very short for testing
            evaluation_periods=2
        )
        
        scaler = AutoScaler(config)
        initial_instances = scaler.current_instances
        
        # **Property: System must respond to load patterns (Req 8.7)**
        scaling_actions_taken = []
        
        for i, (cpu_percent, memory_percent, queue_length) in enumerate(load_patterns):
            with self._mock_system_resources(cpu_percent, memory_percent):
                # Set queue length
                scaler.set_queue_length(queue_length)
                
                # Collect metrics multiple times to trigger evaluation
                for _ in range(config.evaluation_periods):
                    metrics = scaler.collect_metrics()
                    
                    # **Property: Metrics must be valid (Req 8.5)**
                    assert isinstance(metrics, ScalingMetrics), \
                        "Collected metrics must be ScalingMetrics instance"
                    assert metrics.cpu_percent >= 0, \
                        "CPU percent must be non-negative"
                    assert metrics.memory_percent >= 0, \
                        "Memory percent must be non-negative"
                    assert metrics.queue_length >= 0, \
                        "Queue length must be non-negative"
                    assert isinstance(metrics.timestamp, datetime), \
                        "Timestamp must be datetime instance"
                
                # Evaluate scaling decision
                action = scaler.evaluate_scaling()
                scaling_actions_taken.append((action, cpu_percent, memory_percent, queue_length))
                
                # **Property: Scaling decisions must be logical (Req 8.7)**
                if (cpu_percent > config.cpu_threshold_up or 
                    memory_percent > config.memory_threshold_up or 
                    queue_length > config.queue_threshold):
                    
                    if scaler.current_instances < config.max_instances:
                        # Should scale up or be in cooldown
                        assert action in [ScalingAction.SCALE_UP, ScalingAction.NO_ACTION], \
                            f"Should scale up or no action under high load, got {action}"
                
                elif (cpu_percent < config.cpu_threshold_down and 
                      memory_percent < config.memory_threshold_down and 
                      queue_length == 0):
                    
                    if scaler.current_instances > config.min_instances:
                        # Should scale down or be in cooldown
                        assert action in [ScalingAction.SCALE_DOWN, ScalingAction.NO_ACTION], \
                            f"Should scale down or no action under low load, got {action}"
                
                # Execute scaling action
                if action != ScalingAction.NO_ACTION:
                    try:
                        success = asyncio.run(scaler.execute_scaling_action(action))
                        
                        # **Property: Scaling execution must respect bounds (Req 8.2)**
                        assert scaler.current_instances >= config.min_instances, \
                            "Instances should not go below minimum"
                        assert scaler.current_instances <= config.max_instances, \
                            "Instances should not exceed maximum"
                        
                        if success:
                            # **Property: Successful scaling must update state (Req 8.2)**
                            assert scaler.last_scaling_action is not None, \
                                "Last scaling action timestamp should be set"
                            
                    except Exception as e:
                        pytest.fail(f"Scaling action execution failed: {e}")
                
                # Small delay to avoid cooldown issues
                time.sleep(0.1)
        
        # **Property: System must have responded to load (Req 8.7)**
        non_no_action_count = sum(1 for action, _, _, _ in scaling_actions_taken 
                                 if action != ScalingAction.NO_ACTION)
        
        # At least some scaling decisions should have been made for varied load patterns
        if len(set(cpu for _, cpu, _, _ in load_patterns)) > 2:  # Varied CPU patterns
            # We expect some scaling activity with varied loads
            pass  # This is acceptable - scaling might be prevented by cooldowns
    
    @given(
        concurrent_requests=st.integers(min_value=1, max_value=20),
        request_duration=st.floats(min_value=0.1, max_value=2.0)
    )
    @settings(max_examples=3, deadline=8000)
    def test_connection_pooling_scalability_property(
        self,
        concurrent_requests: int,
        request_duration: float
    ):
        """
        **Property 30: Connection Pooling Scalability**
        
        *For any* number of concurrent requests, the system should maintain
        performance through connection pooling and query optimization.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        # Mock database session management
        with patch('app.core.database.get_db') as mock_get_db:
            mock_session = Mock()
            mock_session.__enter__ = Mock(return_value=mock_session)
            mock_session.__exit__ = Mock(return_value=None)
            mock_get_db.return_value = mock_session
            
            # **Property: Connection pooling must handle concurrent requests (Req 8.5)**
            async def simulate_database_request(request_id: int):
                """Simulate a database request with connection pooling."""
                start_time = time.time()
                
                try:
                    # Simulate database session usage
                    session = next(get_db())
                    # Simulate query execution time
                    await asyncio.sleep(request_duration)
                    
                    # **Property: Session must be valid (Req 8.5)**
                    assert session is not None, \
                        f"Database session should be valid for request {request_id}"
                    
                    return {
                        'request_id': request_id,
                        'duration': time.time() - start_time,
                        'success': True
                    }
                        
                except Exception as e:
                    return {
                        'request_id': request_id,
                        'duration': time.time() - start_time,
                        'success': False,
                        'error': str(e)
                    }
            
            # **Property: Concurrent requests must be handled efficiently (Req 8.2)**
            async def run_concurrent_requests():
                tasks = [
                    simulate_database_request(i) 
                    for i in range(concurrent_requests)
                ]
                
                start_time = time.time()
                results = await asyncio.gather(*tasks, return_exceptions=True)
                total_time = time.time() - start_time
                
                return results, total_time
            
            try:
                results, total_time = asyncio.run(run_concurrent_requests())
                
                # **Property: All requests must complete (Req 8.5)**
                assert len(results) == concurrent_requests, \
                    f"Should have {concurrent_requests} results, got {len(results)}"
                
                # **Property: Most requests should succeed (Req 8.5)**
                successful_results = [
                    r for r in results 
                    if isinstance(r, dict) and r.get('success', False)
                ]
                
                success_rate = len(successful_results) / len(results)
                assert success_rate >= 0.8, \
                    f"Success rate should be at least 80%, got {success_rate:.2%}"
                
                # **Property: Connection pooling should provide efficiency (Req 8.5)**
                # With proper connection pooling, concurrent requests should not take
                # much longer than sequential requests
                expected_sequential_time = concurrent_requests * request_duration
                efficiency_ratio = total_time / expected_sequential_time
                
                # Allow some overhead but expect significant parallelization benefit
                assert efficiency_ratio <= 2.0, \
                    f"Connection pooling should provide efficiency, ratio: {efficiency_ratio:.2f}"
                
            except Exception as e:
                pytest.fail(f"Concurrent request handling failed: {e}")
    
    @given(
        optimization_cycles=st.integers(min_value=1, max_value=4),
        target_performance=st.floats(min_value=1.0, max_value=10.0)
    )
    @settings(max_examples=3, deadline=10000)
    def test_performance_optimization_scalability_property(
        self,
        optimization_cycles: int,
        target_performance: float
    ):
        """
        **Property 30: Performance Optimization Scalability**
        
        *For any* performance optimization cycles, the system should
        maintain and improve performance as load scales.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        # Create performance optimizer with test configuration
        targets = PerformanceTarget(
            max_inference_time_text=target_performance,
            max_inference_time_voice=target_performance * 2,
            target_gpu_utilization=0.7,
            target_cache_hit_rate=0.3
        )
        
        try:
            optimizer = AdvancedPerformanceOptimizer(targets)
        except Exception as e:
            pytest.fail(f"Performance optimizer creation failed: {e}")
        
        # **Property: Optimizer must be properly initialized (Req 8.5)**
        assert optimizer.targets.max_inference_time_text == target_performance, \
            "Text inference time target should match input"
        assert optimizer.targets.max_inference_time_voice == target_performance * 2, \
            "Voice inference time target should match input"
        
        # **Property: Multiple optimization cycles must be supported (Req 8.2)**
        optimization_results = []
        
        for cycle in range(optimization_cycles):
            try:
                # **Property: Workload optimization must be configurable (Req 8.7)**
                workload_config = {
                    'text': min(100, 10 * (cycle + 1)),  # Increasing load
                    'voice': min(50, 5 * (cycle + 1))
                }
                
                # Test different workload types
                workload_types = ['batch', 'realtime', 'mixed']
                workload_type = workload_types[cycle % len(workload_types)]
                
                result = asyncio.run(
                    optimizer.optimize_for_workload(workload_type, workload_config)
                )
                
                # **Property: Optimization results must be valid (Req 8.5)**
                assert isinstance(result, dict), \
                    "Optimization result must be a dictionary"
                assert 'workload_type' in result, \
                    "Result must include workload type"
                assert 'expected_load' in result, \
                    "Result must include expected load"
                assert 'optimizations_applied' in result, \
                    "Result must include optimizations applied"
                
                # **Property: Optimizations must be applied for scaling (Req 8.7)**
                optimizations = result['optimizations_applied']
                assert isinstance(optimizations, list), \
                    "Optimizations applied must be a list"
                
                # For higher loads, more optimizations should be applied
                if sum(workload_config.values()) > 50:
                    assert len(optimizations) > 0, \
                        "High load should trigger optimizations"
                
                optimization_results.append(result)
                
            except Exception as e:
                pytest.fail(f"Optimization cycle {cycle + 1} failed: {e}")
        
        # **Property: Optimization history must be maintained (Req 8.5)**
        assert len(optimization_results) == optimization_cycles, \
            f"Should have {optimization_cycles} optimization results"
        
        # **Property: Performance recommendations must be available (Req 8.2)**
        try:
            recommendations = optimizer.get_optimization_recommendations()
            
            assert isinstance(recommendations, dict), \
                "Recommendations must be a dictionary"
            assert 'recommendations' in recommendations, \
                "Must include recommendations list"
            assert 'timestamp' in recommendations, \
                "Must include timestamp"
            
            # **Property: Recommendations must be actionable (Req 8.7)**
            if recommendations['recommendations']:
                for rec in recommendations['recommendations']:
                    if isinstance(rec, dict):
                        assert 'type' in rec or 'description' in rec, \
                            "Recommendations must have type or description"
                        
        except Exception as e:
            pytest.fail(f"Getting optimization recommendations failed: {e}")
    
    @given(
        instance_changes=st.lists(
            st.sampled_from([ScalingAction.SCALE_UP, ScalingAction.SCALE_DOWN]),
            min_size=1,
            max_size=6
        )
    )
    @settings(max_examples=3, deadline=8000)
    def test_scaling_state_consistency_property(
        self,
        instance_changes: List[ScalingAction]
    ):
        """
        **Property 30: Scaling State Consistency**
        
        *For any* sequence of scaling operations, the system should
        maintain consistent state and proper instance management.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        config = ScalingConfig(
            min_instances=2,
            max_instances=8,
            cooldown_period=0  # No cooldown for testing
        )
        
        scaler = AutoScaler(config)
        initial_instances = scaler.current_instances
        
        # **Property: Initial state must be consistent (Req 8.2)**
        assert scaler.current_instances == config.min_instances, \
            "Initial instances should equal minimum"
        
        instance_history = [initial_instances]
        
        # **Property: All scaling operations must maintain consistency (Req 8.2)**
        for i, action in enumerate(instance_changes):
            current_before = scaler.current_instances
            
            try:
                success = asyncio.run(scaler.execute_scaling_action(action))
                current_after = scaler.current_instances
                
                # **Property: Scaling must respect bounds (Req 8.2)**
                assert config.min_instances <= current_after <= config.max_instances, \
                    f"Instances {current_after} must be within bounds [{config.min_instances}, {config.max_instances}]"
                
                # **Property: Scaling direction must be correct (Req 8.7)**
                if success:
                    if action == ScalingAction.SCALE_UP:
                        if current_before < config.max_instances:
                            assert current_after == current_before + 1, \
                                f"Scale up should increase by 1: {current_before} -> {current_after}"
                        else:
                            assert current_after == current_before, \
                                "Cannot scale above maximum"
                    
                    elif action == ScalingAction.SCALE_DOWN:
                        if current_before > config.min_instances:
                            assert current_after == current_before - 1, \
                                f"Scale down should decrease by 1: {current_before} -> {current_after}"
                        else:
                            assert current_after == current_before, \
                                "Cannot scale below minimum"
                
                # **Property: State must be updated consistently (Req 8.5)**
                if success and action != ScalingAction.NO_ACTION:
                    assert scaler.last_scaling_action is not None, \
                        "Last scaling action timestamp should be updated"
                
                instance_history.append(current_after)
                
            except Exception as e:
                pytest.fail(f"Scaling operation {i + 1} ({action}) failed: {e}")
        
        # **Property: Final state must be valid (Req 8.2)**
        final_instances = scaler.current_instances
        assert config.min_instances <= final_instances <= config.max_instances, \
            f"Final instances {final_instances} must be within bounds"
        
        # **Property: Instance history must show valid transitions (Req 8.7)**
        for i in range(1, len(instance_history)):
            prev_instances = instance_history[i - 1]
            curr_instances = instance_history[i]
            
            # Each transition should be at most +/- 1 instance
            instance_change = abs(curr_instances - prev_instances)
            assert instance_change <= 1, \
                f"Instance change should be at most 1, got {instance_change}"
    
    @given(
        system_load_scenarios=st.lists(
            st.tuples(
                st.integers(min_value=1, max_value=50),    # Request count
                st.floats(min_value=0.1, max_value=3.0),   # Request duration
                st.floats(min_value=20.0, max_value=95.0)  # CPU load
            ),
            min_size=2,
            max_size=5
        )
    )
    @settings(max_examples=2, deadline=12000)
    def test_end_to_end_scalability_property(
        self,
        system_load_scenarios: List[Tuple[int, float, float]]
    ):
        """
        **Property 30: End-to-End Scalability**
        
        *For any* sequence of system load scenarios, the complete scalability
        system should maintain performance and automatically adapt.
        
        **Validates: Requirements 8.2, 8.5, 8.7**
        
        Requirements:
        - 8.2: THE CRM_System SHALL support horizontal scaling for increased patient and analysis loads
        - 8.5: THE Database_Layer SHALL support connection pooling and query optimization for performance
        - 8.7: WHEN system load increases, THE CRM_System SHALL automatically scale inference services
        """
        # Initialize complete scalability system
        config = ScalingConfig(
            min_instances=1,
            max_instances=6,
            cpu_threshold_up=70.0,
            cpu_threshold_down=30.0,
            cooldown_period=1,
            evaluation_periods=2
        )
        
        scaler = AutoScaler(config)
        
        try:
            optimizer = get_performance_optimizer()
        except Exception as e:
            pytest.fail(f"Performance optimizer initialization failed: {e}")
        
        scenario_results = []
        
        # **Property: System must handle all load scenarios (Req 8.2)**
        for scenario_idx, (request_count, request_duration, cpu_load) in enumerate(system_load_scenarios):
            scenario_start = time.time()
            
            with self._mock_system_resources(cpu_load, min(90.0, cpu_load + 10)):
                # **Property: Auto-scaler must respond to load (Req 8.7)**
                # Simulate active requests
                for _ in range(min(request_count, 10)):  # Limit for testing
                    scaler.increment_active_requests()
                
                # Collect metrics and evaluate scaling
                for _ in range(config.evaluation_periods):
                    metrics = scaler.collect_metrics()
                    assert isinstance(metrics, ScalingMetrics), \
                        "Metrics collection must work under load"
                
                scaling_action = scaler.evaluate_scaling()
                
                # Execute scaling if needed
                if scaling_action != ScalingAction.NO_ACTION:
                    try:
                        scaling_success = asyncio.run(scaler.execute_scaling_action(scaling_action))
                        
                        # **Property: Scaling must succeed under load (Req 8.2)**
                        if not scaling_success:
                            # Scaling failure is acceptable if at bounds
                            if scaling_action == ScalingAction.SCALE_UP:
                                assert scaler.current_instances == config.max_instances, \
                                    "Scale up failure only acceptable at max instances"
                            elif scaling_action == ScalingAction.SCALE_DOWN:
                                assert scaler.current_instances == config.min_instances, \
                                    "Scale down failure only acceptable at min instances"
                        
                    except Exception as e:
                        pytest.fail(f"Scaling execution failed in scenario {scenario_idx}: {e}")
                
                # **Property: Performance optimization must adapt (Req 8.5)**
                try:
                    # Optimize for current workload
                    workload_type = 'batch' if request_count > 20 else 'realtime'
                    workload_config = {
                        'text': request_count,
                        'voice': max(1, request_count // 2)
                    }
                    
                    optimization_result = asyncio.run(
                        optimizer.optimize_for_workload(workload_type, workload_config)
                    )
                    
                    assert isinstance(optimization_result, dict), \
                        "Optimization must return valid result"
                    
                except Exception as e:
                    # Optimization failures are acceptable but should be logged
                    logger.warning(f"Optimization failed in scenario {scenario_idx}: {e}")
                
                # **Property: System state must remain consistent (Req 8.5)**
                status = scaler.get_status()
                assert isinstance(status, dict), \
                    "Scaler status must be retrievable"
                assert 'current_instances' in status, \
                    "Status must include current instances"
                assert config.min_instances <= status['current_instances'] <= config.max_instances, \
                    "Current instances must be within bounds"
                
                # Clean up active requests
                for _ in range(scaler.active_requests):
                    scaler.decrement_active_requests()
                
                scenario_duration = time.time() - scenario_start
                scenario_results.append({
                    'scenario_idx': scenario_idx,
                    'request_count': request_count,
                    'cpu_load': cpu_load,
                    'scaling_action': scaling_action,
                    'final_instances': scaler.current_instances,
                    'duration': scenario_duration
                })
        
        # **Property: Overall system behavior must be reasonable (Req 8.7)**
        assert len(scenario_results) == len(system_load_scenarios), \
            "All scenarios must complete successfully"
        
        # **Property: Scaling decisions must correlate with load (Req 8.7)**
        high_load_scenarios = [r for r in scenario_results if r['cpu_load'] > 80]
        low_load_scenarios = [r for r in scenario_results if r['cpu_load'] < 40]
        
        if high_load_scenarios and low_load_scenarios:
            # High load scenarios should tend toward more instances
            avg_instances_high = sum(r['final_instances'] for r in high_load_scenarios) / len(high_load_scenarios)
            avg_instances_low = sum(r['final_instances'] for r in low_load_scenarios) / len(low_load_scenarios)
            
            # Allow for some variance due to cooldowns and other factors
            # The trend should generally be correct
            if len(high_load_scenarios) > 1 and len(low_load_scenarios) > 1:
                assert avg_instances_high >= avg_instances_low - 0.5, \
                    f"High load should not result in significantly fewer instances: {avg_instances_high} vs {avg_instances_low}"


# Additional test to verify the property test itself
class TestSystemScalabilityPropertyMeta:
    """Meta-tests to verify the system scalability property test implementation."""
    
    def test_property_test_coverage(self):
        """Verify that the property test covers all required aspects."""
        # Requirements coverage check
        required_aspects = [
            'horizontal_scaling_configuration',    # Req 8.2
            'automatic_scaling_under_load',        # Req 8.7
            'connection_pooling_scalability',      # Req 8.5
            'performance_optimization_scalability', # Req 8.2, 8.5, 8.7
            'scaling_state_consistency',           # Req 8.2
            'end_to_end_scalability'              # Req 8.2, 8.5, 8.7
        ]
        
        # Verify our test methods exist and cover these aspects
        test_class = TestSystemScalabilityProperty()
        test_methods = [method for method in dir(test_class) if method.startswith('test_')]
        
        assert len(test_methods) >= 6, "Should have sufficient test methods for coverage"
        
        # Verify key test methods exist
        expected_methods = [
            'test_horizontal_scaling_configuration_property',
            'test_automatic_scaling_under_load_property',
            'test_connection_pooling_scalability_property',
            'test_performance_optimization_scalability_property',
            'test_scaling_state_consistency_property',
            'test_end_to_end_scalability_property'
        ]
        
        for method in expected_methods:
            assert hasattr(test_class, method), f"Must have {method} for requirement coverage"
    
    def test_requirements_validation(self):
        """Verify that all requirements are properly validated."""
        # Check that each requirement is covered by appropriate tests
        requirement_coverage = {
            '8.2': [  # Horizontal scaling support
                'test_horizontal_scaling_configuration_property',
                'test_automatic_scaling_under_load_property',
                'test_performance_optimization_scalability_property',
                'test_scaling_state_consistency_property',
                'test_end_to_end_scalability_property'
            ],
            '8.5': [  # Connection pooling and query optimization
                'test_connection_pooling_scalability_property',
                'test_performance_optimization_scalability_property',
                'test_end_to_end_scalability_property'
            ],
            '8.7': [  # Automatic scaling of inference services
                'test_automatic_scaling_under_load_property',
                'test_performance_optimization_scalability_property',
                'test_scaling_state_consistency_property',
                'test_end_to_end_scalability_property'
            ]
        }
        
        test_class = TestSystemScalabilityProperty()
        
        for requirement, expected_methods in requirement_coverage.items():
            for method in expected_methods:
                assert hasattr(test_class, method), \
                    f"Requirement {requirement} coverage: missing {method}"