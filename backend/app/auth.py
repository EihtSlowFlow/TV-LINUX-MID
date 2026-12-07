import os
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader

PIN_ENV_VAR = "TV_REMOTE_PIN"
PIN_HEADER_NAME = "X-TV-Pin"
MAX_PIN_LENGTH = 64
MAX_FAILED_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 60.0

_pin_header_scheme = APIKeyHeader(name=PIN_HEADER_NAME, auto_error=False)
_attempts_lock = threading.Lock()
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)


class PinRateLimitError(RuntimeError):
    """Raised when a client IP exceeds the allowed failed PIN attempt budget."""


def reset_auth_state() -> None:
    """Clear tracked failed PIN attempts (used in tests)."""
    with _attempts_lock:
        _failed_attempts.clear()


def get_configured_pin() -> str | None:
    """Return the active LAN PIN from the environment, or None when auth is disabled."""
    raw = os.environ.get(PIN_ENV_VAR, "").strip()
    return raw if raw else None


def is_pin_required() -> bool:
    return get_configured_pin() is not None


def _prune_attempts(bucket: deque[float], now: float) -> None:
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    while bucket and bucket[0] <= cutoff:
        bucket.popleft()


def _is_rate_limited(client_ip: str, now: float) -> bool:
    with _attempts_lock:
        bucket = _failed_attempts.get(client_ip)
        if not bucket:
            return False
        _prune_attempts(bucket, now)
        if not bucket:
            del _failed_attempts[client_ip]
            return False
        return len(bucket) >= MAX_FAILED_ATTEMPTS


def _record_failure(client_ip: str, now: float) -> None:
    with _attempts_lock:
        bucket = _failed_attempts[client_ip]
        _prune_attempts(bucket, now)
        bucket.append(now)


def _clear_failures(client_ip: str) -> None:
    with _attempts_lock:
        _failed_attempts.pop(client_ip, None)


def get_client_ip(client: object | None) -> str:
    host = getattr(client, "host", None)
    return str(host) if host else "unknown"


def verify_pin_candidate(candidate: str | None, client_ip: str) -> bool:
    """Validate candidate against TV_REMOTE_PIN in constant time with per-IP rate limiting."""
    expected = get_configured_pin()
    if expected is None:
        return True

    now = time.monotonic()
    if _is_rate_limited(client_ip, now):
        raise PinRateLimitError("Too many PIN attempts")

    if not candidate:
        return False

    if len(candidate) > MAX_PIN_LENGTH:
        _record_failure(client_ip, now)
        return False

    if secrets.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8")):
        _clear_failures(client_ip)
        return True

    _record_failure(client_ip, now)
    return False


def require_pin(
    request: Request,
    provided_pin: str | None = Depends(_pin_header_scheme),
) -> None:
    """FastAPI dependency enforcing X-TV-Pin when TV_REMOTE_PIN is configured."""
    if not is_pin_required():
        return

    client_ip = get_client_ip(request.client)
    try:
        is_valid = verify_pin_candidate(provided_pin, client_ip)
    except PinRateLimitError as exc:
        raise HTTPException(status_code=429, detail="Too many PIN attempts") from exc

    if not is_valid:
        detail = "Invalid PIN" if provided_pin else "PIN required"
        raise HTTPException(status_code=401, detail=detail)

