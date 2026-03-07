"""
Circuit Breaker Pattern Implementation

Provides graceful degradation when services fail by preventing cascading
failures and allowing services to recover. Implements the circuit breaker
pattern with configurable thresholds and recovery mechanisms.
"""

import asyncio
import time
from typing import Callable, Any, Optional, Dict
from datetime import datetime, timedelta
from enum import Enum
import structlog

logger = structlog.get_logger()


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery


class CircuitBreaker:
    """
    Circuit breaker for protecting services from cascading failures.
    
    Implements the circuit breaker pattern with three states:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Service is failing, requests are rejected immediately
    - HALF_OPEN: Testing if service has recovered
    """
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        success_threshold: int = 2,
        timeout: int = 30
    ):
        """
        Initialize circuit breaker.
        
        Args:
            name: Circuit breaker name
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before attempting recovery
            success_threshold: Successful calls needed to close circuit
            timeout: Request timeout in seconds
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold
        self.timeout = timeout
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[float] = None
        self.last_state_change: float = time.time()
        
        logger.info(
            "Circuit breaker initialized",
            name=name,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout
        )
    
    def _should_attempt_reset(self) -> bool:
        """Check if circuit should attempt to reset from OPEN to HALF_OPEN."""
        if self.state != CircuitState.OPEN:
            return False
        
        if self.last_failure_time is None:
            return False
        
        time_since_failure = time.time() - self.last_failure_time
        return time_since_failure >= self.recovery_timeout
    
    def _record_success(self) -> None:
        """Record successful call."""
        self.failure_count = 0
        
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            
            if self.success_count >= self.success_threshold:
                self._close_circuit()
    
    def _record_failure(self) -> None:
        """Record failed call."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        self.success_count = 0
        
        if self.state == CircuitState.CLOSED:
            if self.failure_count >= self.failure_threshold:
                self._open_circuit()
        
        elif self.state == CircuitState.HALF_OPEN:
            self._open_circuit()
    
    def _open_circuit(self) -> None:
        """Open the circuit (reject requests)."""
        self.state = CircuitState.OPEN
        self.last_state_change = time.time()
        
        logger.warning(
            "Circuit breaker opened",
            name=self.name,
            failure_count=self.failure_count
        )
    
    def _close_circuit(self) -> None:
        """Close the circuit (allow requests)."""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_state_change = time.time()
        
        logger.info(
            "Circuit breaker closed",
            name=self.name
        )
    
    def _half_open_circuit(self) -> None:
        """Set circuit to half-open (test recovery)."""
        self.state = CircuitState.HALF_OPEN
        self.success_count = 0
        self.last_state_change = time.time()
        
        logger.info(
            "Circuit breaker half-open",
            name=self.name
        )
    
    async def call(
        self,
        func: Callable,
        *args,
        fallback: Optional[Callable] = None,
        **kwargs
    ) -> Any:
        """
        Execute function with circuit breaker protection.
        
        Args:
            func: Function to execute
            *args: Function arguments
            fallback: Optional fallback function if circuit is open
            **kwargs: Function keyword arguments
            
        Returns:
            Function result or fallback result
            
        Raises:
            Exception: If circuit is open and no fallback provided
        """
        # Check if we should attempt reset
        if self._should_attempt_reset():
            self._half_open_circuit()
        
        # If circuit is open, use fallback or raise exception
        if self.state == CircuitState.OPEN:
            logger.warning(
                "Circuit breaker open, request rejected",
                name=self.name
            )
            
            if fallback:
                logger.info(
                    "Using fallback function",
                    name=self.name
                )
                return await fallback(*args, **kwargs) if asyncio.iscoroutinefunction(fallback) else fallback(*args, **kwargs)
            
            raise Exception(f"Circuit breaker {self.name} is OPEN")
        
        # Execute function with timeout
        try:
            if asyncio.iscoroutinefunction(func):
                result = await asyncio.wait_for(
                    func(*args, **kwargs),
                    timeout=self.timeout
                )
            else:
                result = func(*args, **kwargs)
            
            self._record_success()
            
            return result
            
        except Exception as e:
            self._record_failure()
            
            logger.error(
                "Circuit breaker call failed",
                name=self.name,
                error=str(e),
                failure_count=self.failure_count,
                state=self.state.value
            )
            
            # Use fallback if available
            if fallback:
                logger.info(
                    "Using fallback after failure",
                    name=self.name
                )
                return await fallback(*args, **kwargs) if asyncio.iscoroutinefunction(fallback) else fallback(*args, **kwargs)
            
            raise
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get circuit breaker status.
        
        Returns:
            Status information
        """
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "last_state_change": datetime.fromtimestamp(self.last_state_change).isoformat(),
            "time_in_current_state": round(time.time() - self.last_state_change, 2)
        }


class CircuitBreakerRegistry:
    """Registry for managing multiple circuit breakers."""
    
    def __init__(self):
        """Initialize circuit breaker registry."""
        self.breakers: Dict[str, CircuitBreaker] = {}
    
    def register(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        success_threshold: int = 2,
        timeout: int = 30
    ) -> CircuitBreaker:
        """
        Register a new circuit breaker.
        
        Args:
            name: Circuit breaker name
            failure_threshold: Number of failures before opening
            recovery_timeout: Seconds before attempting recovery
            success_threshold: Successes needed to close circuit
            timeout: Request timeout
            
        Returns:
            Circuit breaker instance
        """
        if name in self.breakers:
            return self.breakers[name]
        
        breaker = CircuitBreaker(
            name=name,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
            success_threshold=success_threshold,
            timeout=timeout
        )
        
        self.breakers[name] = breaker
        
        return breaker
    
    def get(self, name: str) -> Optional[CircuitBreaker]:
        """
        Get circuit breaker by name.
        
        Args:
            name: Circuit breaker name
            
        Returns:
            Circuit breaker or None
        """
        return self.breakers.get(name)
    
    def get_all_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get status of all circuit breakers.
        
        Returns:
            Status of all breakers
        """
        return {
            name: breaker.get_status()
            for name, breaker in self.breakers.items()
        }


# Global circuit breaker registry
circuit_breaker_registry = CircuitBreakerRegistry()
