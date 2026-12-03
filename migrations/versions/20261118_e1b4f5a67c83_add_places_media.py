"""add places.media nullable JSONB cache

Revision ID: e1b4f5a67c83
Revises: d0a3e4f56b72
Create Date: 2026-11-18 12:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e1b4f5a67c83"
down_revision: Union[str, Sequence[str], None] = "d0a3e4f56b72"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive nullable media cache. Existing rows stay null (unresolved)."""
    op.add_column(
        "places",
        sa.Column("media", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Drop only places.media."""
    op.drop_column("places", "media")
