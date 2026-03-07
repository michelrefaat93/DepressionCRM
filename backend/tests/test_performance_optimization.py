"""
Tests for Performance Optimization Module.

Tests the comprehensive performance optimization capabilities including
inference time monitoring, GPU utilization optimization, model caching,
and batch processing for both text and voice analysis models.

Validates Requirements 5.6, 5.10, 8.8
"""

import pytest
import asyncio
import time
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
import torch
import numpy as np

from app.services.performance_optimization import (
    AdvancedPerformanceOptimizer,
    PerformanceTarget,
    OptimizationMetrics
)
from app.services.model_performance_service import (
    ModelPerformanceService,
    PerformanceConfig,
    ModelCache,
    BatchProcessor
)


class TestModelCache:
    """Test model caching functionality."""
    
    def test_cache_initialization(self):
        """Test cache initialization with correct parameters."""
        cache = ModelCache(max_size=100)
        
        assert cache.max_size == 100
        assert len(cache.cache) == 0
        assert cache.hit_count == 0
        assert cache.miss_count == 0
    
    def test_cache_put_and_get(self):
        """Test basic cache put and get operations."""
        cache = ModelCache(max_size=10)
        
        # Test cache miss
        result = cache.get("text", "test input")
        assert result is None
        assert cache.miss_count == 1
        
        # Test cache put
        cache.put("text", "test input", {"score": 0.5})
        
        # Test cache hit
        result = cache.get("text", "test input")
        assert result is not None
        assert result["score"] == 0.5
        assert cache.hit_count == 1
    
    def test_cache_eviction(self):
        """Test LRU cache eviction when max size is reached."""
        cache = ModelCache(max_size=2)
        
        # Fill cache to capacity
        cache.put("text", "input1", {"score": 0.1})
        cache.put("text", "input2", {"score": 0.2})
        assert len(cache.cache) == 2
        
        # Add one more item to trigger eviction
        cache.put("text", "input3", {"score": 0.3})
        assert len(cache.cache) == 2
        
        # First item should be evicted
        result = cache.get("text", "input1")
        assert result is None
        
        # Other items should still be there
        result = cache.get("text", "input2")
        assert result is not None
        result = cache.get("text", "input3")
        assert result is not None
    
    def test_cache_stats(self):
        """Test cache statistics calculation."""
        cache = ModelCache(max_size=10)
        
        # Initial stats
        stats = cache.get_stats()
        assert stats['hit_rate'] == 0
        assert stats['total_requests'] == 0
        
        # Add some cache operations
        cache.get("text", "input1")  # miss
        cache.put("text", "input1", {"score": 0.1})
        cache.get("text", "input1")  # hit
        cache.get("text", "input2")  # miss
        
        stats = cache.get_stats()
        assert stats['hit_count'] == 1
        assert stats['miss_count'] == 2
        assert stats['hit_rate'] == 1/3
        assert stats['total_requests'] == 3


class TestPerformanceOptimizer:
    """Test advanced performance optimizer functionality."""
    
    @pytest.fixture
    def optimizer(self):
        """Create optimizer instance for testing."""
        targets = PerformanceTarget(
            max_inference_time_text=5.0,
            max_inference_time_voice=10.0,
            target_gpu_utilization=0.7
        )
        return AdvancedPerformanceOptimizer(targets)
    
    def test_optimizer_initialization(self, optimizer):
        """Test optimizer initialization with correct parameters."""
        assert optimizer.targets.max_inference_time_text == 5.0
        assert optimizer.targets.max_inference_time_voice == 10.0
        assert optimizer.targets.target_gpu_utilization == 0.7
        assert not optimizer.performance_monitor_active
        assert len(optimizer.optimization_history) == 0
    
    @patch('app.services.performance_optimization.get_performance_service')
    def test_batch_size_optimization(self, mock_get_service, optimizer):
        """Test dynamic batch size optimization."""
        # Mock performance service
        mock_service = Mock()
        mock_service.get_adaptive_batch_size.return_value = 16
        mock_service.adaptive_batch_sizes = {'text': 16, 'voice': 8}
        mock_get_service.return_value = mock_service
        
        # Test reducing batch size for poor performance
        performance_stats = {
            'avg_inference_time': 4.5,  # Close to 5.0 limit
            'sla_compliance_rate': 0.85
        }
        
        result = optimizer._optimize_batch_size('text', performance_stats)
        assert result is True
        assert mock_service.adaptive_batch_sizes['text'] == 8  # Reduced from 16
    
    @patch('app.services.performance_optimization.get_performance_service')
    def test_cache_optimization(self, mock_get_service, optimizer):
        """Test cache optimization for low hit rates."""
        # Mock performance service with cache
        mock_service = Mock()
        mock_cache = Mock()
        mock_cache.cache = {'text_key1': 'value1', 'text_key2': 'value2', 'voice_key1': 'value1'}
        mock_cache.access_times = {'text_key1': datetime.now(), 'text_key2': datetime.now(), 'voice_key1': datetime.now()}
        mock_service.cache = mock_cache
        mock_get_service.return_value = mock_service
        
        # Test clearing cache for low hit rate
        performance_stats = {
            'cache_hit_rate': 0.02  # Very low hit rate
        }
        
        result = optimizer._optimize_cache_for_model('text', performance_stats)
        assert result is True
        
        # Verify text cache entries were removed
        assert mock_cache.cache.pop.call_count >= 2  # Should remove text entries
    
    @pytest.mark.asyncio
    async def test_workload_optimization(self, optimizer):
        """Test workload-specific optimization."""
        # Test batch workload optimization
        result = await optimizer.optimize_for_workload(
            'batch',
            {'text': 100, 'voice': 50}
        )
        
        assert 'optimizations_applied' in result
        assert len(result['optimizations_applied']) > 0
        assert any('batch size' in opt for opt in result['optimizations_applied'])
    
    @patch('app.services.performance_optimization.get_performance_service')
    def test_optimization_recommendations(self, mock_get_service, optimizer):
        """Test generation of optimization recommendations."""
        # Mock performance service with poor performance
        mock_service = Mock()
        mock_service.get_performance_stats.return_value = {
            'total_inferences': 100,
            'text_performance': {
                'avg_inference_time': 4.5,  # Close to limit
                'sla_compliance_rate': 0.85,  # Below target
                'cache_hit_rate': 0.1  # Low hit rate
            },
            'gpu_stats': {
                'gpu_available': True,
                'memory_utilization': 0.95  # Very high
            },
            'cache_stats': {
                'hit_rate': 0.1,
                'total_requests': 100
            }
        }
        mock_get_service.return_value = mock_service
        
        recommendations = optimizer.get_optimization_recommendations()
        
        assert 'recommendations' in recommendations
        assert len(recommendations['recommendations']) > 0
        
        # Should have high priority recommendations for poor performance
        high_priority = [r for r in recommendations['recommendations'] if r['priority'] == 'high']
        assert len(high_priority) > 0
    
    @patch('app.services.performance_optimization.get_performance_service')
    @patch('app.services.performance_optimization.get_model_service')
    def test_comprehensive_optimization(self, mock_get_model_service, mock_get_service, optimizer):
        """Test comprehensive optimization process."""
        # Mock services
        mock_perf_service = Mock()
        mock_perf_service.get_performance_stats.return_value = {'total_inferences': 50}
        mock_perf_service.adaptive_batch_sizes = {'text': 32, 'voice': 16}
        mock_perf_service.cache = Mock()
        mock_perf_service.gpu_optimizer = Mock()
        mock_perf_service.gpu_optimizer.gpu_available = True
        mock_perf_service.model_warmup_cache = {}
        mock_get_service.return_value = mock_perf_service
        
        mock_model_service = Mock()
        mock_get_model_service.return_value = mock_model_service
        
        result = optimizer.force_comprehensive_optimization()
        
        assert result['success'] is True
        assert 'optimizations_performed' in result
        assert len(result['optimizations_performed']) > 0
        
        # Verify key optimizations were performed
        optimizations = result['optimizations_performed']
        assert any('cache' in opt.lower() for opt in optimizations)
        assert any('batch' in opt.lower() for opt in optimizations)


class TestPerformanceMonitoring:
    """Test performance monitoring and inference time tracking."""
    
    @pytest.fixture
    def performance_service(self):
        """Create performance service for testing."""
        config = PerformanceConfig(
            max_inference_time_text=5.0,
            max_inference_time_voice=10.0,
            enable_caching=True,
            enable_batch_processing=False  # Disable for simpler testing
        )
        return ModelPerformanceService(config)
    
    def test_inference_time_monitoring(self, performance_service):
        """Test inference time monitoring and SLA compliance."""
        # Simulate fast inference (within SLA)
        fast_time = 2.0
        performance_service._record_inference_metrics(
            model_type="text",
            input_data="test input",
            inference_time=fast_time,
            cache_hit=False
        )
        
        # Simulate slow inference (approaching SLA limit)
        slow_time = 4.8
        performance_service._record_inference_metrics(
            model_type="text",
            input_data="test input 2",
            inference_time=slow_time,
            cache_hit=False
        )
        
        # Get performance stats
        stats = performance_service.get_performance_stats()
        
        assert 'text_performance' in stats
        text_perf = stats['text_performance']
        
        # Check that metrics were recorded
        assert text_perf['avg_inference_time'] > 0
        assert 0 <= text_perf['sla_compliance_rate'] <= 1
        
        # Fast inference should be compliant, slow should still be compliant but close
        expected_avg = (fast_time + slow_time) / 2
        assert abs(text_perf['avg_inference_time'] - expected_avg) < 0.1
    
    def test_gpu_utilization_monitoring(self, performance_service):
        """Test GPU utilization monitoring."""
        gpu_stats = performance_service.get_gpu_stats()
        
        # Should return stats regardless of GPU availability
        assert 'gpu_available' in gpu_stats
        
        if gpu_stats['gpu_available']:
            # If GPU is available, should have utilization metrics
            assert 'memory_allocated_mb' in gpu_stats
            assert 'memory_utilization' in gpu_stats
        else:
            # If no GPU, should indicate unavailability
            assert gpu_stats['gpu_available'] is False
    
    @pytest.mark.asyncio
    async def test_performance_threshold_alerts(self, performance_service):
        """Test performance threshold alerting."""
        # Simulate inference that exceeds threshold
        slow_time = 6.0  # Exceeds 5.0 second limit for text
        
        await performance_service._check_performance_thresholds("text", slow_time)
        
        # Should generate performance alert
        assert len(performance_service.performance_alerts) > 0
        
        alert = performance_service.performance_alerts[-1]
        assert alert['type'] == 'performance_threshold_exceeded'
        assert alert['model_type'] == 'text'
        assert alert['inference_time'] == slow_time
    
    def test_adaptive_batch_size_adjustment(self, performance_service):
        """Test adaptive batch size adjustment based on performance."""
        # Initial batch sizes
        initial_text_batch = performance_service.get_adaptive_batch_size("text")
        initial_voice_batch = performance_service.get_adaptive_batch_size("voice")
        
        assert initial_text_batch > 0
        assert initial_voice_batch > 0
        
        # Simulate performance degradation for text model
        for _ in range(10):
            performance_service._record_inference_metrics(
                model_type="text",
                input_data=f"test input {_}",
                inference_time=4.5,  # Close to limit
                cache_hit=False
            )
        
        # Performance history should be updated
        assert len(performance_service.performance_history["text"]) > 0
        
        # Batch size adjustment would be handled by the optimizer
        # Here we just verify the mechanism exists
        current_batch = performance_service.get_adaptive_batch_size("text")
        assert current_batch == initial_text_batch  # No automatic adjustment in this test


@pytest.mark.integration
class TestPerformanceIntegration:
    """Integration tests for performance optimization with actual models."""
    
    @pytest.mark.asyncio
    async def test_end_to_end_optimization(self):
        """Test end-to-end performance optimization workflow."""
        # This would require actual models and more complex setup
        # For now, we'll test the workflow structure
        
        optimizer = AdvancedPerformanceOptimizer()
        
        # Test that optimization can be started and stopped
        assert not optimizer.performance_monitor_active
        
        # Note: We don't actually start the background thread in tests
        # as it would interfere with test execution
        
        # Test workload optimization
        result = await optimizer.optimize_for_workload(
            'realtime',
            {'text': 10, 'voice': 5}
        )
        
        assert 'optimizations_applied' in result
        
        # Test recommendations generation
        recommendations = optimizer.get_optimization_recommendations()
        assert 'recommendations' in recommendations
        assert 'timestamp' in recommendations
    
    def test_performance_targets_validation(self):
        """Test performance targets validation and usage."""
        # Test with custom targets
        targets = PerformanceTarget(
            max_inference_time_text=3.0,  # Stricter than default
            max_inference_time_voice=8.0,  # Stricter than default
            target_gpu_utilization=0.6,
            target_cache_hit_rate=0.4
        )
        
        optimizer = AdvancedPerformanceOptimizer(targets)
        
        assert optimizer.targets.max_inference_time_text == 3.0
        assert optimizer.targets.max_inference_time_voice == 8.0
        assert optimizer.targets.target_gpu_utilization == 0.6
        assert optimizer.targets.target_cache_hit_rate == 0.4


if __name__ == "__main__":
    pytest.main([__file__, "-v"])