import time
from typing import Dict, List, Optional
from fastapi import Request, HTTPException, status
from app.config import settings


class SlidingWindowRateLimiter:
    """
    In-memory sliding window rate limiter for endpoint protection.
    Tracks timestamps of incoming requests per identifier (e.g. IP or user ID).
    """

    def __init__(self):
        self._history: Dict[str, List[float]] = {}

    def is_allowed(self, key: str, max_requests: int, window_seconds: int = 60) -> tuple[bool, int]:
        """
        Check if a request under `key` is allowed.
        Returns (is_allowed, retry_after_seconds).
        """
        if not settings.RATE_LIMIT_ENABLED:
            return True, 0

        now = time.time()
        window_start = now - window_seconds

        # Get existing timestamps and prune expired ones
        timestamps = self._history.get(key, [])
        valid_timestamps = [ts for ts in timestamps if ts > window_start]

        if len(valid_timestamps) >= max_requests:
            earliest = valid_timestamps[0]
            retry_after = max(1, int(earliest + window_seconds - now))
            self._history[key] = valid_timestamps
            return False, retry_after

        valid_timestamps.append(now)
        self._history[key] = valid_timestamps
        return True, 0

    def reset(self):
        """Clear all rate limit history (useful for test isolation)."""
        self._history.clear()


limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    """Extract client IP, taking into account standard reverse proxy headers."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def check_rate_limit(
    request: Request,
    max_requests: int,
    window_seconds: int = 60,
    key_prefix: str = "general",
    user_id: Optional[str] = None
):
    """
    Check rate limit for a request. Raises HTTPException(429) if exceeded.
    """
    identifier = user_id if user_id else get_client_ip(request)
    key = f"{key_prefix}:{identifier}"

    allowed, retry_after = limiter.is_allowed(key, max_requests, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {key_prefix}. Please try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)}
        )
