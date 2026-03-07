"""
Unit tests for Model Performance Service.

Tests the performance optimization capabilities including inference time monitoring,
GPU utilization optimization, model caching, and batch processing.
"""

import pytest
import asyncio
import time
import threading
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
import numpy as np
import torch
import torch.nn as nn

from app.services.model_performance_service import (
    ModelPerformanceService,
    PerformanceConfig,
    ModelCache,
    BatchProcessor,
    GPUOptimizer,
    BatchRequest,
    InferenceMetrics,
    get_performance_service,
    clear_performance_service
)


class MockModel(nn.Module):
    """Mock neural network model for testing."""
    
    def __init__(self):
        super().__init__()
        self.linear = nn.Linear(10, 1)
    
    def forward(self, x):
        return torch.sigmoid(self.linear(x))


class TestModelCache:
    """Test cases for ModelCache class."""
    
    def test_cache_initialization(self):
        """Test cache initialization with default parameters."""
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
        cache.put("text", "test input", {"score": 0.8})
        
        # Test cache hit
        result = cache.get("text", "test input")
        assert result is not None
        assert result["score"] == 0.8
        assert cache.hit_count == 1
    
    def test_cache_key_generation(self):
        """Test cache key generation for different input types."""
        cache = ModelCache()
        
        # Test with string
        key1 = cache._generate_key("text", "hello world")
        key2 = cache._generate_key("text", "hello world")
        assert key1 == key2
        
        # Test with numpy array
        arr1 = np.array([1, 2, 3])
        arr2 = np.array([1, 2, 3])
        key3 = cache._generate_key("voice", arr1)
        key4 = cache._generate_key("voice", arr2)
        assert key3 == key4
        
        # Test with tensor
        tensor1 = torch.tensor([1.0, 2.0, 3.0])
        tensor2 = torch.tensor([1.0, 2.0, 3.0])
        key5 = cache._generate_key("text", tensor1)
        key6 = cache._generate_key("text", tensor2)
        assert key5 == key6
    
    def test_cache_lru_eviction(self):
        """Test LRU eviction when cache is full."""
        cache = ModelCache(max_size=2)
        
        # Fill cache
        cache.put("text", "input1", "result1")
        cache.put("text", "input2", "result2")
        
        # Access first item to make it more recent
        cache.get("text", "input1")
        
        # Add third item, should evict input2
        cache.put("text", "input3", "result3")
        
        # input1 should still be there, input2 should be evicted
        assert cache.get("text", "input1") == "result1"
        assert cache.get("text", "input2") is None
        assert cache.get("text", "input3") == "result3"
    
    def test_cache_stats(self):
        """Test cache statistics calculation."""
        cache = ModelCache(max_size=10)
        
        # Initial stats
        stats = cache.get_stats()
        assert stats['size'] == 0
        assert stats['hit_rate'] == 0
        
        # Add some data and test
        cache.put("text", "input1", "result1")
        cache.get("text", "input1")  # hit
        cache.get("text", "input2")  # miss
        
        stats = cache.get_stats()
        assert stats['size'] == 1
        assert stats['hit_count'] == 1
        assert stats['miss_count'] == 1
        assert stats['hit_rate'] == 0.5
    
    def test_cache_clear(self):
        """Test cache clearing functionality."""
        cache = ModelCache()
        
        cache.put("text", "input1", "result1")
        cache.get("text", "input1")
        
        assert len(cache.cache) == 1
        assert cache.hit_count == 1
        
        cache.clear()
        
        assert len(cache.cache) == 0
        assert cache.hit_count == 0
        assert cache.miss_count == 0


class TestBatchProcessor:
    """Test cases for BatchProcessor class."""
    
    def test_batch_processor_initialization(self):
        """Test batch processor initialization."""
        config = PerformanceConfig(enable_batch_processing=False)
        processor = BatchProcessor(config)
        
        assert processor.config == config
        assert len(processor.text_queue) == 0
        assert len(processor.voice_queue) == 0
    
    def test_add_request(self):
        """Test adding requests to batch queues."""
        config = PerformanceConfig(enable_batch_processing=False)
        processor = BatchProcessor(config)
        
        # Test text request
        text_request = BatchRequest(
            request_id="test1",
            model_type="text",
            input_data="test input"
        )
        
        request_id = processor.add_request(text_request)
        assert request_id == "test1"
        assert len(processor.text_queue) == 1
        
        # Test voice request
        voice_request = BatchRequest(
            request_id="test2",
            model_type="voice",
            input_data=np.array([1, 2, 3])
        )
        
        processor.add_request(voice_request)
        assert len(processor.voice_queue) == 1
    
    def test_invalid_model_type(self):
        """Test error handling for invalid model type."""
        config = PerformanceConfig(enable_batch_processing=False)
        processor = BatchProcessor(config)
        
        invalid_request = BatchRequest(
            request_id="test",
            model_type="invalid",
            input_data="test"
        )
        
        with pytest.raises(ValueError, match="Unknown model type"):
            processor.add_request(invalid_request)
    
    def test_collect_batch(self):
        """Test batch collection from queue."""
        config = PerformanceConfig(batch_size=2, enable_batch_processing=False)
        processor = BatchProcessor(config)
        
        # Add requests to queue
        for i in range(3):
            request = BatchRequest(
                request_id=f"test{i}",
                model_type="text",
                input_data=f"input{i}"
            )
            processor.text_queue.append(request)
        
        # Collect batch
        batch = processor._collect_batch(processor.text_queue, "text")
        
        # Should collect up to batch_size requests
        assert len(batch) <= config.batch_size
        assert len(processor.text_queue) == 3 - len(batch)
    
    def test_simulate_batch_inference(self):
        """Test simulated batch inference."""
        config = PerformanceConfig(enable_batch_processing=False)
        processor = BatchProcessor(config)
        
        input_data = ["input1", "input2", "input3"]
        results = processor._simulate_batch_inference(input_data, "text")
        
        assert len(results) == len(input_data)
        for result in results:
            assert 'depression_score' in result
            assert 'confidence' in result
            assert result['model_type'] == "text"
            assert 0 <= result['depression_score'] <= 100
            assert 0.7 <= result['confidence'] <= 1.0


class TestGPUOptimizer:
    """Test cases for GPUOptimizer class."""
    
    def test_gpu_optimizer_initialization(self):
        """Test GPU optimizer initialization."""
        config = PerformanceConfig(enable_gpu=True)
        optimizer = GPUOptimizer(config)
        
        assert optimizer.config == config
        assert optimizer.gpu_available == (torch.cuda.is_available() and config.enable_gpu)
        assert optimizer.device.type in ['cuda', 'cpu']
    
    def test_gpu_optimizer_disabled(self):
        """Test GPU optimizer when GPU is disabled."""
        config = PerformanceConfig(enable_gpu=False)
        optimizer = GPUOptimizer(config)
        
        assert optimizer.gpu_available == False
        assert optimizer.device.type == 'cpu'
    
    def test_get_gpu_stats_no_gpu(self):
        """Test GPU stats when GPU is not available."""
        config = PerformanceConfig(enable_gpu=False)
        optimizer = GPUOptimizer(config)
        
        stats = optimizer.get_gpu_stats()
        assert stats['gpu_available'] == False
    
    @patch('torch.cuda.is_available', return_value=True)
    @patch('torch.cuda.device_count', return_value=1)
    @patch('torch.cuda.get_device_name', return_value='Test GPU')
    def test_get_gpu_stats_with_gpu(self, mock_name, mock_count, mock_available):
        """Test GPU stats when GPU is available."""
        config = PerformanceConfig(enable_gpu=True)
        optimizer = GPUOptimizer(config)
        
        stats = optimizer.get_gpu_stats()
        assert stats['gpu_available'] == True
        assert stats['device_count'] == 1
        assert stats['device_name'] == 'Test GPU'
    
    def test_optimize_model_for_gpu_cpu_only(self):
        """Test model optimization when only CPU is available."""
        config = PerformanceConfig(enable_gpu=False)
        optimizer = GPUOptimizer(config)
        
        model = MockModel()
        optimized_model = optimizer.optimize_model_for_gpu(model)
        
        # Should return model on CPU
        assert next(optimized_model.parameters()).device.type == 'cpu'
    
    def test_clear_gpu_cache(self):
        """Test GPU cache clearing."""
        config = PerformanceConfig(enable_gpu=True)
        optimizer = GPUOptimizer(config)
        
        # Should not raise an error
        optimizer.clear_gpu_cache()


class TestModelPerformanceService:
    """Test cases for ModelPerformanceService class."""
    
    def test_service_initialization(self):
        """Test service initialization with default config."""
        service = ModelPerformanceService()
        
        assert service.config is not None
        assert service.gpu_optimizer is not None
        assert len(service.inference_metrics) == 0
        assert len(service.performance_alerts) == 0
    
    def test_service_initialization_with_config(self):
        """Test service initialization with custom config."""
        config = PerformanceConfig(
            enable_caching=True,
            enable_batch_processing=True,
            cache_size=500
        )
        service = ModelPerformanceService(config)
        
        assert service.config == config
        assert service.cache is not None
        assert service.batch_processor is not None
        assert service.cache.max_size == 500
    
    def test_service_initialization_no_caching(self):
        """Test service initialization without caching."""
        config = PerformanceConfig(enable_caching=False)
        service = ModelPerformanceService(config)
        
        assert service.cache is None
    
    def test_service_initialization_no_batch_processing(self):
        """Test service initialization without batch processing."""
        config = PerformanceConfig(enable_batch_processing=False)
        service = ModelPerformanceService(config)
        
        assert service.batch_processor is None
    
    @pytest.mark.asyncio
    async def test_direct_inference(self):
        """Test direct model inference."""
        config = PerformanceConfig(
            enable_caching=False,
            performance_monitoring=False
        )
        service = ModelPerformanceService(config)
        
        model = MockModel()
        input_data = torch.randn(1, 10)
        
        result = await service._direct_inference(model, input_data, "text")
        
        assert 'result' in result
        assert 'inference_time' in result
        assert 'cache_hit' in result
        assert 'gpu_used' in result
        assert result['cache_hit'] == False
        assert result['inference_time'] > 0
    
    @pytest.mark.asyncio
    async def test_optimized_inference_with_cache(self):
        """Test optimized inference with caching enabled."""
        config = PerformanceConfig(
            enable_caching=True,
            performance_monitoring=False
        )
        service = ModelPerformanceService(config)
        
        model = MockModel()
        input_data = torch.randn(1, 10)
        
        # First inference - should miss cache
        result1 = await service.optimized_inference(model, input_data, "text")
        assert result1['cache_hit'] == False
        
        # Second inference - should hit cache
        result2 = await service.optimized_inference(model, input_data, "text")
        assert result2['cache_hit'] == True
        assert result2['inference_time'] < result1['inference_time']  # Should be faster
    
    @pytest.mark.asyncio
    async def test_optimized_inference_numpy_input(self):
        """Test optimized inference with numpy array input."""
        config = PerformanceConfig(
            enable_caching=False,
            performance_monitoring=False
        )
        service = ModelPerformanceService(config)
        
        model = MockModel()
        input_data = np.random.randn(1, 10).astype(np.float32)
        
        result = await service.optimized_inference(model, input_data, "text")
        
        assert 'result' in result
        assert result['cache_hit'] == False
    
    @pytest.mark.asyncio
    async def test_optimized_inference_invalid_input(self):
        """Test optimized inference with invalid input type."""
        service = ModelPerformanceService()
        model = MockModel()
        
        with pytest.raises(ValueError, match="Unsupported input data type"):
            await service.optimized_inference(model, "invalid input", "text")
    
    @pytest.mark.asyncio
    async def test_record_inference_metrics(self):
        """Test inference metrics recording."""
        config = PerformanceConfig(performance_monitoring=True)
        service = ModelPerformanceService(config)
        
        input_data = torch.randn(1, 10)
        
        await service._record_inference_metrics(
            model_type="text",
            input_data=input_data,
            inference_time=0.5,
            cache_hit=False
        )
        
        assert len(service.inference_metrics) == 1
        metrics = service.inference_metrics[0]
        assert metrics.model_type == "text"
        assert metrics.inference_time == 0.5
        assert metrics.cache_hit == False
        assert metrics.input_size > 0
    
    @pytest.mark.asyncio
    async def test_performance_threshold_check(self):
        """Test performance threshold checking and alerting."""
        config = PerformanceConfig(
            max_inference_time_text=1.0,
            alert_threshold_multiplier=1.5
        )
        service = ModelPerformanceService(config)
        
        # Should not trigger alert
        await service._check_performance_thresholds("text", 1.0)
        assert len(service.performance_alerts) == 0
        
        # Should trigger alert
        await service._check_performance_thresholds("text", 2.0)
        assert len(service.performance_alerts) == 1
        
        alert = service.performance_alerts[0]
        assert alert['type'] == 'performance_threshold_exceeded'
        assert alert['model_type'] == "text"
        assert alert['inference_time'] == 2.0
    
    def test_get_performance_stats_no_data(self):
        """Test performance stats when no data is available."""
        service = ModelPerformanceService()
        
        stats = service.get_performance_stats()
        assert stats['no_data'] == True
    
    def test_get_performance_stats_with_data(self):
        """Test performance stats calculation with data."""
        service = ModelPerformanceService()
        
        # Add some mock metrics
        service.inference_metrics = [
            InferenceMetrics(
                model_type="text",
                input_size=100,
                inference_time=0.5,
                gpu_memory_used=None,
                cpu_usage=50.0,
                memory_usage=60.0,
                batch_size=1,
                cache_hit=False,
                timestamp=datetime.utcnow()
            ),
            InferenceMetrics(
                model_type="text",
                input_size=120,
                inference_time=0.3,
                gpu_memory_used=None,
                cpu_usage=45.0,
                memory_usage=55.0,
                batch_size=1,
                cache_hit=True,
                timestamp=datetime.utcnow()
            ),
            InferenceMetrics(
                model_type="voice",
                input_size=200,
                inference_time=1.2,
                gpu_memory_used=None,
                cpu_usage=70.0,
                memory_usage=65.0,
                batch_size=1,
                cache_hit=False,
                timestamp=datetime.utcnow()
            )
        ]
        
        stats = service.get_performance_stats()
        
        assert stats['total_inferences'] == 3
        assert stats['text_inferences'] == 2
        assert stats['voice_inferences'] == 1
        assert 'text_performance' in stats
        assert 'voice_performance' in stats
        
        # Check text performance stats
        text_perf = stats['text_performance']
        assert text_perf['avg_inference_time'] == 0.4  # (0.5 + 0.3) / 2
        assert text_perf['max_inference_time'] == 0.5
        assert text_perf['min_inference_time'] == 0.3
        assert text_perf['cache_hit_rate'] == 0.5  # 1 hit out of 2
        
        # Check voice performance stats
        voice_perf = stats['voice_performance']
        assert voice_perf['avg_inference_time'] == 1.2
        assert voice_perf['cache_hit_rate'] == 0.0  # 0 hits out of 1
    
    def test_clear_cache(self):
        """Test cache clearing functionality."""
        config = PerformanceConfig(enable_caching=True)
        service = ModelPerformanceService(config)
        
        # Add something to cache
        service.cache.put("text", "test", "result")
        assert len(service.cache.cache) == 1
        
        # Clear cache
        service.clear_cache()
        assert len(service.cache.cache) == 0
    
    def test_clear_cache_disabled(self):
        """Test cache clearing when caching is disabled."""
        config = PerformanceConfig(enable_caching=False)
        service = ModelPerformanceService(config)
        
        # Should not raise an error
        service.clear_cache()
    
    def test_get_cache_stats(self):
        """Test getting cache statistics."""
        config = PerformanceConfig(enable_caching=True)
        service = ModelPerformanceService(config)
        
        stats = service.get_cache_stats()
        assert 'size' in stats
        assert 'hit_rate' in stats
    
    def test_get_cache_stats_disabled(self):
        """Test getting cache stats when caching is disabled."""
        config = PerformanceConfig(enable_caching=False)
        service = ModelPerformanceService(config)
        
        stats = service.get_cache_stats()
        assert stats['caching_disabled'] == True
    
    def test_get_gpu_stats(self):
        """Test getting GPU statistics."""
        service = ModelPerformanceService()
        
        stats = service.get_gpu_stats()
        assert 'gpu_available' in stats


class TestGlobalServiceManagement:
    """Test cases for global service management functions."""
    
    def test_get_performance_service(self):
        """Test getting global performance service instance."""
        # Clear any existing instance
        clear_performance_service()
        
        # Get service instance
        service1 = get_performance_service()
        assert service1 is not None
        
        # Should return same instance
        service2 = get_performance_service()
        assert service1 is service2
    
    def test_clear_performance_service(self):
        """Test clearing global performance service instance."""
        # Get service instance
        service = get_performance_service()
        assert service is not None
        
        # Clear instance
        clear_performance_service()
        
        # Should create new instance
        new_service = get_performance_service()
        assert new_service is not service


class TestPerformanceConfig:
    """Test cases for PerformanceConfig dataclass."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = PerformanceConfig()
        
        assert config.max_inference_time_text == 5.0
        assert config.max_inference_time_voice == 10.0
        assert config.enable_gpu == True
        assert config.enable_caching == True
        assert config.cache_size == 1000
        assert config.batch_size == 32
        assert config.enable_batch_processing == True
        assert config.performance_monitoring == True
    
    def test_custom_config(self):
        """Test custom configuration values."""
        config = PerformanceConfig(
            max_inference_time_text=3.0,
            max_inference_time_voice=8.0,
            enable_gpu=False,
            cache_size=500
        )
        
        assert config.max_inference_time_text == 3.0
        assert config.max_inference_time_voice == 8.0
        assert config.enable_gpu == False
        assert config.cache_size == 500


class TestInferenceMetrics:
    """Test cases for InferenceMetrics dataclass."""
    
    def test_metrics_creation(self):
        """Test creating inference metrics."""
        timestamp = datetime.utcnow()
        metrics = InferenceMetrics(
            model_type="text",
            input_size=100,
            inference_time=0.5,
            gpu_memory_used=256.0,
            cpu_usage=50.0,
            memory_usage=60.0,
            batch_size=1,
            cache_hit=False,
            timestamp=timestamp
        )
        
        assert metrics.model_type == "text"
        assert metrics.input_size == 100
        assert metrics.inference_time == 0.5
        assert metrics.gpu_memory_used == 256.0
        assert metrics.cpu_usage == 50.0
        assert metrics.memory_usage == 60.0
        assert metrics.batch_size == 1
        assert metrics.cache_hit == False
        assert metrics.timestamp == timestamp


class TestBatchRequest:
    """Test cases for BatchRequest dataclass."""
    
    def test_batch_request_creation(self):
        """Test creating batch request."""
        request = BatchRequest(
            request_id="test123",
            model_type="text",
            input_data="test input"
        )
        
        assert request.request_id == "test123"
        assert request.model_type == "text"
        assert request.input_data == "test input"
        assert request.callback is None
        assert request.timestamp is not None
    
    def test_batch_request_with_callback(self):
        """Test creating batch request with callback."""
        def test_callback(result):
            pass
        
        request = BatchRequest(
            request_id="test123",
            model_type="voice",
            input_data=np.array([1, 2, 3]),
            callback=test_callback
        )
        
        assert request.callback == test_callback
    
    def test_batch_request_custom_timestamp(self):
        """Test creating batch request with custom timestamp."""
        custom_time = datetime(2023, 1, 1, 12, 0, 0)
        request = BatchRequest(
            request_id="test123",
            model_type="text",
            input_data="test",
            timestamp=custom_time
        )
        
        assert request.timestamp == custom_time


if __name__ == "__main__":
    pytest.main([__file__])