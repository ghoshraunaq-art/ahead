import logging
import traceback
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import PlainTextResponse


logger = logging.getLogger("ahead.api")


def _safe_frame_summary(exc: Exception) -> str:
    """Return code locations without exception messages or request-local values."""
    frames = traceback.extract_tb(exc.__traceback__)[-8:]
    return " <- ".join(
        f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
        for frame in frames
    )


def log_internal_failure(
    exc: Exception,
    *,
    operation: str,
    route: str = "unknown",
    method: str = "unknown",
) -> None:
    """Log operational context without exception text, secrets, or request data."""
    logger.error(
        "Internal failure operation=%s exception_type=%s method=%s route=%s frames=%s",
        operation,
        type(exc).__name__,
        method,
        route,
        _safe_frame_summary(exc),
    )


def internal_server_error(exc: Exception, *, operation: str) -> HTTPException:
    log_internal_failure(exc, operation=operation)
    return HTTPException(
        status_code=500,
        detail="Internal server error",
    )


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> PlainTextResponse:
    route = request.scope.get("route")
    log_internal_failure(
        exc,
        operation="request",
        route=getattr(route, "path", "unmatched"),
        method=request.method,
    )
    # Keep Starlette's existing plain-text 500 response contract.
    return PlainTextResponse("Internal Server Error", status_code=500)
