import hashlib
import io
import ipaddress
import os
import re
from collections import Counter
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.db.models import Count
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser, AllowAny
from rest_framework.response import Response
import datetime
from PIL import Image, ImageDraw

from .models import PageVisit
from .throttle import get_request_ip, is_rate_limited
from apps.hero.models import Hero


def round_favicon_view(request):
    """
    Generates and returns a crisp circular PNG favicon (with transparent background)
    from the active Hero profile image.
    Caches the generated circular image in MEDIA_ROOT for high performance.
    """
    hero = Hero.objects.filter(is_active=True).first()
    if not hero or not hero.profile_image:
        return redirect(f"{settings.STATIC_URL}images/favicon.svg")

    timestamp = int(hero.updated_at.timestamp()) if hero.updated_at else 1
    cache_dir = os.path.join(settings.MEDIA_ROOT, "favicons")
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"favicon_{hero.id}_{timestamp}.png")

    if os.path.exists(cache_file):
        try:
            with open(cache_file, "rb") as f:
                content = f.read()
            response = HttpResponse(content, content_type="image/png")
            response["Cache-Control"] = "public, max-age=86400"
            return response
        except Exception:
            pass

    try:
        source_path = hero.profile_image.path
        if not os.path.exists(source_path):
            return redirect(hero.profile_image.url)

        with Image.open(source_path) as img:
            img = img.convert("RGBA")
            # Center crop to 1:1 square
            size = min(img.size)
            left = (img.width - size) // 2
            top = (img.height - size) // 2
            img = img.crop((left, top, left + size, top + size))

            # 192x192 high-res favicon
            fav_size = 192
            img = img.resize((fav_size, fav_size), Image.Resampling.LANCZOS)

            # Circular mask with 4x antialiased supersampling
            scale = 4
            mask = Image.new("L", (fav_size * scale, fav_size * scale), 0)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((0, 0, fav_size * scale, fav_size * scale), fill=255)
            mask = mask.resize((fav_size, fav_size), Image.Resampling.LANCZOS)

            img.putalpha(mask)

            # Remove stale cached favicons for this hero before writing the new one
            prefix = f"favicon_{hero.id}_"
            for existing_name in os.listdir(cache_dir):
                if existing_name.startswith(prefix) and existing_name.endswith(".png"):
                    stale_path = os.path.join(cache_dir, existing_name)
                    if stale_path != cache_file:
                        try:
                            os.remove(stale_path)
                        except OSError:
                            pass

            # Save to disk cache
            img.save(cache_file, format="PNG", optimize=True)

            buffer = io.BytesIO()
            img.save(buffer, format="PNG", optimize=True)
            content = buffer.getvalue()

        response = HttpResponse(content, content_type="image/png")
        response["Cache-Control"] = "public, max-age=86400"
        return response
    except Exception:
        return redirect(hero.profile_image.url)



def health_check(request):
    """
    Lightweight health check endpoint for uptime monitoring.
    Returns 200 OK with minimal processing.
    """
    return JsonResponse({"status": "ok"}, status=200)


def robots_txt_view(request):
    """Returns robots.txt disallowing admin/dashboard routes and advertising sitemap.xml (§8)."""
    sitemap_url = request.build_absolute_uri("/sitemap.xml")
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /dashboard/",
        "Disallow: /django-admin/",
        "Disallow: /admin/",
        "",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


from django.core.cache import cache

_BOT_UA_RE = re.compile(
    r"(?:bot|crawl|spider|preview|slurp|mediapartners|headlesschrome|lighthouse)",
    re.IGNORECASE,
)


def get_client_ip(request) -> str:
    """Extract client IP safely via CF-Connecting-IP, right-most proxy XFF, or REMOTE_ADDR."""
    ip = get_request_ip(request)
    return "" if ip == "unknown" else ip


def is_private_ip(ip: str) -> bool:
    """Returns True for loopback, private LAN (RFC1918 / RFC4193), link-local, or empty IPs."""
    if not ip:
        return True
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return True
    return bool(addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved)


def hash_visitor_ip(ip: str, for_date=None) -> str:
    """
    Produces a non-reversible 16-char daily-salted SHA-256 visitor hash (Phase 3 privacy).
    Raw visitor IPs are never persisted to the database.
    """
    cleaned = (ip or "").strip()
    if not cleaned:
        return ""
    day = for_date or timezone.localdate()
    daily_salt = f"{settings.SECRET_KEY}:{day.isoformat()}"
    return hashlib.sha256(f"{cleaned}|{daily_salt}".encode("utf-8")).hexdigest()[:16]


def is_bot_user_agent(user_agent: str) -> bool:
    return bool(_BOT_UA_RE.search(user_agent or ""))


def resolve_ip_location(ip, request=None):
    """
    Zero-blocking, privacy-preserving country resolution (P2-4).
    Uses Cloudflare's CF-IPCountry header (0 ms, no outbound HTTP calls).
    """
    if is_private_ip(ip):
        return "Local / Direct", ""

    if request:
        cf_country = (request.META.get("HTTP_CF_IPCOUNTRY") or "").strip().upper()
        cf_city = (request.META.get("HTTP_CF_IPCITY") or "").strip()
        if cf_country and cf_country not in ("XX", "T1"):
            return cf_country, cf_city

    return "Unknown", ""


import logging
import unicodedata

logger = logging.getLogger(__name__)


def _sanitize_analytic_string(val, max_len=100) -> str:
    """
    Cleans and normalizes analytics strings.
    Converts accented unicode characters (e.g. 'ā' -> 'a') so that legacy or strict
    MySQL charsets (latin1/utf8mb3) never crash with DataError 1366.
    """
    if not val:
        return ""
    val_str = str(val).strip()
    # NFKD decomposes accented characters e.g. 'ā' -> 'a' + combining macron
    ascii_transliterated = unicodedata.normalize("NFKD", val_str).encode("ascii", "ignore").decode("ascii").strip()
    if ascii_transliterated:
        return ascii_transliterated[:max_len]
    return val_str[:max_len]


@api_view(["POST"])
@permission_classes([AllowAny])
def record_visit(request):
    """
    Public endpoint — called silently in background on page load.
    Privacy & accuracy rules (Phase 3 + P2-4):
    - Ignores bots/crawlers/link-previews via User-Agent check
    - Never stores raw IPs: stores daily-salted sha256(ip + daily_salt)[:16]
    - Deduplicates repeat views of the same page by the same visitor within 30 minutes
    - Never makes blocking outbound GeoIP HTTP calls
    """
    if is_bot_user_agent(request.META.get("HTTP_USER_AGENT", "")):
        return Response({"ok": True}, status=200)

    if is_rate_limited(request, "record_visit", limit=60, window_seconds=60):
        return Response({"ok": True}, status=200)

    try:
        page = _sanitize_analytic_string(request.data.get("page", "home"), 80) or "home"
        referrer = _sanitize_analytic_string(request.data.get("referrer", ""), 255)
        ip = get_client_ip(request)
        visitor_hash = hash_visitor_ip(ip)

        # Deduplicate same visitor + same page within 30 minutes (1800 s)
        if visitor_hash:
            dedup_key = f"visit_dedup:{visitor_hash}:{hashlib.sha256(page.encode('utf-8')).hexdigest()[:16]}"
            if not cache.add(dedup_key, 1, timeout=1800):
                return Response({"ok": True}, status=200)

        country, city = resolve_ip_location(ip, request)

        clean_country = _sanitize_analytic_string(country, 100) or "Unknown"
        clean_city = _sanitize_analytic_string(city, 100)

        try:
            PageVisit.objects.create(
                page=page,
                referrer=referrer,
                ip_address=visitor_hash,
                country=clean_country,
                city=clean_city,
            )
        except Exception as db_err:
            logger.warning("Retrying PageVisit with strict ASCII fallback: %s", db_err)
            safe_page = page.encode("ascii", "ignore").decode("ascii") or "home"
            safe_referrer = referrer.encode("ascii", "ignore").decode("ascii")
            safe_country = clean_country.encode("ascii", "ignore").decode("ascii") or "Unknown"
            safe_city = clean_city.encode("ascii", "ignore").decode("ascii")

            PageVisit.objects.create(
                page=safe_page[:80],
                referrer=safe_referrer[:255],
                ip_address=visitor_hash,
                country=safe_country[:100],
                city=safe_city[:100],
            )
    except Exception as e:
        logger.warning("Failed to record visit analytics: %s", e)

    return Response({"ok": True}, status=200)


@api_view(["GET"])
@permission_classes([IsAdminUser])
def analytics_summary(request):
    """Admin-only — aggregated page views and unique visitors (MySQL timezone-table safe)."""
    now = timezone.localtime(timezone.now())
    today = now.date()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_tomorrow = start_of_today + datetime.timedelta(days=1)

    days_30_ago = today - datetime.timedelta(days=29)
    days_7_ago = today - datetime.timedelta(days=6)
    start_30 = start_of_today - datetime.timedelta(days=29)
    start_7 = start_of_today - datetime.timedelta(days=6)

    qs_30 = PageVisit.objects.filter(timestamp__gte=start_30)
    qs_7 = PageVisit.objects.filter(timestamp__gte=start_7)
    unique_visitors_30d = qs_30.exclude(ip_address="").values("ip_address").distinct().count()

    # Aggregate daily and hourly counts in Python using localtime()
    daily_counts = Counter()
    hourly_counts = Counter()
    for ts in qs_30.values_list("timestamp", flat=True):
        if ts is None:
            continue
        local_dt = timezone.localtime(ts)
        local_d = local_dt.date()
        daily_counts[local_d] += 1
        if local_d == today:
            hourly_counts[local_dt.hour] += 1

    daily_full = []
    for i in range(30):
        d = days_30_ago + datetime.timedelta(days=i)
        daily_full.append({"date": str(d), "visits": daily_counts.get(d, 0)})

    # Top pages (all time)
    top_pages = (
        PageVisit.objects
        .values("page")
        .annotate(count=Count("id"))
        .order_by("-count")[:8]
    )

    hourly_full = [{"hour": f"{h:02d}:00", "visits": hourly_counts.get(h, 0)} for h in range(24)]

    return Response({
        "total":                PageVisit.objects.count(),
        "today":                PageVisit.objects.filter(timestamp__gte=start_of_today, timestamp__lt=start_of_tomorrow).count(),
        "last_7_days":          qs_7.count(),
        "last_30_days":         qs_30.count(),
        "unique_visitors_30d":  unique_visitors_30d,
        "daily_30":             daily_full,
        "hourly_today":         hourly_full,
        "top_pages":            list(top_pages),
    })
