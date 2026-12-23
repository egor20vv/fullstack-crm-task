"""Application-layer and adapter exceptions."""

from kernel.errors import AppException


class ApplicationException(AppException):
    """Raised when a use-case cannot complete.

    Typical cases: not found, already exists, input rejected, unauthorized.
    Use ``GeneralErrors`` or a service-level application catalog.
    """


class InfrastructureException(Exception):
    """Technical failure of an adapter (database, broker, HTTP client).

    Not a catalog error. Presentation maps this to an internal error.
    Chain the original failure with ``raise InfrastructureException(...) from err``.
    """
