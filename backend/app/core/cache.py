"""Thread-safe bounded TTL/LRU cache for query embeddings, RAG retrieval, and KG subgraphs."""

from collections import OrderedDict
from threading import RLock
import time
from typing import Any, Dict, Generic, Hashable, Optional, TypeVar

T = TypeVar("T")


class TTLCache(Generic[T]):
    """In-memory bounded LRU + TTL cache safe for concurrent FastAPI workers."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: float = 300.0) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be positive.")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        self.max_entries = max_entries
        self.ttl_seconds = float(ttl_seconds)
        self._items: "OrderedDict[Hashable, tuple[float, T]]" = OrderedDict()
        self._lock = RLock()
        self._hits = 0
        self._misses = 0

    def get(self, key: Hashable) -> Optional[T]:
        """Return cached value if present and unexpired, refreshing LRU order."""
        now = time.monotonic()
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                self._misses += 1
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._items[key]
                self._misses += 1
                return None
            self._items.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: Hashable, value: T) -> None:
        """Insert or update a cache entry and evict the oldest entry if over capacity."""
        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            self._items[key] = (expires_at, value)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)

    def clear(self) -> None:
        """Drop all cached entries."""
        with self._lock:
            self._items.clear()

    def stats(self) -> Dict[str, Any]:
        """Return cache utilization and hit/miss counters."""
        with self._lock:
            return {
                "size": len(self._items),
                "max_entries": self.max_entries,
                "ttl_seconds": self.ttl_seconds,
                "hits": self._hits,
                "misses": self._misses,
            }
