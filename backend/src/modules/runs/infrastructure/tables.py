"""Run-scoped execution data and immutable history."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from common.database.metadata import metadata


run_initial_state = Table(
    "run_initial_state",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("data", JSONB, nullable=False),
    CheckConstraint("id = 1", name="singleton"),
)

runs = Table(
    "runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("status", String, nullable=False),
    Column("total_requests", Integer, nullable=False, server_default=text("0")),
    Column("processed_requests", Integer, nullable=False, server_default=text("0")),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    CheckConstraint(
        "total_requests >= 0 AND processed_requests BETWEEN 0 AND total_requests",
        name="progress",
    ),
    CheckConstraint(
        "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')", name="status"
    ),
)
Index("ix_runs_created_id", runs.c.created_at.desc(), runs.c.id.desc())

requests = Table(
    "requests",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("request_id", String, primary_key=True),
    Column("body", JSONB, nullable=False),
    Column("outcome", String),
    Column("result", JSONB),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    CheckConstraint(
        "outcome IN ('CREATED', 'AUTO_MERGED', 'REVIEW_REQUIRED', 'ERROR')",
        name="outcome",
    ),
)

run_items = Table(
    "run_items",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("ordinal", Integer, primary_key=True),
    Column("request_id", String),
    Column("scenario", Text),
    Column("body", JSONB, nullable=False),
    Column("outcome", String),
    Column("result", JSONB),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["run_id", "request_id"], ["requests.run_id", "requests.request_id"]
    ),
    CheckConstraint("ordinal >= 0", name="ordinal"),
    CheckConstraint(
        "outcome IN ('CREATED', 'AUTO_MERGED', 'REVIEW_REQUIRED', 'REPLAYED', 'ERROR')",
        name="outcome",
    ),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("id", Uuid, primary_key=True),
    Column("request_id", String),
    Column("event_type", String, nullable=False),
    Column("before", JSONB),
    Column("after", JSONB),
    Column("decision", JSONB, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    ForeignKeyConstraint(
        ["run_id", "request_id"], ["requests.run_id", "requests.request_id"]
    ),
)
