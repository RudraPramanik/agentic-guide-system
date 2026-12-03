"""add trip_evaluations run_context, llm_cost_estimate, created_at index

Revision ID: f2c5a6b78d94
Revises: e1b4f5a67c83
Create Date: 2026-11-26 12:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f2c5a6b78d94"
down_revision: Union[str, Sequence[str], None] = "e1b4f5a67c83"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive and nullable. No default, so legacy rows stay recognizable (NULL)."""
    op.add_column(
        "trip_evaluations",
        sa.Column("run_context", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "trip_evaluations",
        sa.Column("llm_cost_estimate", sa.Numeric(), nullable=True),
    )
    # Day-window spend sum and measurement window reads scan by created_at.
    op.create_index(
        "ix_trip_eval_created",
        "trip_evaluations",
        ["created_at"],
    )


def downgrade() -> None:
    """Drop only what this revision added. Loses only the new context."""
    op.drop_index("ix_trip_eval_created", table_name="trip_evaluations")
    op.drop_column("trip_evaluations", "llm_cost_estimate")
    op.drop_column("trip_evaluations", "run_context")
