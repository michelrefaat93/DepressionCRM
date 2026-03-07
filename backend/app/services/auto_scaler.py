"""
Auto-Scaling Service

Monitors system load and automatically scales AI inference services
based on demand. Supports horizontal scaling for increased patient
and analysis loads.

Requirements: 8.2, 8.7
"""

import asyncio
import psutil
import structlog
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

logger = structlog.get_logger()


class ScalingAction(Enum):
    """Scaling actions."""
    SCALE_UP = "scale_up"
    SCALE_DOWN = "scale_down"
    NO_ACTION = "no_action"


@dataclass
class ScalingMetrics:
    """System metrics for scaling decisions."""
    cpu_percent: float
    memory_percent: float
    active_requests: int
    queue_length: int
    timestamp: datetime


@dataclass
class ScalingConfig:
    """Configuration for auto-scaling behavior."""
    min_instances: int = 1
    max_instances: int = 10
    cpu_threshold_up: float = 70.0  # Scale up if CPU > 70%
    cpu_threshold_down: float = 30.0  # Scale down if CPU < 30%
    memory_threshold_up: float = 80.0  # Scale up if memory > 80%
    memory_threshold_down: float = 40.0  # Scale down if memory < 40%
    queue_threshold: int = 10  # Scale up if queue > 10
    cooldown_period: int = 300  # 5 minutes between scaling actions
    evaluation_periods: int = 3  # Number of periods before scaling


class AutoScaler:
    """
    Automatic scaling service for AI inference workloads.
    
    Monitors system resources and automatically scales inference
    services based on demand to maintain performance and cost efficiency.
    """
    
    def __init__(self, config: Optional[ScalingConfig] = None):
        """
        Initialize auto-scaler.
        
        Args:
            config: Scaling configuration
        """
        self.config = config or ScalingConfig()
        self.current_instances = self.config.min_instances
        self.last_scaling_action: Optional[datetime] = None
        self.metrics_history: List[ScalingMetrics] = []
        self.active_requests = 0
        self.queue_length = 0
        
        logger.info(
            "Auto-scaler initialized",
            min_instances=self.config.min_instances,
            max_instances=self.config.max_instances,
            cpu_threshold_up=self.config.cpu_threshold_up,
            memory_threshold_up=self.config.memory_threshold_up
        )
    
    def collect_metrics(self) -> ScalingMetrics:
        """
        Collect current system metrics.
        
        Returns:
            Current scaling metrics
        """
        metrics = ScalingMetrics(
            cpu_percent=psutil.cpu_percent(interval=1),
            memory_percent=psutil.virtual_memory().percent,
            active_requests=self.active_requests,
            queue_length=self.queue_length,
            timestamp=datetime.utcnow()
        )
        
        # Keep last N metrics for evaluation
        self.metrics_history.append(metrics)
        if len(self.metrics_history) > self.config.evaluation_periods:
            self.metrics_history.pop(0)
        
        return metrics
    
    def _is_in_cooldown(self) -> bool:
        """Check if we're in cooldown period after last scaling action."""
        if self.last_scaling_action is None:
            return False
        
        time_since_last_action = datetime.utcnow() - self.last_scaling_action
        return time_since_last_action.total_seconds() < self.config.cooldown_period
    
    def _should_scale_up(self) -> bool:
        """
        Determine if we should scale up based on metrics.
        
        Returns:
            True if should scale up
        """
        if len(self.metrics_history) < self.config.evaluation_periods:
            return False
        
        # Check if we've consistently exceeded thresholds
        high_cpu_count = sum(
            1 for m in self.metrics_history
            if m.cpu_percent > self.config.cpu_threshold_up
        )
        
        high_memory_count = sum(
            1 for m in self.metrics_history
            if m.memory_percent > self.config.memory_threshold_up
        )
        
        high_queue_count = sum(
            1 for m in self.metrics_history
            if m.queue_length > self.config.queue_threshold
        )
        
        # Scale up if any metric consistently high
        return (
            high_cpu_count >= self.config.evaluation_periods or
            high_memory_count >= self.config.evaluation_periods or
            high_queue_count >= self.config.evaluation_periods
        )
    
    def _should_scale_down(self) -> bool:
        """
        Determine if we should scale down based on metrics.
        
        Returns:
            True if should scale down
        """
        if len(self.metrics_history) < self.config.evaluation_periods:
            return False
        
        # Check if we've consistently been below thresholds
        low_cpu_count = sum(
            1 for m in self.metrics_history
            if m.cpu_percent < self.config.cpu_threshold_down
        )
        
        low_memory_count = sum(
            1 for m in self.metrics_history
            if m.memory_percent < self.config.memory_threshold_down
        )
        
        low_queue_count = sum(
            1 for m in self.metrics_history
            if m.queue_length == 0
        )
        
        # Scale down if all metrics consistently low
        return (
            low_cpu_count >= self.config.evaluation_periods and
            low_memory_count >= self.config.evaluation_periods and
            low_queue_count >= self.config.evaluation_periods
        )
    
    def evaluate_scaling(self) -> ScalingAction:
        """
        Evaluate current metrics and determine scaling action.
        
        Returns:
            Recommended scaling action
        """
        # Collect current metrics
        current_metrics = self.collect_metrics()
        
        logger.debug(
            "Evaluating scaling decision",
            cpu_percent=current_metrics.cpu_percent,
            memory_percent=current_metrics.memory_percent,
            queue_length=current_metrics.queue_length,
            current_instances=self.current_instances
        )
        
        # Check cooldown period
        if self._is_in_cooldown():
            logger.debug("In cooldown period, no scaling action")
            return ScalingAction.NO_ACTION
        
        # Check if we should scale up
        if self._should_scale_up():
            if self.current_instances < self.config.max_instances:
                logger.info(
                    "Scaling up recommended",
                    current_instances=self.current_instances,
                    target_instances=self.current_instances + 1
                )
                return ScalingAction.SCALE_UP
            else:
                logger.warning(
                    "Scale up needed but at max instances",
                    max_instances=self.config.max_instances
                )
        
        # Check if we should scale down
        if self._should_scale_down():
            if self.current_instances > self.config.min_instances:
                logger.info(
                    "Scaling down recommended",
                    current_instances=self.current_instances,
                    target_instances=self.current_instances - 1
                )
                return ScalingAction.SCALE_DOWN
        
        return ScalingAction.NO_ACTION
    
    async def scale_up(self) -> bool:
        """
        Scale up inference services.
        
        Returns:
            True if scaling successful
        """
        if self.current_instances >= self.config.max_instances:
            logger.warning(
                "Cannot scale up, at maximum instances",
                max_instances=self.config.max_instances
            )
            return False
        
        try:
            # In production, this would trigger container orchestration
            # For now, we simulate the scaling action
            self.current_instances += 1
            self.last_scaling_action = datetime.utcnow()
            
            logger.info(
                "Scaled up successfully",
                new_instance_count=self.current_instances
            )
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to scale up",
                error=str(e)
            )
            return False
    
    async def scale_down(self) -> bool:
        """
        Scale down inference services.
        
        Returns:
            True if scaling successful
        """
        if self.current_instances <= self.config.min_instances:
            logger.warning(
                "Cannot scale down, at minimum instances",
                min_instances=self.config.min_instances
            )
            return False
        
        try:
            # In production, this would trigger container orchestration
            # For now, we simulate the scaling action
            self.current_instances -= 1
            self.last_scaling_action = datetime.utcnow()
            
            logger.info(
                "Scaled down successfully",
                new_instance_count=self.current_instances
            )
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to scale down",
                error=str(e)
            )
            return False
    
    async def execute_scaling_action(self, action: ScalingAction) -> bool:
        """
        Execute the recommended scaling action.
        
        Args:
            action: Scaling action to execute
            
        Returns:
            True if action executed successfully
        """
        if action == ScalingAction.SCALE_UP:
            return await self.scale_up()
        elif action == ScalingAction.SCALE_DOWN:
            return await self.scale_down()
        else:
            return True  # NO_ACTION is always successful
    
    def increment_active_requests(self) -> None:
        """Increment active request counter."""
        self.active_requests += 1
    
    def decrement_active_requests(self) -> None:
        """Decrement active request counter."""
        self.active_requests = max(0, self.active_requests - 1)
    
    def set_queue_length(self, length: int) -> None:
        """
        Set current queue length.
        
        Args:
            length: Current queue length
        """
        self.queue_length = length
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get current auto-scaler status.
        
        Returns:
            Status information
        """
        current_metrics = self.metrics_history[-1] if self.metrics_history else None
        
        return {
            "current_instances": self.current_instances,
            "min_instances": self.config.min_instances,
            "max_instances": self.config.max_instances,
            "active_requests": self.active_requests,
            "queue_length": self.queue_length,
            "last_scaling_action": (
                self.last_scaling_action.isoformat()
                if self.last_scaling_action else None
            ),
            "current_metrics": {
                "cpu_percent": current_metrics.cpu_percent if current_metrics else None,
                "memory_percent": current_metrics.memory_percent if current_metrics else None,
                "timestamp": current_metrics.timestamp.isoformat() if current_metrics else None
            } if current_metrics else None,
            "in_cooldown": self._is_in_cooldown()
        }


# Global auto-scaler instance
auto_scaler = AutoScaler()


async def auto_scaling_loop():
    """
    Background task for continuous auto-scaling evaluation.
    
    This should be run as a background task in the application.
    """
    while True:
        try:
            # Evaluate scaling decision
            action = auto_scaler.evaluate_scaling()
            
            # Execute scaling action if needed
            if action != ScalingAction.NO_ACTION:
                await auto_scaler.execute_scaling_action(action)
            
            # Wait before next evaluation (e.g., 60 seconds)
            await asyncio.sleep(60)
            
        except Exception as e:
            logger.error(
                "Error in auto-scaling loop",
                error=str(e)
            )
            await asyncio.sleep(60)
