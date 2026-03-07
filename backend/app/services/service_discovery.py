"""
Service Discovery and Monitoring

Provides service registration, discovery, and inter-service communication
for microservice architecture. Supports health monitoring and automatic
service failover.
"""

import asyncio
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import structlog
import httpx

logger = structlog.get_logger()


class ServiceRegistry:
    """Registry for tracking available services and their health status."""
    
    def __init__(self):
        """Initialize service registry."""
        self.services: Dict[str, Dict[str, Any]] = {}
        self.health_check_interval = 30  # seconds
        self.health_check_timeout = 10  # seconds
        self._monitoring_task: Optional[asyncio.Task] = None
    
    def register_service(
        self,
        name: str,
        url: str,
        health_endpoint: str = "/health",
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Register a service in the registry.
        
        Args:
            name: Service name
            url: Service base URL
            health_endpoint: Health check endpoint path
            metadata: Additional service metadata
            
        Raises:
            ValueError: If a service with the same name is already registered
        """
        # Enforce service name uniqueness
        if name in self.services:
            logger.error(
                "Service registration failed - duplicate name",
                service=name,
                existing_url=self.services[name]["url"],
                attempted_url=url
            )
            raise ValueError(
                f"Service '{name}' is already registered. "
                f"Service names must be unique in microservice architecture."
            )
        
        self.services[name] = {
            "url": url,
            "health_endpoint": health_endpoint,
            "metadata": metadata or {},
            "status": "unknown",
            "last_check": None,
            "last_success": None,
            "consecutive_failures": 0,
            "registered_at": datetime.utcnow()
        }
        
        logger.info(
            "Service registered",
            service=name,
            url=url
        )
    
    def unregister_service(self, name: str) -> None:
        """
        Unregister a service from the registry.
        
        Args:
            name: Service name
        """
        if name in self.services:
            del self.services[name]
            logger.info("Service unregistered", service=name)
    
    def get_service(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get service information by name.
        
        Args:
            name: Service name
            
        Returns:
            Service information or None if not found
        """
        return self.services.get(name)
    
    def get_healthy_services(self) -> List[str]:
        """
        Get list of healthy service names.
        
        Returns:
            List of healthy service names
        """
        return [
            name for name, info in self.services.items()
            if info["status"] == "healthy"
        ]
    
    def get_all_services(self) -> Dict[str, Dict[str, Any]]:
        """
        Get all registered services.
        
        Returns:
            Dictionary of all services
        """
        return self.services.copy()
    
    async def check_service_health(self, name: str) -> bool:
        """
        Check health of a specific service.
        
        Args:
            name: Service name
            
        Returns:
            True if service is healthy, False otherwise
        """
        service = self.services.get(name)
        if not service:
            return False
        
        try:
            url = f"{service['url']}{service['health_endpoint']}"
            
            async with httpx.AsyncClient(timeout=self.health_check_timeout) as client:
                response = await client.get(url)
                
                is_healthy = response.status_code == 200
                
                service["last_check"] = datetime.utcnow()
                
                if is_healthy:
                    service["status"] = "healthy"
                    service["last_success"] = datetime.utcnow()
                    service["consecutive_failures"] = 0
                    logger.debug("Service health check passed", service=name)
                else:
                    service["consecutive_failures"] += 1
                    service["status"] = "unhealthy"
                    logger.warning(
                        "Service health check failed",
                        service=name,
                        status_code=response.status_code,
                        consecutive_failures=service["consecutive_failures"]
                    )
                
                return is_healthy
                
        except Exception as e:
            service["last_check"] = datetime.utcnow()
            service["consecutive_failures"] += 1
            service["status"] = "unhealthy"
            
            logger.error(
                "Service health check error",
                service=name,
                error=str(e),
                consecutive_failures=service["consecutive_failures"]
            )
            
            return False
    
    async def monitor_services(self) -> None:
        """Continuously monitor all registered services."""
        logger.info("Starting service monitoring")
        
        while True:
            try:
                # Check all services concurrently
                tasks = [
                    self.check_service_health(name)
                    for name in self.services.keys()
                ]
                
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                
                # Wait for next check interval
                await asyncio.sleep(self.health_check_interval)
                
            except Exception as e:
                logger.error("Service monitoring error", error=str(e))
                await asyncio.sleep(self.health_check_interval)
    
    def start_monitoring(self) -> None:
        """Start background service monitoring."""
        if self._monitoring_task is None or self._monitoring_task.done():
            self._monitoring_task = asyncio.create_task(self.monitor_services())
            logger.info("Service monitoring started")
    
    def stop_monitoring(self) -> None:
        """Stop background service monitoring."""
        if self._monitoring_task and not self._monitoring_task.done():
            self._monitoring_task.cancel()
            logger.info("Service monitoring stopped")


class ServiceClient:
    """Client for making requests to other services with retry and failover."""
    
    def __init__(self, registry: ServiceRegistry):
        """
        Initialize service client.
        
        Args:
            registry: Service registry instance
        """
        self.registry = registry
        self.default_timeout = 30
        self.max_retries = 3
        self.retry_delay = 1  # seconds
    
    async def call_service(
        self,
        service_name: str,
        endpoint: str,
        method: str = "GET",
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Make a request to another service with retry logic.
        
        Args:
            service_name: Name of the service to call
            endpoint: API endpoint path
            method: HTTP method
            data: Request data
            headers: Request headers
            timeout: Request timeout in seconds
            
        Returns:
            Response data or None if request failed
        """
        service = self.registry.get_service(service_name)
        if not service:
            logger.error("Service not found", service=service_name)
            return None
        
        if service["status"] != "healthy":
            logger.warning(
                "Calling unhealthy service",
                service=service_name,
                status=service["status"]
            )
        
        url = f"{service['url']}{endpoint}"
        timeout_value = timeout or self.default_timeout
        
        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=timeout_value) as client:
                    if method == "GET":
                        response = await client.get(url, headers=headers)
                    elif method == "POST":
                        response = await client.post(url, json=data, headers=headers)
                    elif method == "PUT":
                        response = await client.put(url, json=data, headers=headers)
                    elif method == "DELETE":
                        response = await client.delete(url, headers=headers)
                    else:
                        logger.error("Unsupported HTTP method", method=method)
                        return None
                    
                    response.raise_for_status()
                    
                    logger.info(
                        "Service call successful",
                        service=service_name,
                        endpoint=endpoint,
                        method=method,
                        status_code=response.status_code
                    )
                    
                    return response.json()
                    
            except Exception as e:
                logger.warning(
                    "Service call failed",
                    service=service_name,
                    endpoint=endpoint,
                    attempt=attempt + 1,
                    max_retries=self.max_retries,
                    error=str(e)
                )
                
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                else:
                    logger.error(
                        "Service call failed after all retries",
                        service=service_name,
                        endpoint=endpoint
                    )
                    return None
        
        return None


# Global service registry instance
service_registry = ServiceRegistry()
service_client = ServiceClient(service_registry)
