"""Deduplication functionality to prevent duplicate alert executions."""
import time
import threading
from typing import Set, Dict
from collections import defaultdict

from .models import MappedAlert
from .config import settings


class DeduplicationCache:
    """Thread-safe deduplication cache with time-based expiration."""
    
    def __init__(self, window_seconds: int = None):
        """
        Initialize deduplication cache.
        
        Args:
            window_seconds: Deduplication window in seconds
        """
        self.window_seconds = window_seconds or settings.DEDUP_WINDOW_SEC
        self._cache: Dict[str, float] = {}  # key -> timestamp
        self._lock = threading.RLock()
    
    def is_duplicate(self, key: str) -> bool:
        """
        Check if key is a duplicate within the time window.
        
        Args:
            key: Deduplication key
            
        Returns:
            bool: True if duplicate, False if new or expired
        """
        current_time = time.time()
        
        with self._lock:
            # Clean expired entries first
            self._cleanup_expired(current_time)
            
            # Check if key exists and is still valid
            if key in self._cache:
                return True
            
            # Add new key
            self._cache[key] = current_time
            return False
    
    def _cleanup_expired(self, current_time: float) -> None:
        """Remove expired entries from cache."""
        expired_keys = [
            key for key, timestamp in self._cache.items()
            if current_time - timestamp > self.window_seconds
        ]
        
        for key in expired_keys:
            del self._cache[key]
    
    def clear(self) -> None:
        """Clear all entries from cache."""
        with self._lock:
            self._cache.clear()
    
    def size(self) -> int:
        """Get current cache size."""
        with self._lock:
            return len(self._cache)
    
    def get_stats(self) -> Dict[str, int]:
        """Get cache statistics."""
        with self._lock:
            current_time = time.time()
            active_entries = sum(
                1 for timestamp in self._cache.values()
                if current_time - timestamp <= self.window_seconds
            )
            return {
                "total_entries": len(self._cache),
                "active_entries": active_entries,
                "window_seconds": self.window_seconds
            }


class AlertDeduplicator:
    """Alert deduplication manager."""
    
    def __init__(self):
        """Initialize alert deduplicator."""
        self._cache = DeduplicationCache()
        self._stats = {
            "total_processed": 0,
            "duplicates_blocked": 0,
            "unique_executed": 0
        }
        self._stats_lock = threading.RLock()
    
    def should_execute(self, alert: MappedAlert) -> bool:
        """
        Check if alert should be executed (not a duplicate).
        
        Args:
            alert: Mapped alert to check
            
        Returns:
            bool: True if should execute, False if duplicate
        """
        dedup_key = self._generate_dedup_key(alert)
        
        with self._stats_lock:
            self._stats["total_processed"] += 1
        
        is_duplicate = self._cache.is_duplicate(dedup_key)
        
        if is_duplicate:
            with self._stats_lock:
                self._stats["duplicates_blocked"] += 1
            return False
        else:
            with self._stats_lock:
                self._stats["unique_executed"] += 1
            return True
    
    def _generate_dedup_key(self, alert: MappedAlert) -> str:
        """
        Generate deduplication key for alert.
        
        The key includes core identifying information that should
        be unique per alert instance.
        
        Args:
            alert: Mapped alert
            
        Returns:
            str: Deduplication key
        """
        # Use the built-in dedup_key from MappedAlert
        return alert.dedup_key
    
    def get_stats(self) -> Dict[str, int]:
        """Get deduplication statistics."""
        with self._stats_lock:
            cache_stats = self._cache.get_stats()
            return {
                **self._stats,
                **cache_stats
            }
    
    def clear_cache(self) -> None:
        """Clear deduplication cache."""
        self._cache.clear()
        with self._stats_lock:
            self._stats["total_processed"] = 0
            self._stats["duplicates_blocked"] = 0
            self._stats["unique_executed"] = 0


# Global deduplicator instance
alert_deduplicator = AlertDeduplicator() 