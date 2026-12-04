"""In-memory sliding-window rate limiter for sensitive endpoints."""

from collections import defaultdict, deque
import threading
import time
from typing import Callable

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by scope + client IP."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self.enabled: bool = True

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            bucket.append(now)


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(scope: str, max_requests: int = 10, window_seconds: int = 60) -> Callable:
    """FastAPI dependency enforcing rate limits per client IP and scope."""

    def _dependency(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        ip = forwarded or client_host
        rate_limiter.check(f"{scope}:{ip}", max_requests=max_requests, window_seconds=window_seconds)

    return _dependency
