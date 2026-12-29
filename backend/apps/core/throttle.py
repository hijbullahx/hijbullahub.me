import hashlib
import ipaddress
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def _parse_valid_ip(candidate: str) -> str:
    raw = (candidate or "").strip()
    if not raw:
        return ""
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return ""


def get_request_ip(request) -> str:
    """
    Extract client IP safely without trusting spoofable left-most X-Forwarded-For entries:
    1. Cloudflare's verified CF-Connecting-IP header (if present & valid IP)
    2. Right-most valid IP in X-Forwarded-For (added by the edge reverse proxy)
    3. Direct REMOTE_ADDR
    """
    cf_ip = _parse_valid_ip(request.META.get("HTTP_CF_CONNECTING_IP", ""))
    if cf_ip:
        return cf_ip

    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        parts = [part.strip() for part in xff.split(",") if part.strip()]
        for part in reversed(parts):
            parsed = _parse_valid_ip(part)
            if parsed:
                return parsed

    remote = _parse_valid_ip(request.META.get("REMOTE_ADDR", ""))
    if remote:
        return remote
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
