"""In-memory review limits: per visitor and for the whole app, over 24 hours.

Counts live in this process only. They reset whenever the server restarts,
redeploys or sleeps, and are not shared between multiple instances. Keep
spending limits set with the AI providers as the real cost backstop.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from app.config import settings

WINDOW_SECONDS = 24 * 60 * 60


class RateLimiter:
    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._total: deque[float] = deque()
        self._visitors: dict[str, deque[float]] = {}

    def check(self, visitor: str) -> None:
        """Raise 429 if a limit is already reached, without using up a review."""
        with self._lock:
            self._check(visitor)

    def acquire(self, visitor: str) -> None:
        """Check the limits and count one review, atomically."""
        with self._lock:
            now = self._check(visitor)
            self._total.append(now)
            self._visitors.setdefault(visitor, deque()).append(now)

    def reset(self) -> None:
        with self._lock:
            self._total.clear()
            self._visitors.clear()

    def _check(self, visitor: str) -> float:
        now = self._clock()
        self._expire(now)
        mine = self._visitors.get(visitor, ())
        if len(mine) >= settings.rate_limit_per_visitor:
            _reject(
                f"You have reached the limit of {settings.rate_limit_per_visitor} reviews "
                "in 24 hours. Please try again later."
            )
        if len(self._total) >= settings.rate_limit_total:
            _reject(
                "Easy App has reached its limit of reviews for the last 24 hours. "
                "Please try again later."
            )
        return now

    def _expire(self, now: float) -> None:
        cutoff = now - WINDOW_SECONDS
        while self._total and self._total[0] <= cutoff:
            self._total.popleft()
        for visitor, times in list(self._visitors.items()):
            while times and times[0] <= cutoff:
                times.popleft()
            if not times:
                del self._visitors[visitor]


def _reject(detail: str) -> None:
    raise HTTPException(status_code=429, detail=detail)


def visitor_id(request: Request) -> str:
    """Identify the visitor behind the hosting proxy.

    Only the configured header is trusted. The live API sits behind Cloudflare,
    which sets CF-Connecting-IP itself, replacing anything the client sends.
    X-Forwarded-For is ignored because clients can put any value in it. If the
    header is missing or invalid, the direct connection address is used.
    """
    candidates = [
        request.headers.get(settings.client_ip_header, "") if settings.client_ip_header else "",
        request.client.host if request.client else "",
    ]
    for value in candidates:
        try:
            address = ipaddress.ip_address(value.strip())
        except ValueError:
            continue
        # One household or device usually controls a whole IPv6 /64.
        if address.version == 6:
            if address.ipv4_mapped:
                return str(address.ipv4_mapped)
            return str(ipaddress.ip_network(f"{address}/64", strict=False))
        return str(address)
    return "unknown"


limiter = RateLimiter()
