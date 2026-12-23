"""HTTP status mapping for catalog errors. Presentation-only."""

from collections.abc import Mapping

from kernel.application.exception import ApplicationException
from kernel.domain.exception import DomainException
from kernel.errors import AppException, Error, GeneralErrors


DEFAULT_HTTP_STATUS: dict[Error, int] = {
    GeneralErrors.INTERNAL_ERROR: 500,
    GeneralErrors.NOT_FOUND: 404,
    GeneralErrors.ALREADY_EXISTS: 409,
    GeneralErrors.VALIDATION_ERROR: 422,
    GeneralErrors.AUTHENTICATION_ERROR: 401,
    GeneralErrors.NOT_IMPLEMENTED: 501,
}

_DOMAIN_DEFAULT_STATUS = 409
_APPLICATION_DEFAULT_STATUS = 400
_UNKNOWN_STATUS = 500


def http_status_for(
    exc: AppException,
    extra: Mapping[Error, int] | None = None,
) -> int:
    """Return an HTTP status for ``exc``.

    Lookup order: ``extra``, then ``DEFAULT_HTTP_STATUS``, then a default
    by exception layer (domain → 409, application → 400, else 500).
    """
    table = DEFAULT_HTTP_STATUS if extra is None else {**DEFAULT_HTTP_STATUS, **extra}
    mapped = table.get(exc.error)
    if mapped is not None:
        return mapped
    if isinstance(exc, DomainException):
        return _DOMAIN_DEFAULT_STATUS
    if isinstance(exc, ApplicationException):
        return _APPLICATION_DEFAULT_STATUS
    return _UNKNOWN_STATUS
