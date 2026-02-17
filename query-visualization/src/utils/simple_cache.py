"""Small in-memory TTL cache."""
from __future__ import annotations

import time
from threading import Lock
from typing import Generic, Optional, TypeVar


T = TypeVar("T")


class TTLCache(Generic[T]):
    def __init__(self, ttl_sec: int, max_size: int = 2048):
        self.ttl_sec = max(1, int(ttl_sec))
        self.max_size = max(1, int(max_size))
        self._store: dict[str, tuple[float, T]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Optional[T]:
        now = time.time()
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            expires_at, value = item
            if expires_at < now:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: T) -> None:
        now = time.time()
        with self._lock:
            if len(self._store) >= self.max_size:
                self._evict(now)
            self._store[key] = (now + self.ttl_sec, value)

    def _evict(self, now: float) -> None:
        expired = [k for k, (exp, _) in self._store.items() if exp < now]
        for k in expired[: max(1, self.max_size // 4)]:
            self._store.pop(k, None)
        if len(self._store) < self.max_size:
            return
        # fallback: remove oldest-expiring keys
        for k, _ in sorted(self._store.items(), key=lambda kv: kv[1][0])[: max(1, self.max_size // 4)]:
            self._store.pop(k, None)
