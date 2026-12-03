"""add destinations.media, area_name, area_wikidata (area photo cache)

Revision ID: a7d3c9e1b254
Revises: f2c5a6b78d94
Create Date: 2026-11-28 01:30:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a7d3c9e1b254"
down_revision: Union[str, Sequence[str], None] = "f2c5a6b78d94"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive nullable columns. Existing rows stay null (area photo unresolved)."""
    op.add_column(
        "destinations",
        sa.Column("media", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("destinations", sa.Column("area_name", sa.String(length=255), nullable=True))
    op.add_column("destinations", sa.Column("area_wikidata", sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Drop only the three area photo columns."""
    op.drop_column("destinations", "area_wikidata")
    op.drop_column("destinations", "area_name")
    op.drop_column("destinations", "media")
