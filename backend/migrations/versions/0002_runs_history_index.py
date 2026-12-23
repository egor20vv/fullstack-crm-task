"""Index run history for cursor-based pagination."""

import sqlalchemy as sa
from alembic import op


revision = "0002_runs_history_index"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Index the stable chronological order of runs."""
    op.create_index(
        "ix_runs_created_id", "runs", [sa.text("created_at DESC"), sa.text("id DESC")]
    )
    op.create_index(
        "ix_review_open_incoming",
        "review_cases",
        ["run_id", "incoming_deal_id"],
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.create_index(
        "ix_relations_distinct_group",
        "deal_relations",
        ["run_id", "left_deal_id", "right_deal_id"],
        postgresql_where=sa.text("kind = 'distinct'"),
    )


def downgrade() -> None:
    """Remove the history ordering index."""
    op.drop_index("ix_relations_distinct_group", table_name="deal_relations")
    op.drop_index("ix_review_open_incoming", table_name="review_cases")
    op.drop_index("ix_runs_created_id", table_name="runs")
