"""Import the original request format into the CRM domain."""

import re
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self, get_args

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema, WithJsonSchema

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
Grade = Literal[
    "K", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11", "G12"
]
TIMESTAMP_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
TimestampInput = Annotated[
    AwareDatetime,
    WithJsonSchema(
        {"type": "string", "format": "date-time", "pattern": TIMESTAMP_PATTERN},
        mode="validation",
    ),
]
BirthdayInput = Annotated[
    date,
    WithJsonSchema(
        {"type": "string", "format": "date", "pattern": DATE_PATTERN}, mode="validation"
    ),
]
AmountInput = Annotated[
    Decimal,
    Field(ge=0, allow_inf_nan=False, max_digits=14, decimal_places=2),
    WithJsonSchema(
        {
            "type": "number",
            "minimum": 0,
            "maximum": 999999999999.99,
            "multipleOf": 0.01,
        },
        mode="validation",
    ),
]
FileId = Annotated[int, Field(strict=True, gt=0)]
ChildCount = Annotated[int, Field(strict=True, ge=0)]
CONTACT_DATA_KEYS = ("first_name", "last_name", "phones", "emails", "im")


def omit_null_default(schema: dict[str, Any]) -> None:
    """Keep omission distinct from an explicitly forbidden null in OpenAPI."""
    schema.pop("default", None)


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
                    TIMESTAMP_PATTERN, value
                ):
                    raise ValueError(f"{key} must be an ISO timestamp")
        birthday = data.get("birthdate")
        if (
            birthday is not None
            and not isinstance(birthday, date)
            and (
                not isinstance(birthday, str)
                or not re.fullmatch(DATE_PATTERN, birthday)
            )
        ):
            raise ValueError("birthdate must be an ISO date")
        return data


class CommunicationFields(InputModel):
    value: str = Field(min_length=1)
    provider: str | None = None


class CommunicationInput(CommunicationFields):
    value_type: Literal["HOME", "WORK", "MOBILE", "OTHER"]


class NonPhoneCommunicationInput(CommunicationFields):
    value_type: Literal["HOME", "WORK", "OTHER"]


class ContactFields(InputModel):
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birthdate: BirthdayInput | None = None
    assigned_by_id: PositiveInt | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    source_id: str | SkipJsonSchema[None] = Field(
        default=None, min_length=1, json_schema_extra=omit_null_default
    )
    comments: str | None = None
    created_at: TimestampInput | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    updated_at: TimestampInput | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    custom_fields: dict[str, Any] = Field(default_factory=dict)
    phones: list[CommunicationInput] = Field(default_factory=list)
    emails: list[NonPhoneCommunicationInput] = Field(default_factory=list)
    im: list[NonPhoneCommunicationInput] = Field(default_factory=list)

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
            tuple[Literal["PHONE", "EMAIL", "IM"], Sequence[CommunicationFields]], ...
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


class ContactInput(ContactFields):
    """An original contact with an assigned ID, used during initial import."""

    id: PositiveInt


class ContactReferenceInput(InputModel):
    id: PositiveInt


class NewContactInput(ContactFields):
    model_config = ConfigDict(
        json_schema_extra={"anyOf": [{"required": [key]} for key in CONTACT_DATA_KEYS]}
    )

    @model_validator(mode="after")
    def validate_form(self) -> "NewContactInput":
        """Require at least one original identity or communication key."""
        if not self.model_fields_set.intersection(CONTACT_DATA_KEYS):
            raise ValueError("Contact data is required")
        return self


class ContactLinkInput(InputModel):
    contact: ContactReferenceInput | NewContactInput
    is_primary: bool
    sort: int = Field(default=0, ge=0)


class CustomFieldsInput(BaseModel):
    """Known fields are typed; future CRM fields remain valid JSON extensions."""

    model_config = ConfigDict(extra="allow")
    student_name: str | None = None
    student_first_name: str | None = None
    student_last_name: str | None = None
    student_legal_name: str | None = None
    payment_enrollment_id: str | None = None
    payment_tuition_id: str | None = None
    utm_source: str | None = None
    utm_campaign: str | None = None
    children_enrolling: ChildCount | None = None
    grade: Grade | None = None
    signed_agreement: FileId | None = None
    payment_proof: FileId | None = None
    birth_certificates: list[FileId] = Field(
        default_factory=list, json_schema_extra={"uniqueItems": True}
    )
    academic_transcripts: list[FileId] = Field(
        default_factory=list, json_schema_extra={"uniqueItems": True}
    )

    @field_validator("birth_certificates", "academic_transcripts")
    @classmethod
    def validate_file_ids(cls, values: list[int]) -> list[int]:
        """Reject duplicate references without changing their order."""
        if len(values) != len(set(values)):
            raise ValueError("Duplicate file reference")
        return values


class DealFields(InputModel):
    title: str = Field(min_length=1)
    category_id: Literal[1, 2, 3, 4, 5]
    stage_id: str = Field(min_length=1)
    assigned_by_id: PositiveInt | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    source_id: str | SkipJsonSchema[None] = Field(
        default=None, min_length=1, json_schema_extra=omit_null_default
    )
    comments: str | None = None
    created_at: TimestampInput | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    updated_at: TimestampInput | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    source_description: str | None = None
    opportunity: AmountInput | None = None
    currency_id: CurrencyCode | SkipJsonSchema[None] = Field(
        default=None, json_schema_extra=omit_null_default
    )
    closed: bool = False
    contacts: list[ContactLinkInput] = Field(
        min_length=1,
        description="Exactly one primary contact and unique existing contact IDs.",
        json_schema_extra={
            "contains": {
                "properties": {"is_primary": {"const": True}},
                "required": ["is_primary"],
            },
            "minContains": 1,
            "maxContains": 1,
        },
    )
    custom_fields: CustomFieldsInput

    @model_validator(mode="after")
    def validate_links(self) -> Self:
        """Require exactly one primary contact and unique ID references."""
        if sum(link.is_primary for link in self.contacts) != 1:
            raise ValueError("Exactly one primary contact is required")
        ids = [
            link.contact.id
            for link in self.contacts
            if isinstance(link.contact, ContactReferenceInput)
        ]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate contact link")
        return self

    def to_deal(self, uid: ScopedId, links: tuple[DealContact, ...]) -> Deal:
        """Materialize the deal and extract payment and document references."""
        fields = self.custom_fields.model_dump(exclude_unset=True)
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
    id: PositiveInt


class ApplicationInput(DealFields):
    request_id: str = Field(min_length=1, pattern=r"\S")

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
    created_at: TimestampInput


class InitialState(InputModel):
    deals: list[DealInput]
    contacts: list[ContactInput]
    files: list[FileInput]
