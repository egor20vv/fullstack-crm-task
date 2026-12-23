"""Typed field-name accessor for models."""

from dataclasses import dataclass
from typing import cast


@dataclass(frozen=True)
class _FieldNames[TModel]:
    _model: type[TModel]
    _names: frozenset[str]

    def __getattr__(self, item: str) -> str:
        if item not in self._names:
            raise AttributeError(f"{self._model.__name__} has no field {item!r}")
        return item


def _model_field_names(model_type: type[object]) -> frozenset[str]:
    model_fields = getattr(model_type, "model_fields", None)
    if isinstance(model_fields, dict):
        return frozenset(model_fields)
    dataclass_fields = getattr(model_type, "__dataclass_fields__", None)
    if isinstance(dataclass_fields, dict):
        return frozenset(dataclass_fields)
    raise TypeError(f"{model_type.__name__} is not a pydantic model or dataclass")


_CACHE: dict[type[object], _FieldNames[object]] = {}


def _fields_for(model_type: type[object]) -> _FieldNames[object]:
    cached = _CACHE.get(model_type)
    if cached is None:
        cached = _FieldNames(model_type, _model_field_names(model_type))
        _CACHE[model_type] = cached
    return cached


def fields[TModel](model: type[TModel] | TModel) -> TModel:
    """Return an object whose attributes are field names of ``model``.

    Useful for referring to a field without repeating a string literal.
    Unknown names raise ``AttributeError``.
    """
    resolved: type[object] = model if isinstance(model, type) else type(model)
    return cast(TModel, _fields_for(resolved))


__all__ = ["fields"]
