import hashlib
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def get_request_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return (request.META.get("REMOTE_ADDR") or "unknown").strip()


def _make_key(prefix: str, *parts: str) -> str:
    raw = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"throttle:{prefix}:{digest}"


def is_honeypot_filled(request, field_name: str = "website") -> bool:
    return bool(request.POST.get(field_name, "").strip())


def is_valid_email(value: str) -> bool:
    if not value:
        return False
    try:
        validate_email(value)
        return True
    except ValidationError:
        return False


def is_rate_limited(
    request,
    action: str,
    limit: int = 5,
    window_seconds: int = 600,
    key_extra: str = "",
) -> bool:
    """Fixed-window cache rate limiter keyed by IP + action (+ optional extra)."""
    ip = get_request_ip(request)
    key = _make_key(action, ip, key_extra)
    if cache.add(key, 1, timeout=window_seconds):
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return False
    return count > limit


def is_login_locked(request, username: str, limit: int = 5, window_seconds: int = 900) -> bool:
    ip = get_request_ip(request)
    key = _make_key("login_fail", ip, (username or "").strip().lower())
    return (cache.get(key) or 0) >= limit


def record_login_failure(request, username: str, window_seconds: int = 900) -> int:
    ip = get_request_ip(request)
    key = _make_key("login_fail", ip, (username or "").strip().lower())
    if cache.add(key, 1, timeout=window_seconds):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return 1


def clear_login_failures(request, username: str) -> None:
    ip = get_request_ip(request)
    key = _make_key("login_fail", ip, (username or "").strip().lower())
    cache.delete(key)
