"""Deal aggregate with an identity local to a run."""

from decimal import Decimal
from typing import Any

from pydantic import Field, PositiveInt, model_validator

from kernel.domain import AggregateRoot, DomainDTO
from modules.crm.domain.contacts import FileRef, PaymentRef
from modules.crm.domain.identity import ScopedId as ScopedId


class DealContact(DomainDTO):
    """Relationship with a parent or guardian."""

    contact_id: PositiveInt
    is_primary: bool
    sort: int = Field(default=0, ge=0)


class Deal(AggregateRoot[ScopedId]):
    """Persisted deal and its contact relationships."""

    uid: ScopedId = Field()
    title: str = Field(min_length=1)
    category_id: PositiveInt
    stage_id: str
    source_description: str | None = None
    opportunity: Decimal | None = Field(default=None, ge=0)
    currency_id: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    closed: bool = False
    assigned_by_id: PositiveInt | None = None
    source_id: str | None = None
    comments: str | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)
    contacts: tuple[DealContact, ...]
    payments: tuple[PaymentRef, ...] = ()
    files: tuple[FileRef, ...] = ()
    version: PositiveInt = 1
    merged_into_id: PositiveInt | None = None

    @model_validator(mode="after")
    def validate_contacts(self) -> "Deal":
        """Each deal has one primary and unique contact links."""
        if sum(contact.is_primary for contact in self.contacts) != 1:
            raise ValueError("Exactly one primary contact is required")
        if len({contact.contact_id for contact in self.contacts}) != len(self.contacts):
            raise ValueError("Contact links must be unique")
        if self.merged_into_id == self.uid.value:
            raise ValueError("A deal cannot merge into itself")
        return self

    def touch(self) -> None:
        """Invalidate old comparisons after changing the deal."""
        self.version += 1
        self.mark_updated()

    def mark_duplicate(self, primary: ScopedId) -> None:
        """Point directly to a primary deal in the same run."""
        if primary.run_id != self.uid.run_id or primary == self.uid:
            raise ValueError("Invalid primary deal")
        self.category_id = 4
        self.stage_id = "DUPLICATE"
        self.merged_into_id = primary.value
        self.touch()
