"""Simple in-memory sliding-window rate limiter (NFR-04).

Protects the service and the free model quota from request floods. Client
keys (IP addresses) are held in memory only for the length of the window and
are never logged or written to disk.

PoC limitations: state is per process and lost on restart; behind a proxy all
clients may share one address unless forwarded headers are trusted; a
production deployment would use a shared store (e.g. Redis) or a gateway.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        max_tracked_clients: int = 10_000,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._max_tracked_clients = max_tracked_clients
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()  # FastAPI runs sync endpoints in a thread pool

    def check(self, client_key: str) -> float | None:
        """Record a request. Return None if allowed, else seconds until a slot frees up."""
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(client_key, deque())
            self._expire(hits, now)
            if len(hits) >= self.limit:
                return max(0.0, hits[0] + self.window_seconds - now)
            hits.append(now)
            if len(self._hits) > self._max_tracked_clients:
                self._prune(now)
            return None

    def peek(self, client_key: str) -> float | None:
        """Like check(), but without recording: used to refuse clients who are already over the limit."""
        now = self._clock()
        with self._lock:
            hits = self._hits.get(client_key)
            if not hits:
                return None
            self._expire(hits, now)
            if len(hits) >= self.limit:
                return max(0.0, hits[0] + self.window_seconds - now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    @property
    def tracked_clients(self) -> int:
        return len(self._hits)

    def _expire(self, hits: deque[float], now: float) -> None:
        while hits and hits[0] <= now - self.window_seconds:
            hits.popleft()

    def _prune(self, now: float) -> None:
        """Bound memory: drop clients with no requests in the current window."""
        for key in list(self._hits):
            self._expire(self._hits[key], now)
            if not self._hits[key]:
                del self._hits[key]


def retry_after_header(seconds: float) -> str:
    return str(max(1, math.ceil(seconds)))
