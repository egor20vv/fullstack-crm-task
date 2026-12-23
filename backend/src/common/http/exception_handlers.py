"""Map layer exceptions to HTTP responses."""

from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from common.http.request_id import get_request_id
from common.http.status import http_status_for
from kernel.application.exception import ApplicationException, InfrastructureException
from kernel.errors import AppException, Error, GeneralErrors


def error_payload(error: Error, cause: str | None = None) -> dict[str, object]:
    """Build the public JSON envelope for a catalog error."""
    payload: dict[str, object] = {
        "error_group": error.group,
        "error_code": error.code,
        "message": error.message,
        "cause": cause,
    }
    request_id = get_request_id()
    if request_id is not None:
        payload["request_id"] = request_id
    return payload


def register_exception_handlers(
    app: FastAPI,
    *,
    http_status: Mapping[Error, int] | None = None,
) -> None:
    """Attach handlers that keep the JSON error shape consistent.

    Args:
        app: FastAPI application.
        http_status: Optional overrides for domain or service errors.
            ``GeneralErrors`` already have defaults (404, 409, 422, ...).
    """

    @app.exception_handler(AppException)
    async def handle_app_exception(
        _request: Request, exc: AppException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=http_status_for(exc, http_status),
            content=error_payload(exc.error, exc.cause),
        )

    @app.exception_handler(InfrastructureException)
    async def handle_infrastructure_exception(
        _request: Request, _exc: InfrastructureException
    ) -> JSONResponse:
        error = GeneralErrors.INTERNAL_ERROR
        return JSONResponse(
            status_code=http_status_for(ApplicationException(error), http_status),
            content=error_payload(error),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        cause = "; ".join(
            f"{'.'.join(str(part) for part in err.get('loc', ()))}: {err.get('msg')}"
            for err in exc.errors()
        )
        error = GeneralErrors.VALIDATION_ERROR
        return JSONResponse(
            status_code=http_status_for(ApplicationException(error), http_status),
            content=error_payload(error, cause),
        )
