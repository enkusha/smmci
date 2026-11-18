"""
Request-level security: CSRF protection and secret-key check.

CSRF: the session cookie is sent automatically by the browser, and in
production it is SameSite=None (frontend and API on different domains), so a
malicious site could try to make the user's browser send a POST. Browsers
always attach an Origin (or at least Referer) header to cross-site POST/PUT/
PATCH/DELETE requests, and a page cannot forge it. Such requests are
therefore rejected unless they come from the frontend's own origin.
Requests without either header (curl, server-to-server, tests) carry no
browser cookie risk and are allowed.
"""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import settings

logger = logging.getLogger(__name__)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_EXAMPLE_SECRETS = {"change_this_to_a_random_secret_key_minimum_32_chars", "secret", "changeme"}


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


class OriginCheckMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, allowed_origins: list[str]):
        super().__init__(app)
        self.allowed = {o.rstrip("/") for o in allowed_origins}

    async def dispatch(self, request, call_next):
        if request.method in UNSAFE_METHODS:
            origin = request.headers.get("origin")
            if not origin or origin == "null":
                referer = request.headers.get("referer")
                origin = _origin_of(referer) if referer else origin
            if origin and origin.rstrip("/") not in self.allowed:
                logger.warning("[Security] Blocked %s %s from origin %s", request.method, request.url.path, origin)
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Request blocked: it did not come from the application."},
                )
        return await call_next(request)


def check_session_secret() -> None:
    """Refuse to start in production with a weak session secret."""
    key = settings.session_secret_key or ""
    weak = len(key) < 32 or key in _EXAMPLE_SECRETS
    if weak and settings.is_production:
        raise RuntimeError("SESSION_SECRET_KEY must be a random value of at least 32 characters in production.")
    if weak:
        logger.warning("SESSION_SECRET_KEY is short or an example value — fine for development, not for production.")
