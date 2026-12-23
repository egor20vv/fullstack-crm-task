"""Domain events."""

from pydantic import Field

from kernel.domain.dtos import DomainDTO
from kernel.domain.value_objects import DateTime, IdentityUUID


class DomainEvent(DomainDTO):
    """Something that happened inside the domain.

    Collect events on an aggregate and publish them after a successful commit.
    """

    uid: IdentityUUID = Field(default_factory=IdentityUUID.next_id)
    occurred_at: DateTime = Field(default_factory=DateTime.now)

    def topic(self) -> str:
        """Return a routing key for this event. Override when needed."""
        return self.__class__.__name__
