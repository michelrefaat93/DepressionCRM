"""
Performance Optimization Module for Depression Analysis CRM.

This module provides comprehensive performance optimization capabilities including
advanced inference time monitoring, GPU utilization optimization, intelligent
model caching, and adaptive batch processing for both text and voice analysis models.

Implements Requirements 5.6, 5.10, 8.8 - Model performance optimization
"""

import asyncio
import time
import threading
from typing import Dict, Any, List, Optional, Tuple, Callable
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from concurrent.futures import ThreadPoolExecutor, as_completed
import psutil
import structlog
from collections import defaultdict, deque
import json

from app.core.config import settings
from app.services.model_performance_service import (
    ModelPerformanceService, 
    PerformanceConfig,
    get_performance_service
)
from app.services.model_service import get_model_service, ModelType

logger = structlog.get_logger()


@dataclass
class OptimizationMetrics:
    """Metrics for performance optimization."""
    timestamp: datetime
    model_type: str
    optimization_type: str
    before_metrics: Dict[str, float]
    after_metrics: Dict[str, float]
    improvement_percentage: float
    success: bool
    details: Dict[str, Any]


@dataclass
class PerformanceTarget:
    """Performance targets for optimization."""
    max_inference_time_text: float = 5.0  # seconds
    max_inference_time_voice: float = 10.0  # seconds
    target_gpu_utilization: float = 0.7  # 70%
    target_cache_hit_rate: float = 0.3  # 30%
    max_memory_usage: float = 0.8  # 80%
    min_throughput_text: float = 10.0  # requests per second
    min_throughput_voice: float = 5.0  # requests per second


class AdvancedPerformanceOptimizer:
    """
    Advanced performance optimizer with intelligent adaptation and monitoring.
    
    Provides comprehensive optimization strategies including:
    - Dynamic batch size adjustment
    - Intelligent model caching
    - GPU memory optimization
    - Inference pipeline optimization
    - Performance degradation detection and recovery
    """
    
    def __init__(self, targets: Optional[PerformanceTarget] = None):
        self.targets = targets or PerformanceTarget()
        self.performance_service = get_performance_service()
        self.model_service = get_model_service()
        
        # Optimization history
        self.optimization_history: List[OptimizationMetrics] = []
        self.last_optimization: Dict[str, datetime] = {}
        
        # Performance monitoring
        self.performance_monitor_active = False
        self.optimization_thread: Optional[threading.Thread] = None
        
        # Advanced optimization features
        self.adaptive_strategies = {
            'dynamic_batching': True,
            'memory_optimization': True,
            'cache_optimization': True,
            'gpu_optimization': True,
            'pipeline_optimization': True
        }
        
        # Performance baselines
        self.performance_baselines: Dict[str, Dict[str, float]] = {
            'text': {},
            'voice': {}
        }
        
        logger.info(
            "Advanced performance optimizer initialized",
            targets=asdict(self.targets),
            strategies=self.adaptive_strategies
        )
    
    def start_continuous_optimization(self) -> None:
        """Start continuous performance optimization in background."""
        if self.performance_monitor_active:
            logger.warning("Performance optimization already active")
            return
        
        self.performance_monitor_active = True
        self.optimization_thread = threading.Thread(
            target=self._optimization_loop,
            daemon=True
        )
        self.optimization_thread.start()
        
        logger.info("Continuous performance optimization started")
    
    def stop_continuous_optimization(self) -> None:
        """Stop continuous performance optimization."""
        self.performance_monitor_active = False
        if self.optimization_thread:
            self.optimization_thread.join(timeout=5.0)
        
        logger.info("Continuous performance optimization stopped")
    
    def _optimization_loop(self) -> None:
        """Main optimization loop running in background."""
        while self.performance_monitor_active:
            try:
                # Run optimization cycle
                self._run_optimization_cycle()
                
                # Wait before next cycle (5 minutes)
                time.sleep(300)
                
            except Exception as e:
                logger.error("Optimization loop error", error=str(e))
                time.sleep(60)  # Wait longer on error
    
    def _run_optimization_cycle(self) -> None:
        """Run a complete optimization cycle."""
        logger.debug("Starting optimization cycle")
        
        # Get current performance stats
        stats = self.performance_service.get_performance_stats()
        
        if stats.get('no_data'):
            logger.debug("No performance data available, skipping optimization")
            return
        
        # Analyze performance for each model type
        for model_type in ['text', 'voice']:
            if f'{model_type}_performance' in stats:
                self._optimize_model_type(model_type, stats[f'{model_type}_performance'])
        
        # Global optimizations
        self._optimize_gpu_usage()
        self._optimize_cache_performance()
        self._optimize_memory_usage()
        
        logger.debug("Optimization cycle completed")
    
    def _optimize_model_type(self, model_type: str, performance_stats: Dict[str, Any]) -> None:
        """Optimize performance for a specific model type."""
        try:
            # Check if optimization is needed
            max_time = (self.targets.max_inference_time_text if model_type == 'text' 
                       else self.targets.max_inference_time_voice)
            
            avg_time = performance_stats.get('avg_inference_time', 0)
            sla_compliance = performance_stats.get('sla_compliance_rate', 1.0)
            
            # Skip if performance is good
            if avg_time < max_time * 0.7 and sla_compliance > 0.95:
                return
            
            logger.info(
                "Performance optimization needed",
                model_type=model_type,
                avg_time=avg_time,
                max_time=max_time,
                sla_compliance=sla_compliance
            )
            
            # Apply optimizations
            optimizations_applied = []
            
            # 1. Dynamic batch size optimization
            if self.adaptive_strategies['dynamic_batching']:
                if self._optimize_batch_size(model_type, performance_stats):
                    optimizations_applied.append('batch_size')
            
            # 2. Cache optimization
            if self.adaptive_strategies['cache_optimization']:
                if self._optimize_cache_for_model(model_type, performance_stats):
                    optimizations_applied.append('cache')
            
            # 3. Pipeline optimization
            if self.adaptive_strategies['pipeline_optimization']:
                if self._optimize_inference_pipeline(model_type):
                    optimizations_applied.append('pipeline')
            
            if optimizations_applied:
                logger.info(
                    "Optimizations applied",
                    model_type=model_type,
                    optimizations=optimizations_applied
                )
                
        except Exception as e:
            logger.error("Model type optimization failed", model_type=model_type, error=str(e))
    
    def _optimize_batch_size(self, model_type: str, performance_stats: Dict[str, Any]) -> bool:
        """Optimize batch size for a model type."""
        try:
            current_batch_size = self.performance_service.get_adaptive_batch_size(model_type)
            avg_time = performance_stats.get('avg_inference_time', 0)
            max_time = (self.targets.max_inference_time_text if model_type == 'text' 
                       else self.targets.max_inference_time_voice)
            
            # If inference time is too high, reduce batch size
            if avg_time > max_time * 0.8 and current_batch_size > 1:
                new_batch_size = max(1, current_batch_size // 2)
                self.performance_service.adaptive_batch_sizes[model_type] = new_batch_size
                
                logger.info(
                    "Reduced batch size for performance",
                    model_type=model_type,
                    old_size=current_batch_size,
                    new_size=new_batch_size
                )
                return True
            
            # If performance is good and GPU has capacity, try increasing batch size
            elif avg_time < max_time * 0.5 and current_batch_size < 64:
                gpu_stats = self.performance_service.get_gpu_stats()
                if gpu_stats.get('memory_utilization', 1.0) < 0.6:  # GPU has capacity
                    new_batch_size = min(64, current_batch_size * 2)
                    self.performance_service.adaptive_batch_sizes[model_type] = new_batch_size
                    
                    logger.info(
                        "Increased batch size for throughput",
                        model_type=model_type,
                        old_size=current_batch_size,
                        new_size=new_batch_size
                    )
                    return True
            
            return False
            
        except Exception as e:
            logger.error("Batch size optimization failed", model_type=model_type, error=str(e))
            return False
    
    def _optimize_cache_for_model(self, model_type: str, performance_stats: Dict[str, Any]) -> bool:
        """Optimize cache settings for a specific model type."""
        try:
            cache_hit_rate = performance_stats.get('cache_hit_rate', 0)
            
            # If cache hit rate is very low, clear cache to prevent memory waste
            if cache_hit_rate < 0.05 and self.performance_service.cache:
                # Clear cache entries for this model type
                keys_to_remove = [
                    key for key in self.performance_service.cache.cache.keys()
                    if key.startswith(model_type)
                ]
                
                for key in keys_to_remove:
                    self.performance_service.cache.cache.pop(key, None)
                    self.performance_service.cache.access_times.pop(key, None)
                
                logger.info(
                    "Cleared low-performing cache entries",
                    model_type=model_type,
                    entries_removed=len(keys_to_remove),
                    hit_rate=cache_hit_rate
                )
                return True
            
            return False
            
        except Exception as e:
            logger.error("Cache optimization failed", model_type=model_type, error=str(e))
            return False
    
    def _optimize_inference_pipeline(self, model_type: str) -> bool:
        """Optimize inference pipeline for a model type."""
        try:
            # Get latest model for this type
            latest_model = self.model_service.get_latest_model(
                ModelType.TEXT_ANALYSIS if model_type == 'text' else ModelType.VOICE_ANALYSIS
            )
            
            if not latest_model:
                return False
            
            # Warm up model if not already done
            if model_type not in self.performance_service.model_warmup_cache:
                model = self.model_service.get_model(latest_model.model_id)
                if model:
                    self.performance_service.warmup_model(model, model_type)
                    logger.info("Model warmed up for optimization", model_type=model_type)
                    return True
            
            return False
            
        except Exception as e:
            logger.error("Pipeline optimization failed", model_type=model_type, error=str(e))
            return False
    
    def _optimize_gpu_usage(self) -> None:
        """Optimize GPU usage across all models."""
        try:
            if not self.performance_service.gpu_optimizer.gpu_available:
                return
            
            gpu_stats = self.performance_service.get_gpu_stats()
            memory_utilization = gpu_stats.get('memory_utilization', 0)
            
            # If GPU memory utilization is too high, clear cache and reduce batch sizes
            if memory_utilization > 0.9:
                logger.warning("High GPU memory utilization detected", utilization=memory_utilization)
                
                # Clear GPU cache
                self.performance_service.clear_gpu_cache()
                
                # Reduce batch sizes for all model types
                for model_type in ['text', 'voice']:
                    current_size = self.performance_service.adaptive_batch_sizes.get(model_type, 1)
                    if current_size > 1:
                        new_size = max(1, current_size // 2)
                        self.performance_service.adaptive_batch_sizes[model_type] = new_size
                        logger.info(
                            "Reduced batch size due to GPU memory pressure",
                            model_type=model_type,
                            old_size=current_size,
                            new_size=new_size
                        )
            
            # If GPU utilization is very low, we might increase cache size
            elif memory_utilization < 0.3 and self.performance_service.cache:
                if self.performance_service.cache.max_size < 2000:
                    self.performance_service.cache.max_size = min(
                        2000, 
                        self.performance_service.cache.max_size + 200
                    )
                    logger.debug(
                        "Increased cache size due to low GPU utilization",
                        new_size=self.performance_service.cache.max_size
                    )
                    
        except Exception as e:
            logger.error("GPU optimization failed", error=str(e))
    
    def _optimize_cache_performance(self) -> None:
        """Optimize overall cache performance."""
        try:
            if not self.performance_service.cache:
                return
            
            cache_stats = self.performance_service.get_cache_stats()
            
            # If cache is nearly full but hit rate is good, consider increasing size
            if (cache_stats['size'] > cache_stats['max_size'] * 0.9 and 
                cache_stats['hit_rate'] > 0.3 and 
                cache_stats['max_size'] < 3000):
                
                self.performance_service.cache.max_size = min(
                    3000, 
                    cache_stats['max_size'] + 500
                )
                logger.info(
                    "Increased cache size due to good performance",
                    old_size=cache_stats['max_size'],
                    new_size=self.performance_service.cache.max_size,
                    hit_rate=cache_stats['hit_rate']
                )
            
            # If hit rate is consistently low, reduce cache size to save memory
            elif cache_stats['hit_rate'] < 0.1 and cache_stats['total_requests'] > 100:
                if cache_stats['max_size'] > 200:
                    self.performance_service.cache.max_size = max(
                        200, 
                        cache_stats['max_size'] - 300
                    )
                    
                    # Clear excess entries
                    while len(self.performance_service.cache.cache) > self.performance_service.cache.max_size:
                        self.performance_service.cache._evict_lru()
                    
                    logger.info(
                        "Reduced cache size due to poor performance",
                        old_size=cache_stats['max_size'],
                        new_size=self.performance_service.cache.max_size,
                        hit_rate=cache_stats['hit_rate']
                    )
                    
        except Exception as e:
            logger.error("Cache performance optimization failed", error=str(e))
    
    def _optimize_memory_usage(self) -> None:
        """Optimize system memory usage."""
        try:
            memory_info = psutil.virtual_memory()
            memory_usage = memory_info.percent / 100.0
            
            # If system memory usage is high, be more aggressive with cleanup
            if memory_usage > 0.85:
                logger.warning("High system memory usage detected", usage=memory_usage)
                
                # Clear model cache
                if self.performance_service.cache:
                    # Clear 50% of cache
                    cache_size = len(self.performance_service.cache.cache)
                    keys_to_remove = list(self.performance_service.cache.cache.keys())[:cache_size//2]
                    
                    for key in keys_to_remove:
                        self.performance_service.cache.cache.pop(key, None)
                        self.performance_service.cache.access_times.pop(key, None)
                    
                    logger.info("Cleared cache due to memory pressure", entries_removed=len(keys_to_remove))
                
                # Clear GPU cache if available
                if self.performance_service.gpu_optimizer.gpu_available:
                    self.performance_service.clear_gpu_cache()
                    
        except Exception as e:
            logger.error("Memory optimization failed", error=str(e))
    
    async def optimize_for_workload(
        self, 
        workload_type: str, 
        expected_load: Dict[str, int]
    ) -> Dict[str, Any]:
        """
        Optimize system for a specific workload pattern.
        
        Args:
            workload_type: Type of workload ('batch', 'realtime', 'mixed')
            expected_load: Expected load per model type {'text': 100, 'voice': 50}
            
        Returns:
            Dict with optimization results
        """
        try:
            logger.info(
                "Optimizing for workload",
                workload_type=workload_type,
                expected_load=expected_load
            )
            
            optimization_results = {
                'workload_type': workload_type,
                'expected_load': expected_load,
                'optimizations_applied': [],
                'timestamp': datetime.utcnow().isoformat()
            }
            
            # Batch workload optimization
            if workload_type == 'batch':
                # Increase batch sizes for better throughput
                for model_type, load in expected_load.items():
                    if load > 50:  # High load expected
                        optimal_batch_size = min(64, max(16, load // 10))
                        self.performance_service.adaptive_batch_sizes[model_type] = optimal_batch_size
                        optimization_results['optimizations_applied'].append(
                            f"Set {model_type} batch size to {optimal_batch_size}"
                        )
                
                # Increase cache size for batch processing
                if self.performance_service.cache:
                    self.performance_service.cache.max_size = 3000
                    optimization_results['optimizations_applied'].append("Increased cache size for batch processing")
            
            # Real-time workload optimization
            elif workload_type == 'realtime':
                # Reduce batch sizes for lower latency
                for model_type in expected_load.keys():
                    self.performance_service.adaptive_batch_sizes[model_type] = 1
                    optimization_results['optimizations_applied'].append(
                        f"Set {model_type} batch size to 1 for low latency"
                    )
                
                # Optimize cache for quick access
                if self.performance_service.cache:
                    self.performance_service.cache.max_size = 1000
                    optimization_results['optimizations_applied'].append("Optimized cache size for real-time access")
            
            # Mixed workload optimization
            elif workload_type == 'mixed':
                # Balanced approach
                for model_type, load in expected_load.items():
                    optimal_batch_size = min(32, max(4, load // 20))
                    self.performance_service.adaptive_batch_sizes[model_type] = optimal_batch_size
                    optimization_results['optimizations_applied'].append(
                        f"Set {model_type} batch size to {optimal_batch_size} for mixed workload"
                    )
            
            # Warm up models for expected workload
            for model_type in expected_load.keys():
                if model_type not in self.performance_service.model_warmup_cache:
                    # Get model and warm it up
                    model_enum = ModelType.TEXT_ANALYSIS if model_type == 'text' else ModelType.VOICE_ANALYSIS
                    latest_model = self.model_service.get_latest_model(model_enum)
                    
                    if latest_model:
                        model = self.model_service.get_model(latest_model.model_id)
                        if model:
                            self.performance_service.warmup_model(model, model_type)
                            optimization_results['optimizations_applied'].append(f"Warmed up {model_type} model")
            
            logger.info(
                "Workload optimization completed",
                workload_type=workload_type,
                optimizations=len(optimization_results['optimizations_applied'])
            )
            
            return optimization_results
            
        except Exception as e:
            logger.error("Workload optimization failed", error=str(e))
            return {
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }
    
    def get_optimization_recommendations(self) -> Dict[str, Any]:
        """
        Get intelligent optimization recommendations based on current performance.
        
        Returns:
            Dict with detailed optimization recommendations
        """
        try:
            stats = self.performance_service.get_performance_stats()
            recommendations = {
                'timestamp': datetime.utcnow().isoformat(),
                'recommendations': [],
                'priority_actions': [],
                'performance_summary': {}
            }
            
            if stats.get('no_data'):
                recommendations['recommendations'].append({
                    'type': 'no_data',
                    'priority': 'info',
                    'description': 'No performance data available yet. Run some analyses to get recommendations.'
                })
                return recommendations
            
            # Analyze text performance
            if 'text_performance' in stats:
                text_perf = stats['text_performance']
                self._analyze_model_performance('text', text_perf, recommendations)
            
            # Analyze voice performance
            if 'voice_performance' in stats:
                voice_perf = stats['voice_performance']
                self._analyze_model_performance('voice', voice_perf, recommendations)
            
            # Analyze GPU performance
            if stats.get('gpu_stats', {}).get('gpu_available'):
                self._analyze_gpu_performance(stats['gpu_stats'], recommendations)
            
            # Analyze cache performance
            if stats.get('cache_stats'):
                self._analyze_cache_performance(stats['cache_stats'], recommendations)
            
            # Generate priority actions
            high_priority = [r for r in recommendations['recommendations'] if r['priority'] == 'high']
            if high_priority:
                recommendations['priority_actions'] = high_priority[:3]  # Top 3 high priority
            
            # Performance summary
            recommendations['performance_summary'] = {
                'total_inferences': stats.get('total_inferences', 0),
                'text_sla_compliance': stats.get('text_performance', {}).get('sla_compliance_rate', 0),
                'voice_sla_compliance': stats.get('voice_performance', {}).get('sla_compliance_rate', 0),
                'cache_hit_rate': stats.get('cache_stats', {}).get('hit_rate', 0),
                'gpu_utilization': stats.get('gpu_stats', {}).get('memory_utilization', 0)
            }
            
            return recommendations
            
        except Exception as e:
            logger.error("Failed to generate optimization recommendations", error=str(e))
            return {
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }
    
    def _analyze_model_performance(
        self, 
        model_type: str, 
        performance: Dict[str, Any], 
        recommendations: Dict[str, Any]
    ) -> None:
        """Analyze performance for a specific model type and add recommendations."""
        max_time = (self.targets.max_inference_time_text if model_type == 'text' 
                   else self.targets.max_inference_time_voice)
        
        avg_time = performance.get('avg_inference_time', 0)
        sla_compliance = performance.get('sla_compliance_rate', 1.0)
        cache_hit_rate = performance.get('cache_hit_rate', 0)
        
        # Inference time analysis
        if avg_time > max_time * 0.8:
            recommendations['recommendations'].append({
                'type': 'inference_time',
                'priority': 'high',
                'model_type': model_type,
                'description': f'{model_type.title()} inference time ({avg_time:.2f}s) is approaching SLA limit ({max_time}s)',
                'suggested_actions': [
                    'Reduce batch size',
                    'Clear model cache',
                    'Check GPU memory usage',
                    'Consider model optimization'
                ],
                'current_value': avg_time,
                'target_value': max_time
            })
        
        # SLA compliance analysis
        if sla_compliance < 0.9:
            recommendations['recommendations'].append({
                'type': 'sla_compliance',
                'priority': 'high',
                'model_type': model_type,
                'description': f'{model_type.title()} SLA compliance ({sla_compliance:.1%}) is below target (90%)',
                'suggested_actions': [
                    'Optimize inference pipeline',
                    'Increase GPU resources',
                    'Review model architecture',
                    'Implement request queuing'
                ],
                'current_value': sla_compliance,
                'target_value': 0.9
            })
        
        # Cache performance analysis
        if cache_hit_rate < 0.2:
            recommendations['recommendations'].append({
                'type': 'cache_performance',
                'priority': 'medium',
                'model_type': model_type,
                'description': f'{model_type.title()} cache hit rate ({cache_hit_rate:.1%}) is low',
                'suggested_actions': [
                    'Review caching strategy',
                    'Increase cache size',
                    'Analyze input patterns',
                    'Implement smarter cache keys'
                ],
                'current_value': cache_hit_rate,
                'target_value': 0.3
            })
    
    def _analyze_gpu_performance(self, gpu_stats: Dict[str, Any], recommendations: Dict[str, Any]) -> None:
        """Analyze GPU performance and add recommendations."""
        memory_utilization = gpu_stats.get('memory_utilization', 0)
        
        if memory_utilization > 0.9:
            recommendations['recommendations'].append({
                'type': 'gpu_memory',
                'priority': 'high',
                'description': f'GPU memory utilization ({memory_utilization:.1%}) is very high',
                'suggested_actions': [
                    'Reduce batch sizes',
                    'Clear GPU cache',
                    'Optimize model architecture',
                    'Consider model quantization'
                ],
                'current_value': memory_utilization,
                'target_value': 0.8
            })
        elif memory_utilization < 0.3:
            recommendations['recommendations'].append({
                'type': 'gpu_underutilization',
                'priority': 'low',
                'description': f'GPU memory utilization ({memory_utilization:.1%}) is low',
                'suggested_actions': [
                    'Increase batch sizes',
                    'Increase cache size',
                    'Consider parallel processing',
                    'Optimize throughput'
                ],
                'current_value': memory_utilization,
                'target_value': 0.7
            })
    
    def _analyze_cache_performance(self, cache_stats: Dict[str, Any], recommendations: Dict[str, Any]) -> None:
        """Analyze cache performance and add recommendations."""
        hit_rate = cache_stats.get('hit_rate', 0)
        size = cache_stats.get('size', 0)
        max_size = cache_stats.get('max_size', 1000)
        
        if hit_rate < 0.1 and cache_stats.get('total_requests', 0) > 100:
            recommendations['recommendations'].append({
                'type': 'cache_efficiency',
                'priority': 'medium',
                'description': f'Cache hit rate ({hit_rate:.1%}) is very low',
                'suggested_actions': [
                    'Review cache key generation',
                    'Analyze input patterns',
                    'Consider cache warming',
                    'Reduce cache size to save memory'
                ],
                'current_value': hit_rate,
                'target_value': 0.3
            })
        
        if size > max_size * 0.9:
            recommendations['recommendations'].append({
                'type': 'cache_capacity',
                'priority': 'low',
                'description': f'Cache is nearly full ({size}/{max_size})',
                'suggested_actions': [
                    'Increase cache size if memory allows',
                    'Implement better eviction policy',
                    'Monitor cache performance',
                    'Consider cache partitioning'
                ],
                'current_value': size / max_size,
                'target_value': 0.8
            })
    
    def force_comprehensive_optimization(self) -> Dict[str, Any]:
        """
        Force a comprehensive optimization of all system components.
        
        Returns:
            Dict with optimization results
        """
        try:
            logger.info("Starting comprehensive performance optimization")
            
            results = {
                'timestamp': datetime.utcnow().isoformat(),
                'optimizations_performed': [],
                'performance_before': {},
                'performance_after': {},
                'success': True
            }
            
            # Get baseline performance
            results['performance_before'] = self.performance_service.get_performance_stats()
            
            # 1. Clear all caches
            self.performance_service.clear_cache()
            self.performance_service.clear_gpu_cache()
            results['optimizations_performed'].append('Cleared all caches')
            
            # 2. Reset adaptive batch sizes to optimal defaults
            self.performance_service.adaptive_batch_sizes = {
                'text': 16,
                'voice': 8
            }
            results['optimizations_performed'].append('Reset adaptive batch sizes')
            
            # 3. Optimize GPU settings
            if self.performance_service.gpu_optimizer.gpu_available:
                self.performance_service.gpu_optimizer._setup_gpu_optimization()
                results['optimizations_performed'].append('Optimized GPU settings')
            
            # 4. Warm up models
            for model_type in ['text', 'voice']:
                model_enum = ModelType.TEXT_ANALYSIS if model_type == 'text' else ModelType.VOICE_ANALYSIS
                latest_model = self.model_service.get_latest_model(model_enum)
                
                if latest_model:
                    model = self.model_service.get_model(latest_model.model_id)
                    if model:
                        self.performance_service.warmup_model(model, model_type)
                        results['optimizations_performed'].append(f'Warmed up {model_type} model')
            
            # 5. Reset cache to optimal size
            if self.performance_service.cache:
                self.performance_service.cache.max_size = 1500  # Balanced size
                results['optimizations_performed'].append('Reset cache to optimal size')
            
            # Wait a moment for optimizations to take effect
            time.sleep(2)
            
            # Get performance after optimization
            results['performance_after'] = self.performance_service.get_performance_stats()
            
            logger.info(
                "Comprehensive optimization completed",
                optimizations_count=len(results['optimizations_performed'])
            )
            
            return results
            
        except Exception as e:
            logger.error("Comprehensive optimization failed", error=str(e))
            return {
                'timestamp': datetime.utcnow().isoformat(),
                'success': False,
                'error': str(e)
            }
    
    def get_performance_report(self) -> Dict[str, Any]:
        """
        Generate a comprehensive performance report.
        
        Returns:
            Dict with detailed performance analysis
        """
        try:
            stats = self.performance_service.get_performance_stats()
            
            report = {
                'timestamp': datetime.utcnow().isoformat(),
                'summary': {},
                'detailed_metrics': {},
                'optimization_history': self.optimization_history[-10:],  # Last 10 optimizations
                'recommendations': self.get_optimization_recommendations(),
                'system_health': {}
            }
            
            # Summary
            if not stats.get('no_data'):
                report['summary'] = {
                    'total_inferences': stats.get('total_inferences', 0),
                    'text_avg_time': stats.get('text_performance', {}).get('avg_inference_time', 0),
                    'voice_avg_time': stats.get('voice_performance', {}).get('avg_inference_time', 0),
                    'text_sla_compliance': stats.get('text_performance', {}).get('sla_compliance_rate', 0),
                    'voice_sla_compliance': stats.get('voice_performance', {}).get('sla_compliance_rate', 0),
                    'cache_hit_rate': stats.get('cache_stats', {}).get('hit_rate', 0),
                    'gpu_utilization': stats.get('gpu_stats', {}).get('memory_utilization', 0)
                }
            
            # Detailed metrics
            report['detailed_metrics'] = stats
            
            # System health
            report['system_health'] = {
                'memory_usage': psutil.virtual_memory().percent,
                'cpu_usage': psutil.cpu_percent(),
                'gpu_available': stats.get('gpu_stats', {}).get('gpu_available', False),
                'optimization_active': self.performance_monitor_active,
                'last_optimization': max(self.last_optimization.values()) if self.last_optimization else None
            }
            
            return report
            
        except Exception as e:
            logger.error("Failed to generate performance report", error=str(e))
            return {
                'timestamp': datetime.utcnow().isoformat(),
                'error': str(e)
            }


# Global optimizer instance
_performance_optimizer: Optional[AdvancedPerformanceOptimizer] = None


def get_performance_optimizer() -> AdvancedPerformanceOptimizer:
    """Get or create the global performance optimizer instance."""
    global _performance_optimizer
    
    if _performance_optimizer is None:
        _performance_optimizer = AdvancedPerformanceOptimizer()
    
    return _performance_optimizer


def initialize_performance_optimization() -> AdvancedPerformanceOptimizer:
    """Initialize performance optimization with automatic startup."""
    optimizer = get_performance_optimizer()
    optimizer.start_continuous_optimization()
    return optimizer


def shutdown_performance_optimization() -> None:
    """Shutdown performance optimization."""
    global _performance_optimizer
    
    if _performance_optimizer:
        _performance_optimizer.stop_continuous_optimization()
        _performance_optimizer = None