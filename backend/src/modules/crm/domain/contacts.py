"""Contact data, family keys and related records."""

import re
from datetime import date
from typing import Any, Literal

from pydantic import Field, PositiveInt

from kernel.domain import AggregateRoot, DomainDTO
from modules.crm.domain.identity import ScopedId


class Communication(DomainDTO):
    kind: Literal["PHONE", "EMAIL", "IM"]
    value_type: str
    value: str
    provider: str | None = None

    @property
    def normalized(self) -> str | None:
        """Normalize strong communication keys without guessing country codes."""
        value = self.value.strip()
        if self.kind == "PHONE":
            if not re.fullmatch(r"\+[\d\s().-]+", value):
                return None
            digits = re.sub(r"\D", "", value)
            if 7 <= len(digits) <= 15 and not digits.startswith("0"):
                return "+" + digits
            return None
        if self.kind == "EMAIL":
            return (
                value.casefold()
                if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value)
                else None
            )
        return value.casefold() if self.provider and value else None


class Contact(AggregateRoot[ScopedId]):
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birthdate: date | None = None
    assigned_by_id: PositiveInt | None = None
    source_id: str | None = None
    comments: str | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)
    communications: tuple[Communication, ...] = ()
    version: PositiveInt = 1


class PaymentRef(DomainDTO):
    kind: Literal["enrollment", "tuition"]
    external_id: str
    namespace: str = "legacy-school"


class FileRef(DomainDTO):
    role: str
    file_id: PositiveInt
    is_current: bool = False
