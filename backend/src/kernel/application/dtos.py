"""Application DTOs used by use-cases and presentation mapping."""

from typing import Self

from pydantic import BaseModel, ConfigDict


class ApplicationDTO(BaseModel):
    """Mutable application DTO.

    Presentation and handlers exchange these objects. Map from a domain
    model with ``from_domain``.
    """

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    @classmethod
    def from_domain(cls, value: object) -> Self:
        """Build a DTO from a domain model or another DTO."""
        if isinstance(value, cls):
            return value
        return cls.model_validate(value)

    @classmethod
    def from_domain_many(cls, values: list[object]) -> list[Self]:
        """Build a list of DTOs from domain models."""
        return [cls.from_domain(value) for value in values]
