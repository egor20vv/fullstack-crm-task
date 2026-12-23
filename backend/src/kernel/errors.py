"""Error catalog: stable codes without transport details.

Declare a catalog next to the bounded context and raise a layer exception:

    class OrderErrors(Errors):
        CANNOT_CANCEL = Error(1, "Order cannot be cancelled")

    raise DomainException(OrderErrors.CANNOT_CANCEL, cause=f"order {uid}")

HTTP status is assigned in ``common.http``, not here.
"""

from dataclasses import dataclass, replace
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class Error:
    """Stable machine-readable error inside a catalog group."""

    code: int
    message: str
    group: str = ""

    def __eq__(self, other: object) -> bool:
        """Compare by group and code so copies still match the catalog entry."""
        if not isinstance(other, Error):
            return NotImplemented
        return (self.group, self.code) == (other.group, other.code)

    def __hash__(self) -> int:
        """Hash by identity of the catalog entry."""
        return hash((self.group, self.code))


class Errors:
    """Namespace of ``Error`` constants.

    Subclass and declare ``Error`` attributes. The group name is taken from
    ``GROUP_NAME`` or derived from the class name (``OrderErrors`` → ``order``).
    """

    GROUP_NAME: ClassVar[str] = ""

    def __init_subclass__(cls) -> None:
        """Assign a group name to every ``Error`` attribute."""
        group = cls.GROUP_NAME.lower() or cls.__name__.lower().removesuffix("errors")
        for name, value in vars(cls).items():
            if name.startswith("_") or not isinstance(value, Error):
                continue
            setattr(cls, name, replace(value, group=group))


class GeneralErrors(Errors):
    """Cross-cutting errors of a use-case, not of a specific aggregate."""

    GROUP_NAME = "general"

    INTERNAL_ERROR = Error(0, "Internal error")
    NOT_FOUND = Error(1, "Not found")
    ALREADY_EXISTS = Error(2, "Already exists")
    VALIDATION_ERROR = Error(3, "Validation error")
    AUTHENTICATION_ERROR = Error(4, "Authentication error")
    NOT_IMPLEMENTED = Error(5, "Not implemented")


class AppException(Exception):
    """Exception that points to a catalog entry.

    ``cause`` is an instance-specific detail. It does not copy the catalog
    entry and is not a transport field.
    """

    def __init__(self, error: Error, *, cause: str | None = None) -> None:
        """Create an exception from a catalog ``error``.

        Args:
            error: Catalog entry.
            cause: Optional details of this specific failure.
        """
        self.error = error
        self.cause = cause
        super().__init__(self._format())

    def _format(self) -> str:
        message = f"[{self.error.group} #{self.error.code}]: {self.error.message}"
        if self.cause:
            message += f" — {self.cause}"
        return message


__all__ = ["AppException", "Error", "Errors", "GeneralErrors"]
