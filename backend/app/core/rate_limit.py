"""In-memory sliding-window HTTP rate limiter returning HTTP 429 on excess requests."""
from __future__ import annotations

from collections import defaultdict, deque
import math
import threading
import time
from typing import Callable, Deque, Dict, Optional

from fastapi import HTTPException, Request, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    """Thread-safe per-(bucket, client_key) sliding-window request tracker."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int) -> Optional[int]:
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(math.ceil(q[0] + float(window_seconds) - now)))
                return retry_after
            q.append(now)
            if len(self._hits) > 4096:
                stale = [k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff]
                for k in stale[:1024]:
                    self._hits.pop(k, None)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def _client_identifier(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and len(auth) > 16:
        return f"{ip}:{auth[-12:]}"
    return ip


def rate_limit_dependency(
    bucket: str,
    max_requests_fn: Callable[[], int],
    window_seconds_fn: Callable[[], int] = lambda: settings.RATE_LIMIT_WINDOW_SECONDS,
) -> Callable[[Request], None]:
    """Return a FastAPI dependency that enforces a sliding-window rate limit (HTTP 429)."""

    async def _enforce(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        limit = max(1, int(max_requests_fn()))
        window = max(1, int(window_seconds_fn()))
        key = f"{bucket}:{_client_identifier(request)}"
        retry_after = rate_limiter.check(key, limit=limit, window_seconds=window)
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {bucket}. Retry after {retry_after} second(s).",
                headers={"Retry-After": str(retry_after)},
            )

    return _enforce
