"""Base DTO for immutable domain data."""

from pydantic import BaseModel, ConfigDict


class DomainDTO(BaseModel):
    """Frozen domain data object.

    Use for value objects, events, filters and other immutable domain data.
    Entities are mutable and live in ``entity``.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        arbitrary_types_allowed=True,
    )
