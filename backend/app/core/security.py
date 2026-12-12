"""Security and request guardrails for POWERGRID SmartOps API."""

# CODEX-FIX: align API key and rate-limit guards with the /api/v1 production surface.

from __future__ import annotations

import asyncio
import hashlib
from contextvars import ContextVar
import ipaddress
import secrets
import time
from collections import defaultdict, deque
from typing import Deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

settings = get_settings()
API_PREFIX = "/api/v1"
API_KEY_HEADER = "X-API-Key"


class _InMemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, Deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(
        self,
        key: str,
        now: float,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        window_start = now - window_seconds
        async with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < window_start:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0


rate_limiter = _InMemoryRateLimiter()


def _is_exempt_path(path: str) -> bool:
    return path in {
        "/",
        "/ping",
        "/openapi.json",
        "/docs",
        "/redoc",

    }


def get_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        for header in ("x-forwarded-for", "x-real-ip"):
            raw = request.headers.get(header, "")
            for value in raw.split(","):
                candidate = value.strip()
                try:
                    ipaddress.ip_address(candidate)
                    return candidate
                except ValueError:
                    continue
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


current_user: ContextVar[str] = ContextVar("current_user")


async def enforce_api_key(request: Request) -> None:
    if _is_exempt_path(request.url.path):
        return
    if request.url.path == f"{API_PREFIX}/admin/reindex":
        # This endpoint separately validates the server-only maintenance credential.
        return
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    identity = settings.ACCESS_TOKENS.get(hashlib.sha256(token.encode()).hexdigest())
    if scheme.lower() != "bearer" or not token or not identity:
        raise HTTPException(status_code=401, detail="Sign in with your personal access token")
    user_id, role = identity
    if not user_id or role not in {"reader", "administrator"}:
        raise HTTPException(status_code=403, detail="Access denied")
    if request.method not in {"GET", "HEAD"} and (
        request.url.path.startswith(f"{API_PREFIX}/documents") or request.url.path == f"{API_PREFIX}/settings"
    ) and role != "administrator":
        raise HTTPException(status_code=403, detail="Administrator access required")
    current_user.set(user_id)
    request.state.role = role
    request.state.rate_subject = user_id


async def enforce_rate_limit(request: Request) -> None:
    if not settings.ENABLE_RATE_LIMITING or _is_exempt_path(request.url.path):
        return
    allowed, retry_after = await rate_limiter.check(
        key=("read:" if request.method == "GET" else "write:") + getattr(request.state, "rate_subject", get_client_ip(request)),
        now=time.time(),
        max_requests=settings.RATE_LIMIT_REQUESTS * (30 if request.method == "GET" else 1),
        window_seconds=settings.RATE_LIMIT_WINDOW,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
            headers={"Retry-After": str(retry_after)},
        )


check_api_key = enforce_api_key
