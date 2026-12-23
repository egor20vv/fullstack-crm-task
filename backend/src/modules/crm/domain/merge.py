"""Merge rules for current deal values and normalized collections."""

from copy import deepcopy
from decimal import Decimal
from typing import Any

from modules.crm.domain.deal import Deal, DealContact
from modules.crm.domain.names import student_name


_NAMES = {
    "student_name",
    "student_first_name",
    "student_last_name",
    "student_legal_name",
}
_HISTORY_FIELDS = {"utm_source", "utm_campaign"}


def empty(value: Any) -> bool:
    """Treat only omitted/null and empty strings/collections as empty."""
    return value is None or value == "" or value == [] or value == {}


def _distinct(values: list[Any]) -> list[Any]:
    result: list[Any] = []
    for value in values:
        if not any(same_value(value, other) for other in result):
            result.append(value)
    return result


def same_value(left: Any, right: Any) -> bool:
    """Compare JSON values without treating booleans as numbers."""
    if type(left) in (int, float) and type(right) in (int, float):
        return bool(left == right)
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_value(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


def financial_value(deal: Deal) -> dict[str, Any]:
    """Represent amount and currency as one choice."""
    return {"opportunity": deal.opportunity, "currency_id": deal.currency_id}


def conflicts(deals: list[Deal]) -> dict[str, list[Any]]:
    """Collect unresolved conflicts across the entire proposed group."""
    found: dict[str, list[Any]] = {}
    fields = (
        {key for deal in deals for key in deal.custom_fields} - _NAMES - _HISTORY_FIELDS
    )
    for key in sorted(fields):
        values = _distinct(
            [
                deal.custom_fields[key]
                for deal in deals
                if key in deal.custom_fields and not empty(deal.custom_fields[key])
            ]
        )
        if len(values) > 1:
            found[f"custom_fields.{key}"] = values
    pairs = _distinct(
        [
            financial_value(deal)
            for deal in deals
            if deal.opportunity is not None or deal.currency_id is not None
        ]
    )
    complete = [
        pair for pair in pairs if all(value is not None for value in pair.values())
    ]
    if len(pairs) > 1:
        compatible = len(complete) == 1 and all(
            all(
                value is None or value == complete[0][key]
                for key, value in pair.items()
            )
            for pair in pairs
        )
        if not compatible:
            found["financial"] = pairs
    return found


def manual_conflict_options(deals: list[Deal]) -> dict[str, list[Any]]:
    """Permit explicit clearing of optional conflicting data."""
    options = conflicts(deals)
    for key, values in options.items():
        clear = (
            {"opportunity": None, "currency_id": None} if key == "financial" else None
        )
        if not any(same_value(clear, value) for value in values):
            values.append(clear)
    return options


def merge_into(
    primary: Deal, others: list[Deal], choices: dict[str, Any] | None = None
) -> Deal:
    """Build a new current primary from confirmed participants, without modifying inputs."""
    choices = dict(choices or {})
    group = [primary, *others]
    required = manual_conflict_options(group)
    for key, values in required.items():
        if key not in choices or not any(
            same_value(choices[key], option) for option in values
        ):
            raise ValueError(f"A valid choice is required for {key}")
        choices[key] = next(
            option for option in values if same_value(choices[key], option)
        )
    if set(choices) - set(required):
        raise ValueError("Unknown conflict choice")
    result = primary.model_copy(deep=True)
    links = {link.contact_id: link for link in primary.contacts}
    payments = {
        (ref.kind, ref.namespace, ref.external_id): ref for ref in primary.payments
    }
    files = {(ref.role, ref.file_id): ref for ref in primary.files}
    comments = [primary.comments] if primary.comments else []
    for deal in others:
        for link in deal.contacts:
            if link.contact_id not in links:
                links[link.contact_id] = DealContact(
                    contact_id=link.contact_id,
                    is_primary=False,
                    sort=max((item.sort for item in links.values()), default=-1) + 1,
                )
        for ref in deal.payments:
            payments.setdefault((ref.kind, ref.namespace, ref.external_id), ref)
        for file in deal.files:
            file_key = (file.role, file.file_id)
            if file_key not in files:
                current = file.is_current and not any(
                    existing.role == file.role and existing.is_current
                    for existing in files.values()
                )
                files[file_key] = file.model_copy(update={"is_current": current})
        if deal.comments and deal.comments not in comments:
            comments.append(deal.comments)
        for key, value in deal.custom_fields.items():
            if (
                key not in result.custom_fields or empty(result.custom_fields[key])
            ) and not empty(value):
                result.custom_fields[key] = deepcopy(value)
        for field in ("source_description", "source_id"):
            if empty(getattr(result, field)) and not empty(getattr(deal, field)):
                setattr(result, field, getattr(deal, field))
    result.contacts = tuple(links.values())
    result.payments = tuple(payments.values())
    result.files = tuple(files.values())
    if comments:
        result.comments = "\n\n".join(comments)
    for key, value in choices.items():
        if key.startswith("custom_fields."):
            result.custom_fields[key.removeprefix("custom_fields.")] = deepcopy(value)
    pairs = [
        financial_value(deal)
        for deal in group
        if deal.opportunity is not None or deal.currency_id is not None
    ]
    pair = choices.get("financial") or next(
        (p for p in pairs if all(v is not None for v in p.values())),
        pairs[0] if pairs else None,
    )
    if pair is not None:
        result.opportunity = (
            Decimal(str(pair["opportunity"]))
            if pair["opportunity"] is not None
            else None
        )
        result.currency_id = pair["currency_id"]
    # Merging text cannot introduce a second active identity. Keep an existing
    # confirmed name in the structured projection when the text was the source.
    name = student_name(primary.custom_fields, primary.title, primary.comments)
    if (
        name.value
        and not name.conflict
        and not any(result.custom_fields.get(key) for key in _NAMES)
    ):
        result.custom_fields["student_name"] = name.value
    result.touch()
    return result
