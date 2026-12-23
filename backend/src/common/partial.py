"""Partial pydantic models for PATCH-like updates."""

from enum import Enum, auto
from typing import Any, Self, get_args

from pydantic import BaseModel, SerializerFunctionWrapHandler, model_serializer


class Unset(Enum):
    """Sentinel for a field that was not provided."""

    UNSET = auto()


class PartialModel(BaseModel):
    """Model where every field defaults to ``Unset`` and is omitted on dump.

    Use for PATCH payloads: distinguish "not sent" from ``None``.
    """

    @classmethod
    def empty(cls) -> Self:
        """Create a model with every field unset."""
        return cls()

    def is_empty(self) -> bool:
        """Return whether no field was provided."""
        return self.model_dump() == {}

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        """Force every field to accept and default to ``Unset``."""
        super().__pydantic_init_subclass__(**kwargs)

        need_rebuild = False
        for field_info in cls.model_fields.values():
            annotation = field_info.annotation
            if annotation is not None and type(Unset.UNSET) not in get_args(annotation):
                field_info.annotation = annotation | type(Unset.UNSET)  # type: ignore[assignment]  # pyright: ignore[reportAttributeAccessIssue]
                need_rebuild = True
            if field_info.default is not Unset.UNSET:
                field_info.default = Unset.UNSET
                need_rebuild = True
            if field_info.default_factory is not None:
                field_info.default_factory = None
                need_rebuild = True

        if need_rebuild:
            cls.model_rebuild(force=True)

    @model_serializer(mode="wrap", when_used="always")
    def _skip_unset(self, nxt: SerializerFunctionWrapHandler) -> dict[str, Any]:
        dumped: dict[str, Any] = nxt(self)
        return {key: value for key, value in dumped.items() if value is not Unset.UNSET}
