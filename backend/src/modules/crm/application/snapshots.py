"""Read projections for deal snapshots, including older saved operations."""

from dataclasses import asdict
from typing import Any

from modules.crm.domain.names import student_name


def with_student_identity(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Expose the same extracted name used by the domain comparison."""
    if "student_identity" in snapshot:
        return snapshot
    name = student_name(
        snapshot["custom_fields"], snapshot["title"], snapshot.get("comments")
    )
    return {**snapshot, "student_identity": asdict(name)}


def describe_history(result: dict[str, Any]) -> dict[str, Any]:
    """Augment stored snapshots without modifying the recorded operation."""
    return {
        **result,
        **{
            field: {
                key: with_student_identity(deal)
                for key, deal in (result.get(field) or {}).items()
            }
            for field in ("before", "after")
        },
    }
