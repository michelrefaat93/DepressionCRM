"""
Mock Redis implementation for testing.

This module provides a simple in-memory mock of Redis functionality
for testing purposes, avoiding the need for a real Redis server.
"""

import json
import time
from typing import Any, Dict, List, Optional, Set, Union
from datetime import datetime, timedelta


class MockRedis:
    """Mock Redis client for testing."""
    
    def __init__(self):
        self._data: Dict[str, Any] = {}
        self._expiry: Dict[str, float] = {}
        self._sets: Dict[str, Set[str]] = {}
    
    def _is_expired(self, key: str) -> bool:
        """Check if a key has expired."""
        if key in self._expiry:
            return time.time() > self._expiry[key]
        return False
    
    def _cleanup_expired(self, key: str) -> bool:
        """Remove expired key and return True if it was expired."""
        if self._is_expired(key):
            self._data.pop(key, None)
            self._expiry.pop(key, None)
            self._sets.pop(key, None)
            return True
        return False
    
    # String operations
    
    def get(self, key: str) -> Optional[str]:
        """Get value by key."""
        if self._cleanup_expired(key):
            return None
        return self._data.get(key)
    
    def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        """Set key-value pair with optional expiry."""
        self._data[key] = value
        if ex:
            self._expiry[key] = time.time() + ex
        return True
    
    def setex(self, key: str, time_seconds: int, value: str) -> bool:
        """Set key-value pair with expiry in seconds."""
        return self.set(key, value, ex=time_seconds)
    
    def delete(self, *keys: str) -> int:
        """Delete keys and return count of deleted keys."""
        deleted = 0
        for key in keys:
            if key in self._data:
                self._data.pop(key, None)
                self._expiry.pop(key, None)
                self._sets.pop(key, None)
                deleted += 1
        return deleted
    
    def exists(self, key: str) -> int:
        """Check if key exists."""
        if self._cleanup_expired(key):
            return 0
        return 1 if key in self._data else 0
    
    def expire(self, key: str, time_seconds: int) -> bool:
        """Set expiry for existing key."""
        if key in self._data and not self._is_expired(key):
            self._expiry[key] = time.time() + time_seconds
            return True
        return False
    
    def ttl(self, key: str) -> int:
        """Get time to live for key."""
        if self._cleanup_expired(key):
            return -2  # Key doesn't exist
        
        if key not in self._data:
            return -2  # Key doesn't exist
        
        if key not in self._expiry:
            return -1  # Key exists but has no expiry
        
        remaining = self._expiry[key] - time.time()
        return max(0, int(remaining))
    
    # Set operations
    
    def sadd(self, key: str, *values: str) -> int:
        """Add values to set."""
        if key not in self._sets:
            self._sets[key] = set()
        
        added = 0
        for value in values:
            if value not in self._sets[key]:
                self._sets[key].add(value)
                added += 1
        
        return added
    
    def srem(self, key: str, *values: str) -> int:
        """Remove values from set."""
        if key not in self._sets:
            return 0
        
        removed = 0
        for value in values:
            if value in self._sets[key]:
                self._sets[key].remove(value)
                removed += 1
        
        # Clean up empty set
        if not self._sets[key]:
            del self._sets[key]
        
        return removed
    
    def smembers(self, key: str) -> Set[str]:
        """Get all members of set."""
        if self._cleanup_expired(key):
            return set()
        return self._sets.get(key, set()).copy()
    
    def sismember(self, key: str, value: str) -> bool:
        """Check if value is member of set."""
        if self._cleanup_expired(key):
            return False
        return value in self._sets.get(key, set())
    
    def scard(self, key: str) -> int:
        """Get cardinality (size) of set."""
        if self._cleanup_expired(key):
            return 0
        return len(self._sets.get(key, set()))
    
    # Hash operations
    
    def hget(self, key: str, field: str) -> Optional[str]:
        """Get hash field value."""
        if self._cleanup_expired(key):
            return None
        
        hash_data = self._data.get(key, {})
        if isinstance(hash_data, dict):
            return hash_data.get(field)
        return None
    
    def hset(self, key: str, field: str, value: str) -> int:
        """Set hash field value."""
        if key not in self._data or not isinstance(self._data[key], dict):
            self._data[key] = {}
        
        is_new = field not in self._data[key]
        self._data[key][field] = value
        return 1 if is_new else 0
    
    def hgetall(self, key: str) -> Dict[str, str]:
        """Get all hash fields and values."""
        if self._cleanup_expired(key):
            return {}
        
        hash_data = self._data.get(key, {})
        if isinstance(hash_data, dict):
            return hash_data.copy()
        return {}
    
    def hdel(self, key: str, *fields: str) -> int:
        """Delete hash fields."""
        if self._cleanup_expired(key):
            return 0
        
        hash_data = self._data.get(key, {})
        if not isinstance(hash_data, dict):
            return 0
        
        deleted = 0
        for field in fields:
            if field in hash_data:
                del hash_data[field]
                deleted += 1
        
        # Clean up empty hash
        if not hash_data:
            del self._data[key]
        
        return deleted
    
    # List operations (basic implementation)
    
    def lpush(self, key: str, *values: str) -> int:
        """Push values to left of list."""
        if key not in self._data or not isinstance(self._data[key], list):
            self._data[key] = []
        
        for value in reversed(values):
            self._data[key].insert(0, value)
        
        return len(self._data[key])
    
    def rpush(self, key: str, *values: str) -> int:
        """Push values to right of list."""
        if key not in self._data or not isinstance(self._data[key], list):
            self._data[key] = []
        
        self._data[key].extend(values)
        return len(self._data[key])
    
    def llen(self, key: str) -> int:
        """Get length of list."""
        if self._cleanup_expired(key):
            return 0
        
        list_data = self._data.get(key, [])
        if isinstance(list_data, list):
            return len(list_data)
        return 0
    
    def lrange(self, key: str, start: int, end: int) -> List[str]:
        """Get range of list elements."""
        if self._cleanup_expired(key):
            return []
        
        list_data = self._data.get(key, [])
        if isinstance(list_data, list):
            return list_data[start:end+1 if end >= 0 else None]
        return []
    
    # Utility methods
    
    def flushall(self) -> bool:
        """Clear all data."""
        self._data.clear()
        self._expiry.clear()
        self._sets.clear()
        return True
    
    def keys(self, pattern: str = "*") -> List[str]:
        """Get all keys matching pattern."""
        # Simple implementation - just return all keys for "*"
        if pattern == "*":
            return [key for key in self._data.keys() if not self._is_expired(key)]
        
        # For more complex patterns, implement pattern matching
        import fnmatch
        return [
            key for key in self._data.keys() 
            if fnmatch.fnmatch(key, pattern) and not self._is_expired(key)
        ]
    
    def ping(self) -> bool:
        """Ping Redis server."""
        return True
    
    # Context manager support
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


# Global mock Redis instance for testing
mock_redis = MockRedis()