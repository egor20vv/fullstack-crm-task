"""Deterministic name extraction and comparison, as specified in DOMAIN_RULES."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class NameMatch(StrEnum):
    MATCH = "MATCH"
    REVIEW = "REVIEW"
    DIFFERENT = "DIFFERENT"


def normalize(name: str | None) -> Counter[str]:
    """Normalize Unicode, case and words, preserving letter order."""
    return Counter(unicodedata.normalize("NFC", name or "").casefold().split())


def one_typo(a: str, b: str) -> bool:
    """Recognize one insertion, deletion, replacement or swap."""
    if len(a) == len(b):
        diff = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
        if len(diff) == 1:
            return True
        if len(diff) == 2:
            i, j = diff
            return a[i] == b[j] and a[j] == b[i]
        return False
    short, long = sorted((a, b), key=len)
    return len(long) == len(short) + 1 and any(
        long[:i] + long[i + 1 :] == short for i in range(len(long))
    )


def compare_names(first: str | None, second: str | None) -> NameMatch:
    """Classify an already identified family candidate."""
    a, b = normalize(first), normalize(second)
    if min(sum(a.values()), sum(b.values())) < 2:
        return NameMatch.REVIEW
    if a == b:
        return NameMatch.MATCH
    left, right = list((a - b).elements()), list((b - a).elements())
    if not left or not right:
        return NameMatch.REVIEW
    if len(left) == len(right) == 1:
        x, y = left[0], right[0]
        if x.startswith(y) or y.startswith(x) or one_typo(x, y):
            return NameMatch.REVIEW
    return NameMatch.DIFFERENT


@dataclass(frozen=True)
class StudentName:
    value: str | None
    conflict: bool = False
    alternatives: tuple[str, ...] = ()
    source: str | None = None


_NAME_LABEL = re.compile(r"(?i)\bstudent\s*(?:name\s*)?:\s*([^;\n]+)")
_NAME_WORD = re.compile(r"^[^\W\d_]+(?:[-'\u2019][^\W\d_]+)*$", re.UNICODE)


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def student_name(
    fields: dict[str, Any], title: str, comments: str | None
) -> StudentName:
    """Use structured names first; extract only unambiguous labelled text otherwise."""
    first_last = " ".join(
        filter(
            None,
            (
                _text(fields.get("student_first_name")),
                _text(fields.get("student_last_name")),
            ),
        )
    )
    structured = [
        value
        for value in (
            _text(fields.get("student_name")),
            first_last,
            _text(fields.get("student_legal_name")),
        )
        if value
    ]
    if structured:
        longest = max(structured, key=lambda value: sum(normalize(value).values()))
        compatible = all(
            not (normalize(value) - normalize(longest)) for value in structured
        )
        return StudentName(longest, not compatible, tuple(structured), "structured")
    extracted: list[str] = []
    sources: list[str] = []
    ambiguous = False
    for source, text in (("title", title), ("comments", comments or "")):
        for match in _NAME_LABEL.finditer(text):
            if source not in sources:
                sources.append(source)
            value = match.group(1).strip()
            if (
                not value
                or not all(_NAME_WORD.fullmatch(word) for word in value.split())
                or len(value.split()) > 4
                or "and" in value.casefold().split()
            ):
                ambiguous = True
            else:
                extracted.append(value)
    origin = "+".join(sources) or None
    if not extracted:
        return StudentName(None, ambiguous, source=origin)
    conflict = ambiguous or any(
        normalize(value) != normalize(extracted[0]) for value in extracted[1:]
    )
    return StudentName(extracted[0], conflict, tuple(extracted), origin)
