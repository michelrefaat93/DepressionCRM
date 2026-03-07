"""
Model Performance Optimization Service for Depression Analysis CRM.

This service provides comprehensive performance optimization capabilities including
inference time monitoring, GPU utilization optimization, model caching, and batch
processing for both text and voice analysis models.

Validates Requirements 5.6, 5.10
"""

import os
import time
import asyncio
import threading
from typing import Dict, Any, List, Optional, Union, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from concurrent.futures import ThreadPoolExecutor, as_completed
import psutil
import structlog
from functools import lru_cache
import hashlib
import pickle
from collections import defaultdict, deque

from app.core.config import settings
from app.core.database import get_db
try:
    from app.models.database import PerformanceMetrics, ModelCache
except ImportError:
    # Database models not available yet - will be created later
    PerformanceMetrics = None
    ModelCache = None
from sqlalchemy.orm import Session

logger = structlog.get_logger()


@dataclass
class InferenceMetrics:
    """Metrics for a single inference operation."""
    model_type: str
    input_size: int
    inference_time: float
    gpu_memory_used: Optional[float]
    cpu_usage: float
    memory_usage: float
    batch_size: int
    cache_hit: bool
    timestamp: datetime


@dataclass
class PerformanceConfig:
    """Configuration for performance optimization."""
    max_inference_time_text: float = 5.0  # seconds
    max_inference_time_voice: float = 10.0  # seconds
    enable_gpu: bool = True
    enable_caching: bool = True
    cache_size: int = 1000
    batch_size: int = 32
    max_batch_wait_time: float = 0.1  # seconds
    enable_batch_processing: bool = True
    gpu_memory_fraction: float = 0.8
    performance_monitoring: bool = True
    alert_threshold_multiplier: float = 1.5  # Alert if inference time > threshold * max_time


@dataclass
class BatchRequest:
    """Request for batch processing."""
    request_id: str
    model_type: str
    input_data: Any
    callback: Optional[callable] = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class ModelCache:
    """
    Intelligent model caching system with LRU eviction and input hashing.
    """
    
    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self.cache: Dict[str, Tuple[Any, datetime]] = {}
        self.access_times: Dict[str, datetime] = {}
        self.hit_count = 0
        self.miss_count = 0
        self._lock = threading.RLock()
    
    def _generate_key(self, model_type: str, input_data: Any) -> str:
        """Generate cache key from input data."""
        try:
            if isinstance(input_data, torch.Tensor):
                data_bytes = input_data.cpu().numpy().tobytes()
            elif isinstance(input_data, np.ndarray):
                data_bytes = input_data.tobytes()
            elif isinstance(input_data, (list, tuple)):
                data_bytes = str(input_data).encode()
            else:
                data_bytes = str(input_data).encode()
            
            key_hash = hashlib.sha256(data_bytes).hexdigest()[:16]
            return f"{model_type}_{key_hash}"
        except Exception as e:
            logger.warning("Failed to generate cache key", error=str(e))
            return f"{model_type}_{hash(str(input_data))}"
    
    def get(self, model_type: str, input_data: Any) -> Optional[Any]:
        """Get cached result if available."""
        key = self._generate_key(model_type, input_data)
        
        with self._lock:
            if key in self.cache:
                result, cached_time = self.cache[key]
                self.access_times[key] = datetime.utcnow()
                self.hit_count += 1
                
                logger.debug(
                    "Cache hit",
                    model_type=model_type,
                    key=key,
                    cached_time=cached_time
                )
                return result
            else:
                self.miss_count += 1
                return None
    
    def put(self, model_type: str, input_data: Any, result: Any) -> None:
        """Store result in cache."""
        key = self._generate_key(model_type, input_data)
        current_time = datetime.utcnow()
        
        with self._lock:
            # Evict oldest entries if cache is full
            if len(self.cache) >= self.max_size:
                self._evict_lru()
            
            self.cache[key] = (result, current_time)
            self.access_times[key] = current_time
            
            logger.debug(
                "Cache stored",
                model_type=model_type,
                key=key,
                cache_size=len(self.cache)
            )
    
    def _evict_lru(self) -> None:
        """Evict least recently used entries."""
        if not self.access_times:
            return
        
        # Find oldest accessed key
        oldest_key = min(self.access_times.keys(), key=lambda k: self.access_times[k])
        
        # Remove from both caches
        self.cache.pop(oldest_key, None)
        self.access_times.pop(oldest_key, None)
        
        logger.debug("Cache evicted LRU entry", key=oldest_key)
    
    def clear(self) -> None:
        """Clear all cached entries."""
        with self._lock:
            self.cache.clear()
            self.access_times.clear()
            self.hit_count = 0
            self.miss_count = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self.hit_count + self.miss_count
        hit_rate = self.hit_count / total_requests if total_requests > 0 else 0
        
        return {
            'size': len(self.cache),
            'max_size': self.max_size,
            'hit_count': self.hit_count,
            'miss_count': self.miss_count,
            'hit_rate': hit_rate,
            'total_requests': total_requests
        }


class BatchProcessor:
    """
    Batch processing system for improved throughput and GPU utilization.
    """
    
    def __init__(self, config: PerformanceConfig):
        self.config = config
        self.text_queue: deque = deque()
        self.voice_queue: deque = deque()
        self.results: Dict[str, Any] = {}
        self.processing = False
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=2)
        
        # Start batch processing threads
        if config.enable_batch_processing:
            self._start_batch_processors()
    
    def _start_batch_processors(self) -> None:
        """Start background batch processing threads."""
        self._executor.submit(self._process_text_batches)
        self._executor.submit(self._process_voice_batches)
    
    def add_request(self, request: BatchRequest) -> str:
        """Add request to appropriate batch queue."""
        with self._lock:
            if request.model_type == "text":
                self.text_queue.append(request)
            elif request.model_type == "voice":
                self.voice_queue.append(request)
            else:
                raise ValueError(f"Unknown model type: {request.model_type}")
        
        return request.request_id
    
    def get_result(self, request_id: str, timeout: float = 30.0) -> Optional[Any]:
        """Get result for a specific request."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            with self._lock:
                if request_id in self.results:
                    result = self.results.pop(request_id)
                    return result
            
            time.sleep(0.01)  # Small sleep to prevent busy waiting
        
        return None
    
    def _process_text_batches(self) -> None:
        """Process text requests in batches."""
        while True:
            try:
                batch = self._collect_batch(self.text_queue, "text")
                if batch:
                    self._process_batch(batch, "text")
                else:
                    time.sleep(0.01)  # Small sleep when no requests
            except Exception as e:
                logger.error("Error in text batch processing", error=str(e))
                time.sleep(0.1)
    
    def _process_voice_batches(self) -> None:
        """Process voice requests in batches."""
        while True:
            try:
                batch = self._collect_batch(self.voice_queue, "voice")
                if batch:
                    self._process_batch(batch, "voice")
                else:
                    time.sleep(0.01)  # Small sleep when no requests
            except Exception as e:
                logger.error("Error in voice batch processing", error=str(e))
                time.sleep(0.1)
    
    def _collect_batch(self, queue: deque, model_type: str) -> List[BatchRequest]:
        """Collect requests into a batch."""
        batch = []
        batch_start_time = time.time()
        
        with self._lock:
            while (len(batch) < self.config.batch_size and 
                   len(queue) > 0 and 
                   time.time() - batch_start_time < self.config.max_batch_wait_time):
                
                batch.append(queue.popleft())
        
        return batch
    
    def _process_batch(self, batch: List[BatchRequest], model_type: str) -> None:
        """Process a batch of requests."""
        if not batch:
            return
        
        try:
            # Extract input data from batch
            input_data = [req.input_data for req in batch]
            
            # Process batch (this would call the actual model)
            # For now, we'll simulate batch processing
            results = self._simulate_batch_inference(input_data, model_type)
            
            # Store results
            with self._lock:
                for request, result in zip(batch, results):
                    self.results[request.request_id] = result
                    
                    # Call callback if provided
                    if request.callback:
                        try:
                            request.callback(result)
                        except Exception as e:
                            logger.warning("Callback failed", error=str(e))
            
            logger.info(
                "Batch processed",
                model_type=model_type,
                batch_size=len(batch),
                processing_time=time.time() - batch[0].timestamp.timestamp()
            )
            
        except Exception as e:
            logger.error("Batch processing failed", error=str(e), model_type=model_type)
    
    def _simulate_batch_inference(self, input_data: List[Any], model_type: str) -> List[Any]:
        """Simulate batch model inference."""
        # This would be replaced with actual model inference
        results = []
        for data in input_data:
            # Simulate processing time
            time.sleep(0.01)
            results.append({
                'depression_score': np.random.uniform(0, 100),
                'confidence': np.random.uniform(0.7, 1.0),
                'model_type': model_type
            })
        return results


class GPUOptimizer:
    """
    GPU utilization optimization and monitoring.
    """
    
    def __init__(self, config: PerformanceConfig):
        self.config = config
        self.gpu_available = torch.cuda.is_available() and config.enable_gpu
        self.device = torch.device("cuda" if self.gpu_available else "cpu")
        self.gpu_memory_stats = deque(maxlen=100)  # Keep last 100 measurements
        
        if self.gpu_available:
            self._setup_gpu_optimization()
    
    def _setup_gpu_optimization(self) -> None:
        """Setup GPU optimization settings."""
        try:
            # Set memory fraction
            if hasattr(torch.cuda, 'set_per_process_memory_fraction'):
                torch.cuda.set_per_process_memory_fraction(self.config.gpu_memory_fraction)
            
            # Enable memory optimization
            torch.backends.cudnn.benchmark = True
            torch.backends.cudnn.enabled = True
            
            # Clear cache
            torch.cuda.empty_cache()
            
            logger.info(
                "GPU optimization configured",
                device=str(self.device),
                memory_fraction=self.config.gpu_memory_fraction,
                gpu_count=torch.cuda.device_count()
            )
            
        except Exception as e:
            logger.warning("GPU optimization setup failed", error=str(e))
    
    def get_gpu_stats(self) -> Dict[str, Any]:
        """Get current GPU statistics."""
        if not self.gpu_available:
            return {
                'available': False,
                'devices': [],
                'cuda_version': None,
                'driver_version': None
            }
        
        try:
            stats = {
                'available': True,
                'device_count': torch.cuda.device_count(),
                'current_device': torch.cuda.current_device(),
                'cuda_version': torch.version.cuda,
                'devices': []
            }
            
            # Get stats for each GPU device
            for device_id in range(torch.cuda.device_count()):
                device_props = torch.cuda.get_device_properties(device_id)
                
                # Memory statistics
                memory_allocated = torch.cuda.memory_allocated(device_id)
                memory_reserved = torch.cuda.memory_reserved(device_id)
                memory_total = device_props.total_memory
                
                device_stats = {
                    'device_id': device_id,
                    'name': device_props.name,
                    'compute_capability': f"{device_props.major}.{device_props.minor}",
                    'memory_total': memory_total,
                    'memory_allocated': memory_allocated,
                    'memory_reserved': memory_reserved,
                    'memory_free': memory_total - memory_reserved,
                    'memory_utilization': memory_allocated / memory_total if memory_total > 0 else 0,
                    'multiprocessor_count': device_props.multiprocessor_count,
                    'max_threads_per_multiprocessor': device_props.max_threads_per_multiprocessor,
                    'is_current': device_id == torch.cuda.current_device()
                }
                
                stats['devices'].append(device_stats)
            
            return stats
            
        except Exception as e:
            logger.warning("Failed to get GPU stats", error=str(e))
            return {
                'available': False,
                'error': str(e),
                'devices': []
            }
    
    def optimize_model_for_gpu(self, model: nn.Module) -> nn.Module:
        """Optimize model for GPU usage."""
        if not self.gpu_available:
            return model
        
        try:
            # Move model to GPU
            model = model.to(self.device)
            
            # Enable mixed precision if available
            if hasattr(torch.cuda.amp, 'autocast'):
                model = torch.jit.script(model) if hasattr(torch, 'jit') else model
            
            # Optimize for inference
            model.eval()
            
            logger.info("Model optimized for GPU", device=str(self.device))
            return model
            
        except Exception as e:
            logger.warning("GPU model optimization failed", error=str(e))
            return model.cpu()
    
    def clear_gpu_cache(self) -> None:
        """Clear GPU memory cache."""
        if self.gpu_available:
            torch.cuda.empty_cache()
            logger.debug("GPU cache cleared")


class ModelPerformanceService:
    """
    Comprehensive model performance optimization service.
    
    Provides inference time monitoring, GPU utilization optimization,
    model caching, and batch processing capabilities.
    """
    
    def __init__(self, config: Optional[PerformanceConfig] = None):
        self.config = config or PerformanceConfig()
        
        # Initialize components
        self.cache = ModelCache(max_size=self.config.cache_size) if self.config.enable_caching else None
        self.batch_processor = BatchProcessor(self.config) if self.config.enable_batch_processing else None
        self.gpu_optimizer = GPUOptimizer(self.config)
        
        # Performance tracking
        self.inference_metrics: List[InferenceMetrics] = []
        self.performance_alerts: List[Dict[str, Any]] = []
        
        # Advanced optimization features
        self.model_warmup_cache: Dict[str, bool] = {}
        self.adaptive_batch_sizes: Dict[str, int] = {"text": 16, "voice": 8}
        self.performance_history: Dict[str, deque] = {
            "text": deque(maxlen=100),
            "voice": deque(maxlen=100)
        }
        
        # Threading
        self._metrics_lock = threading.RLock()
        
        # Start background optimization tasks
        self._start_background_tasks()
        
        logger.info(
            "Model performance service initialized",
            gpu_available=self.gpu_optimizer.gpu_available,
            caching_enabled=self.config.enable_caching,
            batch_processing_enabled=self.config.enable_batch_processing
        )
    
    def _start_background_tasks(self) -> None:
        """Start background optimization tasks."""
        if self.config.performance_monitoring:
            # Start performance monitoring thread
            threading.Thread(
                target=self._performance_monitor_loop,
                daemon=True
            ).start()
            
            # Start adaptive optimization thread
            threading.Thread(
                target=self._adaptive_optimization_loop,
                daemon=True
            ).start()
    
    def _performance_monitor_loop(self) -> None:
        """Background loop for performance monitoring and optimization."""
        while True:
            try:
                # Monitor GPU memory usage
                if self.gpu_optimizer.gpu_available:
                    self._monitor_gpu_memory()
                
                # Check for performance degradation
                self._check_performance_degradation()
                
                # Optimize cache if needed
                if self.cache:
                    self._optimize_cache()
                
                time.sleep(30)  # Check every 30 seconds
                
            except Exception as e:
                logger.warning("Performance monitoring loop error", error=str(e))
                time.sleep(60)  # Wait longer on error
    
    def _adaptive_optimization_loop(self) -> None:
        """Background loop for adaptive optimization."""
        while True:
            try:
                # Adapt batch sizes based on performance
                self._adapt_batch_sizes()
                
                # Optimize GPU memory allocation
                if self.gpu_optimizer.gpu_available:
                    self._optimize_gpu_allocation()
                
                time.sleep(300)  # Check every 5 minutes
                
            except Exception as e:
                logger.warning("Adaptive optimization loop error", error=str(e))
                time.sleep(600)  # Wait longer on error
    
    def _monitor_gpu_memory(self) -> None:
        """Monitor GPU memory usage and optimize if needed."""
        try:
            if not torch.cuda.is_available():
                return
            
            memory_allocated = torch.cuda.memory_allocated()
            memory_reserved = torch.cuda.memory_reserved()
            total_memory = torch.cuda.get_device_properties(0).total_memory
            
            utilization = memory_allocated / total_memory
            
            # If memory utilization is high, clear cache
            if utilization > 0.9:
                logger.warning(
                    "High GPU memory utilization detected",
                    utilization=utilization,
                    allocated_gb=memory_allocated / 1024**3,
                    total_gb=total_memory / 1024**3
                )
                
                # Clear GPU cache
                torch.cuda.empty_cache()
                
                # Reduce cache size temporarily
                if self.cache and len(self.cache.cache) > 100:
                    # Clear half of the cache
                    keys_to_remove = list(self.cache.cache.keys())[:len(self.cache.cache)//2]
                    for key in keys_to_remove:
                        self.cache.cache.pop(key, None)
                        self.cache.access_times.pop(key, None)
                
                logger.info("GPU memory optimization performed")
                
        except Exception as e:
            logger.warning("GPU memory monitoring failed", error=str(e))
    
    def _check_performance_degradation(self) -> None:
        """Check for performance degradation and alert if needed."""
        try:
            current_time = datetime.utcnow()
            
            for model_type in ["text", "voice"]:
                recent_metrics = [
                    m for m in self.inference_metrics[-50:]  # Last 50 inferences
                    if m.model_type == model_type and 
                    (current_time - m.timestamp).total_seconds() < 3600  # Last hour
                ]
                
                if len(recent_metrics) < 10:
                    continue
                
                # Calculate average inference time
                avg_time = np.mean([m.inference_time for m in recent_metrics])
                max_allowed = (self.config.max_inference_time_text if model_type == "text" 
                              else self.config.max_inference_time_voice)
                
                # Check if performance is degrading
                if avg_time > max_allowed * 0.8:  # 80% of max allowed time
                    alert = {
                        'type': 'performance_degradation',
                        'model_type': model_type,
                        'avg_inference_time': avg_time,
                        'max_allowed': max_allowed,
                        'sample_size': len(recent_metrics),
                        'timestamp': current_time
                    }
                    
                    self.performance_alerts.append(alert)
                    
                    logger.warning(
                        "Performance degradation detected",
                        model_type=model_type,
                        avg_time=avg_time,
                        max_allowed=max_allowed
                    )
                    
                    # Trigger optimization
                    self._trigger_performance_optimization(model_type)
                    
        except Exception as e:
            logger.warning("Performance degradation check failed", error=str(e))
    
    def _trigger_performance_optimization(self, model_type: str) -> None:
        """Trigger performance optimization for a specific model type."""
        try:
            logger.info(f"Triggering performance optimization for {model_type}")
            
            # Clear GPU cache
            if self.gpu_optimizer.gpu_available:
                torch.cuda.empty_cache()
            
            # Reduce cache size if it's too large
            if self.cache and len(self.cache.cache) > 500:
                # Clear oldest 25% of cache
                keys_to_remove = list(self.cache.cache.keys())[:len(self.cache.cache)//4]
                for key in keys_to_remove:
                    if key.startswith(model_type):
                        self.cache.cache.pop(key, None)
                        self.cache.access_times.pop(key, None)
            
            # Reduce batch size temporarily
            if model_type in self.adaptive_batch_sizes:
                self.adaptive_batch_sizes[model_type] = max(
                    1, self.adaptive_batch_sizes[model_type] // 2
                )
            
            logger.info(f"Performance optimization completed for {model_type}")
            
        except Exception as e:
            logger.error("Performance optimization failed", error=str(e), model_type=model_type)
    
    def _optimize_cache(self) -> None:
        """Optimize cache performance."""
        if not self.cache:
            return
        
        try:
            cache_stats = self.cache.get_stats()
            
            # If hit rate is low, consider clearing cache
            if cache_stats['hit_rate'] < 0.1 and cache_stats['total_requests'] > 100:
                logger.info(
                    "Low cache hit rate detected, clearing cache",
                    hit_rate=cache_stats['hit_rate']
                )
                self.cache.clear()
            
            # If cache is nearly full, preemptively clear some entries
            elif cache_stats['size'] > cache_stats['max_size'] * 0.9:
                # Clear 20% of cache
                keys_to_remove = list(self.cache.cache.keys())[:int(cache_stats['size'] * 0.2)]
                for key in keys_to_remove:
                    self.cache.cache.pop(key, None)
                    self.cache.access_times.pop(key, None)
                
                logger.debug("Cache preemptively optimized")
                
        except Exception as e:
            logger.warning("Cache optimization failed", error=str(e))
    
    def _adapt_batch_sizes(self) -> None:
        """Adapt batch sizes based on performance history."""
        try:
            for model_type in ["text", "voice"]:
                history = self.performance_history[model_type]
                
                if len(history) < 10:
                    continue
                
                # Calculate average performance
                recent_times = list(history)[-10:]  # Last 10 measurements
                avg_time = np.mean(recent_times)
                
                max_allowed = (self.config.max_inference_time_text if model_type == "text" 
                              else self.config.max_inference_time_voice)
                
                current_batch_size = self.adaptive_batch_sizes[model_type]
                
                # If performance is good, try increasing batch size
                if avg_time < max_allowed * 0.5 and current_batch_size < 64:
                    new_batch_size = min(64, current_batch_size * 2)
                    self.adaptive_batch_sizes[model_type] = new_batch_size
                    logger.debug(
                        "Increased batch size",
                        model_type=model_type,
                        old_size=current_batch_size,
                        new_size=new_batch_size
                    )
                
                # If performance is poor, decrease batch size
                elif avg_time > max_allowed * 0.8 and current_batch_size > 1:
                    new_batch_size = max(1, current_batch_size // 2)
                    self.adaptive_batch_sizes[model_type] = new_batch_size
                    logger.debug(
                        "Decreased batch size",
                        model_type=model_type,
                        old_size=current_batch_size,
                        new_size=new_batch_size
                    )
                    
        except Exception as e:
            logger.warning("Batch size adaptation failed", error=str(e))
    
    def _optimize_gpu_allocation(self) -> None:
        """Optimize GPU memory allocation."""
        if not self.gpu_optimizer.gpu_available:
            return
        
        try:
            # Get current memory stats
            memory_allocated = torch.cuda.memory_allocated()
            memory_reserved = torch.cuda.memory_reserved()
            total_memory = torch.cuda.get_device_properties(0).total_memory
            
            utilization = memory_allocated / total_memory
            
            # If utilization is consistently low, we can be more aggressive with caching
            if utilization < 0.3 and self.cache:
                # Increase cache size if it's not at maximum
                if self.cache.max_size < 2000:
                    self.cache.max_size = min(2000, self.cache.max_size + 100)
                    logger.debug("Increased cache size", new_size=self.cache.max_size)
            
            # If utilization is high, be more conservative
            elif utilization > 0.7 and self.cache:
                if self.cache.max_size > 100:
                    self.cache.max_size = max(100, self.cache.max_size - 100)
                    # Clear excess entries
                    while len(self.cache.cache) > self.cache.max_size:
                        self.cache._evict_lru()
                    logger.debug("Decreased cache size", new_size=self.cache.max_size)
                    
        except Exception as e:
            logger.warning("GPU allocation optimization failed", error=str(e))
    
    def warmup_model(self, model: nn.Module, model_type: str) -> None:
        """
        Warm up model for optimal performance.
        
        Args:
            model: The neural network model to warm up
            model_type: Type of model ('text' or 'voice')
        """
        if model_type in self.model_warmup_cache:
            return  # Already warmed up
        
        try:
            logger.info(f"Warming up {model_type} model")
            
            # Move model to GPU if available
            model = self.gpu_optimizer.optimize_model_for_gpu(model)
            
            # Create dummy input based on model type
            if model_type == "text":
                # Dummy text input (batch_size=1, seq_len=100)
                dummy_input = torch.randint(0, 1000, (1, 100), device=self.gpu_optimizer.device)
            elif model_type == "voice":
                # Dummy voice input (batch_size=1, channels=1, height=128, width=100)
                dummy_input = torch.randn(1, 1, 128, 100, device=self.gpu_optimizer.device)
            else:
                logger.warning(f"Unknown model type for warmup: {model_type}")
                return
            
            # Perform several warmup inferences
            model.eval()
            with torch.no_grad():
                for _ in range(5):
                    _ = model(dummy_input)
            
            # Clear GPU cache after warmup
            if self.gpu_optimizer.gpu_available:
                torch.cuda.empty_cache()
            
            self.model_warmup_cache[model_type] = True
            logger.info(f"Model warmup completed for {model_type}")
            
        except Exception as e:
            logger.error(f"Model warmup failed for {model_type}", error=str(e))
    
    def get_optimization_recommendations(self) -> Dict[str, Any]:
        """
        Get performance optimization recommendations based on current metrics.
        
        Returns:
            Dictionary containing optimization recommendations
        """
        recommendations = {
            'timestamp': datetime.utcnow().isoformat(),
            'recommendations': []
        }
        
        try:
            # Analyze cache performance
            if self.cache:
                cache_stats = self.cache.get_stats()
                if cache_stats['hit_rate'] < 0.2 and cache_stats['total_requests'] > 50:
                    recommendations['recommendations'].append({
                        'type': 'cache_optimization',
                        'priority': 'medium',
                        'description': 'Cache hit rate is low. Consider reviewing caching strategy or input patterns.',
                        'current_hit_rate': cache_stats['hit_rate']
                    })
            
            # Analyze GPU utilization
            if self.gpu_optimizer.gpu_available:
                gpu_stats = self.gpu_optimizer.get_gpu_stats()
                if 'memory_utilization' in gpu_stats:
                    if gpu_stats['memory_utilization'] > 0.9:
                        recommendations['recommendations'].append({
                            'type': 'gpu_memory',
                            'priority': 'high',
                            'description': 'GPU memory utilization is very high. Consider reducing batch sizes or model complexity.',
                            'current_utilization': gpu_stats['memory_utilization']
                        })
                    elif gpu_stats['memory_utilization'] < 0.3:
                        recommendations['recommendations'].append({
                            'type': 'gpu_underutilization',
                            'priority': 'low',
                            'description': 'GPU memory utilization is low. Consider increasing batch sizes for better throughput.',
                            'current_utilization': gpu_stats['memory_utilization']
                        })
            
            # Analyze inference times
            for model_type in ["text", "voice"]:
                recent_metrics = [
                    m for m in self.inference_metrics[-100:]
                    if m.model_type == model_type
                ]
                
                if len(recent_metrics) > 10:
                    avg_time = np.mean([m.inference_time for m in recent_metrics])
                    max_allowed = (self.config.max_inference_time_text if model_type == "text" 
                                  else self.config.max_inference_time_voice)
                    
                    if avg_time > max_allowed * 0.8:
                        recommendations['recommendations'].append({
                            'type': 'inference_time',
                            'priority': 'high',
                            'description': f'{model_type.title()} model inference time is approaching SLA limits.',
                            'model_type': model_type,
                            'avg_time': avg_time,
                            'max_allowed': max_allowed
                        })
            
            # Check for performance alerts
            recent_alerts = [
                alert for alert in self.performance_alerts
                if (datetime.utcnow() - alert['timestamp']).total_seconds() < 3600
            ]
            
            if len(recent_alerts) > 5:
                recommendations['recommendations'].append({
                    'type': 'performance_alerts',
                    'priority': 'high',
                    'description': 'Multiple performance alerts in the last hour. System may need attention.',
                    'alert_count': len(recent_alerts)
                })
            
        except Exception as e:
            logger.error("Failed to generate optimization recommendations", error=str(e))
            recommendations['error'] = str(e)
        
        return recommendations
    
    async def optimized_inference(
        self,
        model: nn.Module,
        input_data: Any,
        model_type: str,
        use_cache: bool = True,
        use_batch: bool = False
    ) -> Dict[str, Any]:
        """
        Perform optimized model inference with monitoring.
        
        Args:
            model: The neural network model
            input_data: Input data for inference
            model_type: Type of model ('text' or 'voice')
            use_cache: Whether to use caching
            use_batch: Whether to use batch processing
            
        Returns:
            Dictionary containing inference results and performance metrics
        """
        start_time = time.time()
        cache_hit = False
        
        try:
            # Check cache first
            if use_cache and self.cache:
                cached_result = self.cache.get(model_type, input_data)
                if cached_result is not None:
                    cache_hit = True
                    inference_time = time.time() - start_time
                    
                    # Record metrics
                    await self._record_inference_metrics(
                        model_type=model_type,
                        input_data=input_data,
                        inference_time=inference_time,
                        cache_hit=True
                    )
                    
                    return {
                        'result': cached_result,
                        'inference_time': inference_time,
                        'cache_hit': True,
                        'gpu_used': False
                    }
            
            # Use batch processing if requested
            if use_batch and self.batch_processor:
                return await self._batch_inference(model, input_data, model_type)
            
            # Direct inference
            result = await self._direct_inference(model, input_data, model_type)
            
            # Cache result
            if use_cache and self.cache and not cache_hit:
                self.cache.put(model_type, input_data, result['result'])
            
            return result
            
        except Exception as e:
            logger.error("Optimized inference failed", error=str(e), model_type=model_type)
            raise
    
    async def _direct_inference(
        self,
        model: nn.Module,
        input_data: Any,
        model_type: str
    ) -> Dict[str, Any]:
        """Perform direct model inference with monitoring."""
        start_time = time.time()
        
        # Optimize model for GPU if available
        model = self.gpu_optimizer.optimize_model_for_gpu(model)
        
        # Prepare input data
        if isinstance(input_data, np.ndarray):
            input_tensor = torch.FloatTensor(input_data)
        elif isinstance(input_data, torch.Tensor):
            input_tensor = input_data
        else:
            raise ValueError(f"Unsupported input data type: {type(input_data)}")
        
        # Move to appropriate device
        input_tensor = input_tensor.to(self.gpu_optimizer.device)
        
        # Perform inference
        with torch.no_grad():
            if self.gpu_optimizer.gpu_available and hasattr(torch.cuda.amp, 'autocast'):
                with torch.cuda.amp.autocast():
                    output = model(input_tensor)
            else:
                output = model(input_tensor)
        
        # Convert output to CPU for further processing
        if isinstance(output, torch.Tensor):
            result = output.cpu().numpy()
        elif isinstance(output, dict):
            result = {k: v.cpu().numpy() if isinstance(v, torch.Tensor) else v 
                     for k, v in output.items()}
        else:
            result = output
        
        inference_time = time.time() - start_time
        
        # Record metrics
        await self._record_inference_metrics(
            model_type=model_type,
            input_data=input_data,
            inference_time=inference_time,
            cache_hit=False
        )
        
        # Check performance thresholds
        await self._check_performance_thresholds(model_type, inference_time)
        
        return {
            'result': result,
            'inference_time': inference_time,
            'cache_hit': False,
            'gpu_used': self.gpu_optimizer.gpu_available
        }
    
    async def _batch_inference(
        self,
        model: nn.Module,
        input_data: Any,
        model_type: str
    ) -> Dict[str, Any]:
        """Perform batch inference."""
        if not self.batch_processor:
            raise ValueError("Batch processing not enabled")
        
        import uuid
        request_id = str(uuid.uuid4())
        
        # Create batch request
        request = BatchRequest(
            request_id=request_id,
            model_type=model_type,
            input_data=input_data
        )
        
        # Add to batch queue
        self.batch_processor.add_request(request)
        
        # Wait for result
        result = self.batch_processor.get_result(request_id)
        
        if result is None:
            raise TimeoutError("Batch processing timeout")
        
        return {
            'result': result,
            'inference_time': 0.0,  # Batch processing time is handled separately
            'cache_hit': False,
            'gpu_used': self.gpu_optimizer.gpu_available,
            'batch_processed': True
        }
    
    async def _record_inference_metrics(
        self,
        model_type: str,
        input_data: Any,
        inference_time: float,
        cache_hit: bool
    ) -> None:
        """Record inference performance metrics."""
        if not self.config.performance_monitoring:
            return
        
        try:
            # Calculate input size
            if isinstance(input_data, (np.ndarray, torch.Tensor)):
                input_size = input_data.size if hasattr(input_data, 'size') else len(input_data)
            else:
                input_size = len(str(input_data))
            
            # Get system metrics
            cpu_usage = psutil.cpu_percent()
            memory_usage = psutil.virtual_memory().percent
            
            # Get GPU memory if available
            gpu_memory_used = None
            if self.gpu_optimizer.gpu_available:
                try:
                    gpu_memory_used = torch.cuda.memory_allocated() / 1024 / 1024  # MB
                except:
                    pass
            
            # Create metrics record
            metrics = InferenceMetrics(
                model_type=model_type,
                input_size=input_size,
                inference_time=inference_time,
                gpu_memory_used=gpu_memory_used,
                cpu_usage=cpu_usage,
                memory_usage=memory_usage,
                batch_size=1,  # For direct inference
                cache_hit=cache_hit,
                timestamp=datetime.utcnow()
            )
            
            # Store metrics
            with self._metrics_lock:
                self.inference_metrics.append(metrics)
                
                # Keep only recent metrics (last 1000)
                if len(self.inference_metrics) > 1000:
                    self.inference_metrics = self.inference_metrics[-1000:]
                
                # Update performance history for adaptive optimization
                if model_type in self.performance_history:
                    self.performance_history[model_type].append(inference_time)
            
            logger.debug(
                "Inference metrics recorded",
                model_type=model_type,
                inference_time=inference_time,
                cache_hit=cache_hit,
                gpu_memory_used=gpu_memory_used
            )
            
        except Exception as e:
            logger.warning("Failed to record inference metrics", error=str(e))
    
    async def _check_performance_thresholds(self, model_type: str, inference_time: float) -> None:
        """Check if inference time exceeds performance thresholds."""
        max_time = (self.config.max_inference_time_text if model_type == "text" 
                   else self.config.max_inference_time_voice)
        
        threshold = max_time * self.config.alert_threshold_multiplier
        
        if inference_time > threshold:
            alert = {
                'type': 'performance_threshold_exceeded',
                'model_type': model_type,
                'inference_time': inference_time,
                'threshold': threshold,
                'max_allowed': max_time,
                'timestamp': datetime.utcnow()
            }
            
            self.performance_alerts.append(alert)
            
            logger.warning(
                "Performance threshold exceeded",
                model_type=model_type,
                inference_time=inference_time,
                threshold=threshold
            )
    
    def get_performance_stats(self, model_type: Optional[str] = None) -> Dict[str, Any]:
        """Get comprehensive performance statistics."""
        with self._metrics_lock:
            if not self.inference_metrics:
                return {'no_data': True}
            
            # Filter metrics by model type if specified
            if model_type:
                filtered_metrics = [m for m in self.inference_metrics if m.model_type == model_type]
                if not filtered_metrics:
                    return {'no_data': True, 'model_type': model_type}
                
                # Return stats for specific model type
                times = [m.inference_time for m in filtered_metrics]
                max_time = (self.config.max_inference_time_text if model_type == "text" 
                           else self.config.max_inference_time_voice)
                
                return {
                    'model_type': model_type,
                    'total_inferences': len(filtered_metrics),
                    'avg_inference_time': np.mean(times),
                    'max_inference_time': np.max(times),
                    'min_inference_time': np.min(times),
                    'p95_inference_time': np.percentile(times, 95),
                    'p99_inference_time': np.percentile(times, 99),
                    'cache_hit_rate': sum(1 for m in filtered_metrics if m.cache_hit) / len(filtered_metrics),
                    'sla_compliance_rate': sum(1 for m in filtered_metrics if m.inference_time <= max_time) / len(filtered_metrics),
                    'sla_threshold': max_time,
                    'last_updated': datetime.utcnow().isoformat()
                }
            
            # Calculate statistics for all models
            text_metrics = [m for m in self.inference_metrics if m.model_type == "text"]
            voice_metrics = [m for m in self.inference_metrics if m.model_type == "voice"]
            
            stats = {
                'total_inferences': len(self.inference_metrics),
                'text_inferences': len(text_metrics),
                'voice_inferences': len(voice_metrics),
                'cache_stats': self.cache.get_stats() if self.cache else None,
                'gpu_stats': self.gpu_optimizer.get_gpu_stats(),
                'alerts_count': len(self.performance_alerts),
                'recent_alerts': self.performance_alerts[-10:] if self.performance_alerts else [],
                'adaptive_batch_sizes': self.adaptive_batch_sizes.copy(),
                'model_warmup_status': self.model_warmup_cache.copy(),
                'optimization_recommendations': self.get_optimization_recommendations(),
                'last_updated': datetime.utcnow().isoformat()
            }
            
            # Text performance stats
            if text_metrics:
                text_times = [m.inference_time for m in text_metrics]
                stats['text_performance'] = {
                    'avg_inference_time': np.mean(text_times),
                    'max_inference_time': np.max(text_times),
                    'min_inference_time': np.min(text_times),
                    'p95_inference_time': np.percentile(text_times, 95),
                    'p99_inference_time': np.percentile(text_times, 99),
                    'cache_hit_rate': sum(1 for m in text_metrics if m.cache_hit) / len(text_metrics),
                    'sla_compliance_rate': sum(1 for m in text_metrics if m.inference_time <= self.config.max_inference_time_text) / len(text_metrics),
                    'sla_threshold': self.config.max_inference_time_text
                }
            
            # Voice performance stats
            if voice_metrics:
                voice_times = [m.inference_time for m in voice_metrics]
                stats['voice_performance'] = {
                    'avg_inference_time': np.mean(voice_times),
                    'max_inference_time': np.max(voice_times),
                    'min_inference_time': np.min(voice_times),
                    'p95_inference_time': np.percentile(voice_times, 95),
                    'p99_inference_time': np.percentile(voice_times, 99),
                    'cache_hit_rate': sum(1 for m in voice_metrics if m.cache_hit) / len(voice_metrics),
                    'sla_compliance_rate': sum(1 for m in voice_metrics if m.inference_time <= self.config.max_inference_time_voice) / len(voice_metrics),
                    'sla_threshold': self.config.max_inference_time_voice
                }
            
            return stats
    
    def get_adaptive_batch_size(self, model_type: str) -> int:
        """
        Get the current adaptive batch size for a model type.
        
        Args:
            model_type: Type of model ('text' or 'voice')
            
        Returns:
            Current optimal batch size
        """
        return self.adaptive_batch_sizes.get(model_type, 1)
    
    def force_optimization(self, model_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Force performance optimization for all models or a specific model type.
        
        Args:
            model_type: Specific model type to optimize, or None for all
            
        Returns:
            Dictionary with optimization results
        """
        results = {
            'timestamp': datetime.utcnow().isoformat(),
            'optimizations_performed': []
        }
        
        try:
            model_types = [model_type] if model_type else ["text", "voice"]
            
            for mtype in model_types:
                if mtype in ["text", "voice"]:
                    self._trigger_performance_optimization(mtype)
                    results['optimizations_performed'].append(mtype)
            
            # Clear GPU cache
            if self.gpu_optimizer.gpu_available:
                torch.cuda.empty_cache()
                results['gpu_cache_cleared'] = True
            
            # Optimize cache
            if self.cache:
                self._optimize_cache()
                results['cache_optimized'] = True
            
            logger.info("Forced optimization completed", model_types=model_types)
            
        except Exception as e:
            logger.error("Forced optimization failed", error=str(e))
            results['error'] = str(e)
        
        return results
    
    def clear_cache(self) -> None:
        """Clear model cache."""
        if self.cache:
            self.cache.clear()
            logger.info("Model cache cleared")
    
    def clear_gpu_cache(self) -> None:
        """Clear GPU memory cache."""
        self.gpu_optimizer.clear_gpu_cache()
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return self.cache.get_stats() if self.cache else {'caching_disabled': True}
    
    def get_gpu_stats(self) -> Dict[str, Any]:
        """Get GPU statistics."""
        return self.gpu_optimizer.get_gpu_stats()
    
    def optimize_performance(self) -> Dict[str, Any]:
        """
        Perform comprehensive performance optimization.
        
        Returns:
            Dict with optimization results
        """
        results = {
            'timestamp': datetime.utcnow().isoformat(),
            'optimizations_applied': [],
            'performance_before': {},
            'performance_after': {}
        }
        
        try:
            # Get baseline performance
            results['performance_before'] = self.get_performance_stats()
            
            # 1. Clear caches
            if self.cache:
                cache_size_before = len(self.cache.cache)
                self.cache.clear()
                results['optimizations_applied'].append(f'Cleared cache ({cache_size_before} entries)')
            
            # 2. Clear GPU cache
            if self.gpu_optimizer.gpu_available:
                self.gpu_optimizer.clear_gpu_cache()
                results['optimizations_applied'].append('Cleared GPU cache')
            
            # 3. Reset adaptive batch sizes to optimal defaults
            self.adaptive_batch_sizes = {'text': 16, 'voice': 8}
            results['optimizations_applied'].append('Reset adaptive batch sizes')
            
            # 4. Optimize GPU settings
            if self.gpu_optimizer.gpu_available:
                self.gpu_optimizer._setup_gpu_optimization()
                results['optimizations_applied'].append('Optimized GPU settings')
            
            # 5. Clear old performance alerts
            alerts_cleared = len(self.performance_alerts)
            self.performance_alerts = []
            if alerts_cleared > 0:
                results['optimizations_applied'].append(f'Cleared {alerts_cleared} performance alerts')
            
            # Wait a moment for optimizations to take effect
            import time
            time.sleep(1)
            
            # Get performance after optimization
            results['performance_after'] = self.get_performance_stats()
            
            logger.info(
                "Performance optimization completed",
                optimizations_count=len(results['optimizations_applied'])
            )
            
            return results
            
        except Exception as e:
            logger.error("Performance optimization failed", error=str(e))
            results['error'] = str(e)
            return results


@dataclass
class MonitoringResult:
    """Result of performance monitoring."""
    inference_time: float
    cache_hit: bool
    gpu_memory_used: Optional[float]
    cpu_usage: float
    memory_usage: float
    sla_compliant: bool


async def monitor_model_inference(
    model_type: str,
    inference_func: callable,
    input_data: Any,
    use_cache: bool = True,
    use_batch: bool = False
) -> Tuple[Any, MonitoringResult]:
    """
    Monitor model inference with performance optimization.
    
    This function provides a unified interface for monitoring and optimizing
    model inference across text and voice analysis services.
    
    Args:
        model_type: Type of model ('text' or 'voice')
        inference_func: Function to perform the actual inference
        input_data: Input data for inference
        use_cache: Whether to use caching
        use_batch: Whether to use batch processing
        
    Returns:
        Tuple of (inference_result, monitoring_metrics)
    """
    performance_service = get_performance_service()
    start_time = time.time()
    cache_hit = False
    
    try:
        # Check cache first if enabled
        if use_cache and performance_service.cache:
            cached_result = performance_service.cache.get(model_type, input_data)
            if cached_result is not None:
                cache_hit = True
                inference_time = time.time() - start_time
                
                # Get system metrics
                cpu_usage = psutil.cpu_percent()
                memory_usage = psutil.virtual_memory().percent
                gpu_memory_used = None
                
                if performance_service.gpu_optimizer.gpu_available:
                    try:
                        gpu_memory_used = torch.cuda.memory_allocated() / 1024**3  # GB
                    except:
                        pass
                
                # Determine SLA compliance
                max_time = (performance_service.config.max_inference_time_text 
                           if model_type == "text" 
                           else performance_service.config.max_inference_time_voice)
                sla_compliant = inference_time <= max_time
                
                # Record metrics
                await performance_service._record_inference_metrics(
                    model_type=model_type,
                    input_data=input_data,
                    inference_time=inference_time,
                    cache_hit=True
                )
                
                monitoring_result = MonitoringResult(
                    inference_time=inference_time,
                    cache_hit=True,
                    gpu_memory_used=gpu_memory_used,
                    cpu_usage=cpu_usage,
                    memory_usage=memory_usage,
                    sla_compliant=sla_compliant
                )
                
                return cached_result, monitoring_result
        
        # Perform actual inference
        result = inference_func(input_data)
        inference_time = time.time() - start_time
        
        # Get system metrics
        cpu_usage = psutil.cpu_percent()
        memory_usage = psutil.virtual_memory().percent
        gpu_memory_used = None
        
        if performance_service.gpu_optimizer.gpu_available:
            try:
                gpu_memory_used = torch.cuda.memory_allocated() / 1024**3  # GB
            except:
                pass
        
        # Cache result if enabled
        if use_cache and performance_service.cache and not cache_hit:
            performance_service.cache.put(model_type, input_data, result)
        
        # Determine SLA compliance
        max_time = (performance_service.config.max_inference_time_text 
                   if model_type == "text" 
                   else performance_service.config.max_inference_time_voice)
        sla_compliant = inference_time <= max_time
        
        # Record metrics
        await performance_service._record_inference_metrics(
            model_type=model_type,
            input_data=input_data,
            inference_time=inference_time,
            cache_hit=False
        )
        
        # Check performance thresholds
        await performance_service._check_performance_thresholds(model_type, inference_time)
        
        monitoring_result = MonitoringResult(
            inference_time=inference_time,
            cache_hit=False,
            gpu_memory_used=gpu_memory_used,
            cpu_usage=cpu_usage,
            memory_usage=memory_usage,
            sla_compliant=sla_compliant
        )
        
        return result, monitoring_result
        
    except Exception as e:
        logger.error("Model inference monitoring failed", error=str(e), model_type=model_type)
        
        # Return error result with basic monitoring
        inference_time = time.time() - start_time
        monitoring_result = MonitoringResult(
            inference_time=inference_time,
            cache_hit=False,
            gpu_memory_used=None,
            cpu_usage=0.0,
            memory_usage=0.0,
            sla_compliant=False
        )
        
        raise


# Global performance service instance
_performance_service: Optional[ModelPerformanceService] = None


def get_performance_service() -> ModelPerformanceService:
    """Get or create the global performance service instance."""
    global _performance_service
    
    if _performance_service is None:
        config = PerformanceConfig(
            enable_gpu=settings.USE_GPU,
            max_inference_time_text=5.0,
            max_inference_time_voice=10.0
        )
        _performance_service = ModelPerformanceService(config)
    
    return _performance_service


def clear_performance_service() -> None:
    """Clear the global performance service instance."""
    global _performance_service
    _performance_service = None