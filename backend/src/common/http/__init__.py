"""HTTP helpers shared by presentation modules."""

from common.http.exception_handlers import register_exception_handlers
from common.http.request_id import (
    REQUEST_ID_HEADER,
    get_request_id,
    register_request_id,
)
from common.http.router import create_router
from common.http.status import DEFAULT_HTTP_STATUS, http_status_for


__all__ = [
    "DEFAULT_HTTP_STATUS",
    "REQUEST_ID_HEADER",
    "create_router",
    "get_request_id",
    "http_status_for",
    "register_exception_handlers",
    "register_request_id",
]
