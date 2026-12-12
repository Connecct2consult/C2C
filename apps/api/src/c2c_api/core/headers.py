"""Security headers for every API response (spec Part 18). The API serves JSON only."""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_BASE = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}
# JSON API: nothing may load or run from responses. The interactive docs (non-production only) need
# their own CDN assets, so they are left alone.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, hsts: bool) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.hsts = hsts

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        response = await call_next(request)
        for k, v in _BASE.items():
            response.headers.setdefault(k, v)
        path = request.url.path
        if not (path.startswith("/docs") or path == "/openapi.json"):
            response.headers.setdefault("Content-Security-Policy", _API_CSP)
        if path.startswith("/v1/"):
            # Tenant data must never be stored by browsers or shared caches.
            response.headers["Cache-Control"] = "no-store"
        if self.hsts:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response
