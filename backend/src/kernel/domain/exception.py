"""Domain-layer exception."""

from kernel.errors import AppException


class DomainException(AppException):
    """Raised when a domain invariant is violated.

    Point to an error from the bounded-context catalog, not ``GeneralErrors``.
    """
