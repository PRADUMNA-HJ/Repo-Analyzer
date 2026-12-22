"""Lightweight sliding-window rate limiter for AI, scanning, and planning endpoints."""
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict
from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe per-key in-memory sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, label: str = "endpoint") -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {label}. Maximum {self.max_requests} requests per {self.window_seconds}s.",
                )
            q.append(now)


def get_client_rate_key(request_client_host: str | None, user_id: str | None) -> str:
    return f"user:{user_id}" if user_id else f"ip:{request_client_host or 'unknown'}"
