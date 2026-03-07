"""
Performance Integration Module for Depression Analysis CRM.

This module provides comprehensive integration of all performance optimization
components, ensuring proper initialization and coordination between services.

Implements Requirements 5.6, 5.10, 8.8 - Model performance optimization
"""

import asyncio
import threading
from typing import Dict, Any, Optional
from datetime import datetime
import structlog

from app.services.model_performance_service import (
    get_performance_service,
    ModelPerformanceService,
    PerformanceConfig
)
from app.services.performance_optimization import (
    get_performance_optimizer,
    initialize_performance_optimization,
    AdvancedPerformanceOptimizer,
    PerformanceTarget
)
from app.services.model_service import get_model_service
from app.core.config import settings

logger = structlog.get_logger()


class PerformanceIntegrationManager:
    """
    Manages integration and coordination of all performance optimization components.
    
    Ensures proper initialization, monitoring, and optimization across all services.
    """
    
    def __init__(self):
        self.initialized = False
        self.performance_service: Optional[ModelPerformanceService] = None
        self.optimizer: Optional[AdvancedPerformanceOptimizer] = None
        self.model_service = None
        self.monitoring_active = False
        
        # Performance targets based on requirements
        self.targets = PerformanceTarget(
            max_inference_time_text=5.0,  # 5 seconds for text analysis
            max_inference_time_voice=10.0,  # 10 seconds for voice analysis
            target_gpu_utilization=0.7,
            target_cache_hit_rate=0.3,
            max_memory_usage=0.8,
            min_throughput_text=10.0,
            min_throughput_voice=5.0
        )
        
        logger.info("Performance integration manager created")
    
    def initialize_all_services(self) -> Dict[str, Any]:
        """
        Initialize all performance optimization services.
        
        Returns:
            Dict with initialization results
        """
        try:
            logger.info("Initializing performance optimization services")
            
            results = {
                'timestamp': datetime.utcnow().isoformat(),
                'services_initialized': [],
                'errors': [],
                'success': True
            }
            
            # 1. Initialize performance service with proper configuration
            try:
                config = PerformanceConfig(
                    max_inference_time_text=self.targets.max_inference_time_text,
                    max_inference_time_voice=self.targets.max_inference_time_voice,
                    enable_gpu=settings.USE_GPU,
                    enable_caching=True,
                    cache_size=1500,  # Optimal cache size
                    batch_size=32,
                    enable_batch_processing=True,
                    performance_monitoring=True
                )
                
                self.performance_service = get_performance_service()
                if self.performance_service.config != config:
                    # Update configuration
                    self.performance_service.config = config
                
                results['services_initialized'].append('ModelPerformanceService')
                logger.info("Performance service initialized")
                
            except Exception as e:
                error_msg = f"Failed to initialize performance service: {str(e)}"
                results['errors'].append(error_msg)
                logger.error(error_msg)
            
            # 2. Initialize advanced optimizer
            try:
                self.optimizer = get_performance_optimizer()
                if not self.optimizer.performance_monitor_active:
                    self.optimizer.start_continuous_optimization()
                
                results['services_initialized'].append('AdvancedPerformanceOptimizer')
                logger.info("Advanced optimizer initialized")
                
            except Exception as e:
                error_msg = f"Failed to initialize optimizer: {str(e)}"
                results['errors'].append(error_msg)
                logger.error(error_msg)
            
            # 3. Initialize model service
            try:
                self.model_service = get_model_service()
                results['services_initialized'].append('ModelService')
                logger.info("Model service initialized")
                
            except Exception as e:
                error_msg = f"Failed to initialize model service: {str(e)}"
                results['errors'].append(error_msg)
                logger.error(error_msg)
            
            # 4. Warm up models if available
            try:
                self._warmup_available_models()
                results['services_initialized'].append('ModelWarmup')
                
            except Exception as e:
                error_msg = f"Model warmup failed: {str(e)}"
                results['errors'].append(error_msg)
                logger.warning(error_msg)
            
            # 5. Start monitoring
            try:
                self._start_integrated_monitoring()
                results['services_initialized'].append('IntegratedMonitoring')
                
            except Exception as e:
                error_msg = f"Failed to start monitoring: {str(e)}"
                results['errors'].append(error_msg)
                logger.error(error_msg)
            
            self.initialized = True
            
            if results['errors']:
                results['success'] = False
                logger.warning(
                    "Performance integration completed with errors",
                    services_count=len(results['services_initialized']),
                    errors_count=len(results['errors'])
                )
            else:
                logger.info(
                    "Performance integration completed successfully",
                    services_count=len(results['services_initialized'])
                )
            
            return results
            
        except Exception as e:
            logger.error("Performance integration initialization failed", error=str(e))
            return {
                'timestamp': datetime.utcnow().isoformat(),
                'success': False,
                'error': str(e),
                'services_initialized': [],
                'errors': [str(e)]
            }
    
    def _warmup_available_models(self) -> None:
        """Warm up available models for optimal performance."""
        if not self.model_service or not self.performance_service:
            return
        
        try:
            from app.services.model_service import ModelType
            
            # Warm up text model
            text_model = self.model_service.get_latest_model(ModelType.TEXT_ANALYSIS)
            if text_model:
                model = self.model_service.get_model(text_model.model_id)
                if model:
                    self.performance_service.warmup_model(model, 'text')
                    logger.info("Text model warmed up", model_id=text_model.model_id)
            
            # Warm up voice model
            voice_model = self.model_service.get_latest_model(ModelType.VOICE_ANALYSIS)
            if voice_model:
                model = self.model_service.get_model(voice_model.model_id)
                if model:
                    self.performance_service.warmup_model(model, 'voice')
                    logger.info("Voice model warmed up", model_id=voice_model.model_id)
                    
        except Exception as e:
            logger.warning("Model warmup failed", error=str(e))
    
    def _start_integrated_monitoring(self) -> None:
        """Start integrated performance monitoring."""
        if self.monitoring_active:
            return
        
        self.monitoring_active = True
        
        # Start monitoring thread
        monitoring_thread = threading.Thread(
            target=self._monitoring_loop,
            daemon=True
        )
        monitoring_thread.start()
        
        logger.info("Integrated performance monitoring started")
    
    def _monitoring_loop(self) -> None:
        """Main monitoring loop for performance integration."""
        import time
        
        while self.monitoring_active:
            try:
                # Check service health
                self._check_service_health()
                
                # Verify SLA compliance
                self._verify_sla_compliance()
                
                # Check for optimization opportunities
                self._check_optimization_opportunities()
                
                # Sleep for 60 seconds
                time.sleep(60)
                
            except Exception as e:
                logger.error("Monitoring loop error", error=str(e))
                time.sleep(30)  # Shorter sleep on error
    
    def _check_service_health(self) -> None:
        """Check health of all performance services."""
        try:
            if self.performance_service:
                stats = self.performance_service.get_performance_stats()
                if stats.get('no_data'):
                    logger.debug("No performance data available yet")
                else:
                    # Check for performance issues
                    text_perf = stats.get('text_performance', {})
                    voice_perf = stats.get('voice_performance', {})
                    
                    # Log performance summary
                    logger.debug(
                        "Performance health check",
                        text_avg_time=text_perf.get('avg_inference_time', 0),
                        voice_avg_time=voice_perf.get('avg_inference_time', 0),
                        text_sla=text_perf.get('sla_compliance_rate', 1.0),
                        voice_sla=voice_perf.get('sla_compliance_rate', 1.0)
                    )
                    
        except Exception as e:
            logger.warning("Service health check failed", error=str(e))
    
    def _verify_sla_compliance(self) -> None:
        """Verify SLA compliance for inference times."""
        try:
            if not self.performance_service:
                return
            
            stats = self.performance_service.get_performance_stats()
            if stats.get('no_data'):
                return
            
            # Check text analysis SLA (5 seconds)
            text_perf = stats.get('text_performance', {})
            text_sla = text_perf.get('sla_compliance_rate', 1.0)
            if text_sla < 0.9:  # Less than 90% compliance
                logger.warning(
                    "Text analysis SLA compliance below threshold",
                    compliance_rate=text_sla,
                    threshold=0.9,
                    avg_time=text_perf.get('avg_inference_time', 0),
                    max_allowed=self.targets.max_inference_time_text
                )
            
            # Check voice analysis SLA (10 seconds)
            voice_perf = stats.get('voice_performance', {})
            voice_sla = voice_perf.get('sla_compliance_rate', 1.0)
            if voice_sla < 0.9:  # Less than 90% compliance
                logger.warning(
                    "Voice analysis SLA compliance below threshold",
                    compliance_rate=voice_sla,
                    threshold=0.9,
                    avg_time=voice_perf.get('avg_inference_time', 0),
                    max_allowed=self.targets.max_inference_time_voice
                )
                
        except Exception as e:
            logger.warning("SLA compliance check failed", error=str(e))
    
    def _check_optimization_opportunities(self) -> None:
        """Check for optimization opportunities."""
        try:
            if not self.optimizer:
                return
            
            recommendations = self.optimizer.get_optimization_recommendations()
            high_priority = [
                r for r in recommendations.get('recommendations', [])
                if r.get('priority') == 'high'
            ]
            
            if high_priority:
                logger.info(
                    "High priority optimization opportunities detected",
                    count=len(high_priority),
                    recommendations=[r.get('description') for r in high_priority[:3]]
                )
                
        except Exception as e:
            logger.warning("Optimization opportunity check failed", error=str(e))
    
    def get_integration_status(self) -> Dict[str, Any]:
        """
        Get status of performance integration.
        
        Returns:
            Dict with integration status
        """
        try:
            status = {
                'initialized': self.initialized,
                'monitoring_active': self.monitoring_active,
                'timestamp': datetime.utcnow().isoformat(),
                'services': {},
                'targets': {
                    'max_inference_time_text': self.targets.max_inference_time_text,
                    'max_inference_time_voice': self.targets.max_inference_time_voice,
                    'target_gpu_utilization': self.targets.target_gpu_utilization,
                    'target_cache_hit_rate': self.targets.target_cache_hit_rate
                }
            }
            
            # Check service status
            if self.performance_service:
                status['services']['performance_service'] = {
                    'active': True,
                    'config': {
                        'caching_enabled': self.performance_service.config.enable_caching,
                        'batch_processing_enabled': self.performance_service.config.enable_batch_processing,
                        'gpu_enabled': self.performance_service.config.enable_gpu,
                        'monitoring_enabled': self.performance_service.config.performance_monitoring
                    }
                }
            else:
                status['services']['performance_service'] = {'active': False}
            
            if self.optimizer:
                status['services']['optimizer'] = {
                    'active': True,
                    'continuous_optimization': self.optimizer.performance_monitor_active,
                    'strategies': self.optimizer.adaptive_strategies
                }
            else:
                status['services']['optimizer'] = {'active': False}
            
            if self.model_service:
                status['services']['model_service'] = {
                    'active': True,
                    'loaded_models': len(self.model_service.models),
                    'registered_models': len(self.model_service.metadata)
                }
            else:
                status['services']['model_service'] = {'active': False}
            
            return status
            
        except Exception as e:
            logger.error("Failed to get integration status", error=str(e))
            return {
                'initialized': False,
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }
    
    def shutdown(self) -> None:
        """Shutdown performance integration."""
        try:
            self.monitoring_active = False
            
            if self.optimizer:
                self.optimizer.stop_continuous_optimization()
            
            logger.info("Performance integration shutdown completed")
            
        except Exception as e:
            logger.error("Performance integration shutdown failed", error=str(e))


# Global integration manager instance
_integration_manager: Optional[PerformanceIntegrationManager] = None


def get_integration_manager() -> PerformanceIntegrationManager:
    """Get or create the global integration manager instance."""
    global _integration_manager
    
    if _integration_manager is None:
        _integration_manager = PerformanceIntegrationManager()
    
    return _integration_manager


def initialize_performance_integration() -> Dict[str, Any]:
    """
    Initialize complete performance integration.
    
    Returns:
        Dict with initialization results
    """
    manager = get_integration_manager()
    return manager.initialize_all_services()


def get_performance_integration_status() -> Dict[str, Any]:
    """
    Get performance integration status.
    
    Returns:
        Dict with integration status
    """
    manager = get_integration_manager()
    return manager.get_integration_status()


def shutdown_performance_integration() -> None:
    """Shutdown performance integration."""
    global _integration_manager
    
    if _integration_manager:
        _integration_manager.shutdown()
        _integration_manager = None