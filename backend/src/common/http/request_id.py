"""Request correlation id for logs and inter-service calls.

The same ``X-Request-ID`` is accepted from an upstream service (or API
gateway) and sent back on the response. Downstream HTTP clients should
forward this header so one id traces a command across processes.
``X-Correlation-ID`` is accepted as an inbound alias.
"""

from collections.abc import Awaitable, Callable
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp


REQUEST_ID_HEADER = "X-Request-ID"
CORRELATION_ID_HEADER = "X-Correlation-ID"


def get_request_id() -> str | None:
    """Return the id bound to the current request, if any."""
    value = structlog.contextvars.get_contextvars().get("request_id")
    return value if isinstance(value, str) else None


def resolve_request_id(request: Request) -> str:
    """Reuse an inbound id or create a new one."""
    incoming = request.headers.get(REQUEST_ID_HEADER) or request.headers.get(
        CORRELATION_ID_HEADER
    )
    if incoming:
        return incoming
    return str(uuid4())


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Bind ``request_id`` to structlog contextvars and the response."""

    def __init__(self, app: ASGIApp) -> None:
        """Create middleware."""
        super().__init__(app)

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Attach a request id for the duration of one HTTP call."""
        structlog.contextvars.clear_contextvars()
        request_id = resolve_request_id(request)
        structlog.contextvars.bind_contextvars(request_id=request_id)
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


def register_request_id(app: FastAPI) -> None:
    """Install request-id middleware."""
    app.add_middleware(RequestIdMiddleware)
