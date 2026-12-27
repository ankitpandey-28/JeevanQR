"""Security headers, request size limits and rate limiting."""

import hashlib
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import storage
from app.config import settings
from app.db.engine import StorageUnavailable

# Pages served by Vercel directly get the same headers from vercel.json.
SECURITY_HEADERS = {
    # Pages use inline scripts and styles, so those have to stay allowed
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' https://api.cloudinary.com; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Permissions-Policy": "camera=(self), geolocation=(self), microphone=()",
    # The address of a scan page contains the person's details
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Strict-Transport-Security": "max-age=63072000",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex",
}
_API_DOCS = ("/docs", "/redoc")  # These load their scripts from another site

_MAX_BODY = 64 * 1024
_MAX_UPLOAD_BODY = 6 * 1024 * 1024
_WINDOW_SECONDS = 60
# These only read. They are POST to keep the code of the QR out of the address
_READS = ("/api/scan", "/api/scan/qr")
_MAX_TRACKED = 10_000

_recent: dict[tuple[str, str], list[float]] = {}


def _client_address(request: Request) -> str:
    # Vercel sets this header itself. Elsewhere anyone could send it.
    if settings.VERCEL is not None:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else ""


async def _is_over_limit(request: Request) -> bool:
    """Count one write: in this process, and with PostgreSQL in all of them together."""
    limit = settings.RATE_LIMIT_PER_MINUTE
    if limit <= 0:
        return False
    now = time.monotonic()
    if len(_recent) >= _MAX_TRACKED:
        for key in [key for key, times in _recent.items() if now - times[-1] > _WINDOW_SECONDS]:
            del _recent[key]
        if len(_recent) >= _MAX_TRACKED:
            _recent.clear()
    last = request.url.path.rsplit('/', 1)[-1]
    action = f"{request.method} {request.url.path.split('/')[2]} {last if last in ('location', 'delete') else ''}"
    key = (_client_address(request), action)
    times = [moment for moment in _recent.get(key, []) if now - moment < _WINDOW_SECONDS]
    if len(times) >= limit:
        return True
    _recent[key] = [*times, now]
    if not settings.uses_postgres:
        return False
    minute = int(time.time() // _WINDOW_SECONDS)
    try:
        hits = await storage.count_write(hashlib.sha256(f"{minute}|{key}".encode()).hexdigest(), 2 * _WINDOW_SECONDS)
    except StorageUnavailable:
        return False  # The count above still applies
    return hits > limit


async def _refuse(request: Request) -> JSONResponse | None:
    path = request.url.path
    # Reading is never limited: in an accident many people may scan from one
    # mobile network address, and the details must always open.
    if not path.startswith("/api/") or request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    length = request.headers.get("content-length", "0")
    allowed = _MAX_UPLOAD_BODY if path == "/api/upload-photo" else _MAX_BODY
    if not length.isdecimal() or int(length) > allowed:
        return JSONResponse({"error": "Too much data was sent"}, status_code=413)
    if path not in _READS and await _is_over_limit(request):
        return JSONResponse(
            {"error": "Too many requests. Please wait a minute. बहुत सारे अनुरोध। कृपया एक मिनट रुकें।"},
            status_code=429,
            headers={"Retry-After": str(_WINDOW_SECONDS)},
        )
    return None


def add_security(app: FastAPI) -> None:
    """Install the checks on an app."""

    @app.middleware("http")
    async def security(request: Request, call_next):
        response = await _refuse(request) or await call_next(request)
        path = request.url.path
        for name, value in SECURITY_HEADERS.items():
            if name == "Content-Security-Policy" and path.startswith(_API_DOCS):
                continue
            if name == "Strict-Transport-Security" and settings.VERCEL is not None:
                continue  # Vercel sends its own, which also covers subdomains
            response.headers.setdefault(name, value)
        if path.startswith(("/api/", "/scan", "/photo/", "/uploads/")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
