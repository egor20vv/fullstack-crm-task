"""A run tracks execution independently from deal outcomes."""

from enum import StrEnum

from pydantic import Field

from kernel.domain import AggregateRoot, DateTime, IdentityUUID


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Run(AggregateRoot[IdentityUUID]):
    """Scope for one independent execution of input requests."""

    uid: IdentityUUID = Field(default_factory=IdentityUUID.next_id)
    status: RunStatus = RunStatus.QUEUED
    total_requests: int = Field(default=0, ge=0)
    processed_requests: int = Field(default=0, ge=0)
    started_at: DateTime | None = None
    finished_at: DateTime | None = None
    summary: dict[str, int] = Field(
        default_factory=lambda: dict.fromkeys(
            ("CREATED", "AUTO_MERGED", "REVIEW_REQUIRED", "REPLAYED", "ERROR"), 0
        )
    )
