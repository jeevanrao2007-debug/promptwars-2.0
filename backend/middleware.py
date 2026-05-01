"""Security headers and rate-limiting middleware for the FastAPI application.

Extracted from main.py for modularity and testability.
"""

from collections.abc import Awaitable, Callable

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# ---------------------------------------------------------------------------
# Rate limiter (shared instance used by endpoint decorators in main.py)
# ---------------------------------------------------------------------------
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["120/minute"],
    storage_uri="memory://",
)


# ---------------------------------------------------------------------------
# Security headers middleware
# ---------------------------------------------------------------------------
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply security headers to every response.

    Selective CSP allows Swagger UI (/docs and /openapi) to function while
    maintaining a strict policy for all other API routes. Swagger UI requires
    unsafe-inline and unsafe-eval for some assets and dynamic execution.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Attach security headers based on the request path.

        Args:
            request (Request): Incoming request object.
            call_next (Callable[[Request], Awaitable[Response]]):
                Next middleware or handler.

        Returns:
            Response: Response with attached security headers.
        """
        response = await call_next(request)
        path = request.url.path

        # Common headers across all routes
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Strict-Transport-Security"] = (
            "max-age=63072000; includeSubDomains; preload"
        )
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(self)"
        )

        if path.startswith(("/docs", "/openapi")):
            response.headers["Cache-Control"] = "public, max-age=60"
            # RELAXED headers for Swagger UI
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self' https:; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https:; "
                "style-src 'self' 'unsafe-inline' https:; "
                "img-src 'self' data: https:; "
                "connect-src 'self' https:;"
            )
        elif path.startswith("/health"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
            # RELAXED headers for health checks
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self' https:; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https:; "
                "style-src 'self' 'unsafe-inline' https:; "
                "img-src 'self' data: https:; "
                "connect-src 'self' https:;"
            )
        else:
            # STRICT headers for standard API routes
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            # Ensure strictly self-hosted resources for core API routes
            response.headers["Content-Security-Policy"] = "default-src 'self';"

        return response
