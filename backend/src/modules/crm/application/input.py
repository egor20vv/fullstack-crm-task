"""Import the original request format into the CRM domain."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self, get_args

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    field_validator,
    model_validator,
)

from kernel.domain import DateTime
from modules.crm.domain.contacts import Communication, Contact, FileRef, PaymentRef
from modules.crm.domain.deal import Deal, DealContact, ScopedId


FILE_ROLES = {
    "signed_agreement": True,
    "payment_proof": True,
    "birth_certificates": False,
    "academic_transcripts": False,
}
PAYMENT_FIELDS: dict[str, Literal["enrollment", "tuition"]] = {
    "payment_enrollment_id": "enrollment",
    "payment_tuition_id": "tuition",
}
CurrencyCode = Literal["USD", "EUR", "GBP", "AED", "SAR"]
CURRENCIES: set[str] = set(get_args(CurrencyCode))


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def preserve_json_types(cls, data: Any) -> Any:
        """Reject coercion of booleans, numeric strings and null identifiers."""
        if not isinstance(data, dict):
            return data
        for key in ("id", "assigned_by_id", "category_id", "sort", "size"):
            if key in data and type(data[key]) is not int:
                raise ValueError(f"{key} must be an integer")
        for key in ("closed", "is_primary"):
            if key in data and type(data[key]) is not bool:
                raise ValueError(f"{key} must be a boolean")
        if (
            "opportunity" in data
            and data["opportunity"] is not None
            and type(data["opportunity"]) not in (int, float)
        ):
            raise ValueError("opportunity must be a number or null")
        for key in ("currency_id", "source_id", "created_at", "updated_at"):
            if key in data and data[key] is None:
                raise ValueError(f"{key} cannot be null")
        for key in ("created_at", "updated_at"):
            if key in data and not isinstance(data[key], datetime):
                value = data[key]
                if not isinstance(value, str) or not re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})",
                    value,
                ):
                    raise ValueError(f"{key} must be an ISO timestamp")
        birthday = data.get("birthdate")
        if (
            birthday is not None
            and not isinstance(birthday, date)
            and (
                not isinstance(birthday, str)
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", birthday)
            )
        ):
            raise ValueError("birthdate must be an ISO date")
        return data


class CommunicationInput(InputModel):
    value_type: Literal["HOME", "WORK", "MOBILE", "OTHER"]
    value: str = Field(min_length=1)
    provider: str | None = None


class ContactInput(InputModel):
    id: PositiveInt | None = None
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birthdate: date | None = None
    assigned_by_id: PositiveInt | None = None
    source_id: str | None = Field(default=None, min_length=1)
    comments: str | None = None
    created_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)
    phones: list[CommunicationInput] = Field(default_factory=list)
    emails: list[CommunicationInput] = Field(default_factory=list)
    im: list[CommunicationInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_communication_types(self) -> "ContactInput":
        """The original schema allows MOBILE only for phones."""
        if any(channel.value_type == "MOBILE" for channel in self.emails + self.im):
            raise ValueError("Invalid email or IM value_type")
        return self

    def to_contact(self, uid: ScopedId) -> Contact:
        """Convert imported or newly created contact data."""
        data = self.model_dump(
            exclude={"id", "phones", "emails", "im", "created_at", "updated_at"}
        )
        created = (
            DateTime.from_datetime(self.created_at)
            if self.created_at
            else DateTime.now()
        )
        updated = (
            DateTime.from_datetime(self.updated_at) if self.updated_at else created
        )
        channels: tuple[
            tuple[Literal["PHONE", "EMAIL", "IM"], list[CommunicationInput]], ...
        ] = (("PHONE", self.phones), ("EMAIL", self.emails), ("IM", self.im))
        return Contact(
            uid=uid,
            created_at=created,
            updated_at=updated,
            communications=tuple(
                Communication(kind=kind, **item.model_dump())
                for kind, values in channels
                for item in values
            ),
            **data,
        )


class ContactLinkInput(InputModel):
    contact: ContactInput
    is_primary: bool
    sort: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_form(self) -> "ContactLinkInput":
        """Disallow editing an existing person through a deal request."""
        fields = self.contact.model_fields_set
        if self.contact.id is not None and fields != {"id"}:
            raise ValueError("An existing contact must be referenced by ID only")
        if self.contact.id is None and not fields.intersection(
            {"first_name", "last_name", "phones", "emails", "im"}
        ):
            raise ValueError("Contact data is required")
        return self


class DealFields(InputModel):
    title: str = Field(min_length=1)
    category_id: Literal[1, 2, 3, 4, 5]
    stage_id: str = Field(min_length=1)
    assigned_by_id: PositiveInt | None = None
    source_id: str | None = Field(default=None, min_length=1)
    comments: str | None = None
    created_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    source_description: str | None = None
    opportunity: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=14, decimal_places=2
    )
    currency_id: CurrencyCode | None = None
    closed: bool = False
    contacts: list[ContactLinkInput] = Field(min_length=1)
    custom_fields: dict[str, Any]

    @field_validator("custom_fields")
    @classmethod
    def validate_fields(cls, fields: dict[str, Any]) -> dict[str, Any]:
        """Validate recognized fields while allowing custom additions."""
        for key in (
            *PAYMENT_FIELDS,
            "student_name",
            "student_first_name",
            "student_last_name",
            "student_legal_name",
            "utm_source",
            "utm_campaign",
        ):
            if (
                key in fields
                and fields[key] is not None
                and not isinstance(fields[key], str)
            ):
                raise ValueError(f"{key} must be a string or null")
        for key, single in FILE_ROLES.items():
            if key not in fields:
                continue
            value = fields[key]
            if single:
                if value is not None and (type(value) is not int or value <= 0):
                    raise ValueError(f"Invalid file ID: {key}")
            elif (
                not isinstance(value, list)
                or any(type(item) is not int or item <= 0 for item in value)
                or len(value) != len(set(value))
            ):
                raise ValueError(f"Invalid file list: {key}")
        count = fields.get("children_enrolling")
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("Invalid children_enrolling")
        grade = fields.get("grade")
        if grade is not None and grade not in ["K", *(f"G{i}" for i in range(1, 13))]:
            raise ValueError("Invalid grade")
        return fields

    @model_validator(mode="after")
    def validate_links(self) -> Self:
        """Require exactly one primary contact and unique ID references."""
        if sum(link.is_primary for link in self.contacts) != 1:
            raise ValueError("Exactly one primary contact is required")
        ids = [link.contact.id for link in self.contacts if link.contact.id is not None]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate contact link")
        return self

    def to_deal(self, uid: ScopedId, links: tuple[DealContact, ...]) -> Deal:
        """Materialize the deal and extract payment and document references."""
        fields = dict(self.custom_fields)
        payments = tuple(
            PaymentRef(kind=kind, external_id=fields[key].strip())
            for key, kind in PAYMENT_FIELDS.items()
            if isinstance(fields.get(key), str) and fields[key].strip()
        )
        files = tuple(
            FileRef(role=role, file_id=file_id, is_current=single)
            for role, single in FILE_ROLES.items()
            for file_id in (
                [fields[role]]
                if single and fields.get(role) is not None
                else fields.get(role, [])
                if not single
                else []
            )
        )
        for key in (*FILE_ROLES, *PAYMENT_FIELDS):
            fields.pop(key, None)
        data = self.model_dump(
            exclude={
                "id",
                "request_id",
                "contacts",
                "custom_fields",
                "created_at",
                "updated_at",
            }
        )
        created = (
            DateTime.from_datetime(self.created_at)
            if self.created_at
            else DateTime.now()
        )
        updated = (
            DateTime.from_datetime(self.updated_at) if self.updated_at else created
        )
        return Deal(
            uid=uid,
            created_at=created,
            updated_at=updated,
            contacts=links,
            custom_fields=fields,
            payments=payments,
            files=files,
            **data,
        )


class DealInput(DealFields):
    id: PositiveInt | None = None


class ApplicationInput(DealFields):
    request_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request(self) -> "ApplicationInput":
        """Incoming deals never carry an existing deal ID."""
        if not self.request_id.strip():
            raise ValueError("Invalid request identity")
        return self


class FileInput(InputModel):
    id: PositiveInt
    name: str
    storage_key: str
    mime_type: str
    size: int = Field(ge=0)
    created_at: AwareDatetime


class InitialState(InputModel):
    deals: list[DealInput]
    contacts: list[ContactInput]
    files: list[FileInput]
