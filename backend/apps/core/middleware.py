"""
Lightweight HTTP security headers middleware (FIX_AND_UPDATE_PLAN.md P7-3).
Adds Permissions-Policy and Content-Security-Policy without breaking Django admin
or the zero-FOUC inline theme / dynamic accent variable blocks.
"""

_PUBLIC_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not request.path.startswith("/django-admin/"):
            response.setdefault("Content-Security-Policy", _PUBLIC_CSP)
        return response
