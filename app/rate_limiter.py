"""Sliding-window rate limiter."""
import math
import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window: float, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = clock()

    def hit(self, key: str) -> int:
        """Record a request for `key`. Returns 0 if allowed, else seconds to wait."""
        now = self.clock()
        with self._lock:
            self._sweep(now)
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                # Wait until the oldest request in the window expires.
                return max(1, math.ceil(self.window - (now - q[0])))
            q.append(now)
            return 0

    def _sweep(self, now: float) -> None:
        """Drop idle clients once per window so memory doesn't grow unbounded."""
        if now - self._last_sweep < self.window:
            return
        self._last_sweep = now
        for key in [k for k, q in self._hits.items() if not q or now - q[-1] >= self.window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowRateLimiter(limit=5, window=60)

TRUST_PROXY = os.getenv("TRUST_PROXY", "false").lower() == "true"


def client_ip(request: Request) -> str:
    # X-Forwarded-For is client-controlled, so only trust it behind a known proxy.
    if TRUST_PROXY and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_create_limit(request: Request) -> None:
    """Dependency applied ONLY to link creation; redirects are never limited."""
    retry_after = limiter.hit(client_ip(request))
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail=f"Too many links created. Slow down and retry in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
