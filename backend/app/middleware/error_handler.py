"""
QR Emergency Alert System - Global Error Handlers

Exception handlers registered on the FastAPI app instance via
app.add_exception_handler() in main.py.
"""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> PlainTextResponse:
    """Handle HTTP exceptions (404, etc.).

    Returns 'Page not found' for 404 errors. For other HTTP errors,
    returns the exception detail as plain text.

    Args:
        request: The incoming request.
        exc: The HTTP exception raised.

    Returns:
        PlainTextResponse with appropriate status code.
    """
    if exc.status_code == 404:
        return PlainTextResponse("Page not found", status_code=404)
    return PlainTextResponse(str(exc.detail), status_code=exc.status_code)


async def storage_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """The database cannot be reached. Say so, and point to 112."""
    return JSONResponse(
        {"error": "The service cannot reach its data right now. Try again in a moment. In an emergency call 112. "
                  "अभी जानकारी नहीं मिल रही। थोड़ी देर में फिर कोशिश करें। आपातकाल में 112 पर कॉल करें।"},
        status_code=503,
        headers={"Retry-After": "3"},
    )


async def generic_exception_handler(
    request: Request, exc: Exception
) -> PlainTextResponse:
    """Handle unhandled exceptions (500 Internal Server Error).

    Args:
        request: The incoming request.
        exc: The unhandled exception.

    Returns:
        PlainTextResponse with 500 status code.
    """
    logger.exception("Server error: %s", exc)
    return PlainTextResponse("Internal server error", status_code=500)
