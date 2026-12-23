"""Provision the immutable initial CRM state for independent runs."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB


revision = "0003_run_initial_state"
down_revision = "0002_runs_history_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Store the versioned import data once, preserving original IDs."""
    baseline = op.create_table(
        "run_initial_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", JSONB(), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_run_initial_state_singleton")),
    )
    path = Path(__file__).resolve().parents[1] / "data" / "initial_state.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    op.bulk_insert(baseline, [{"id": 1, "data": data}])


def downgrade() -> None:
    """Remove the baseline without affecting historical runs."""
    op.drop_table("run_initial_state")
