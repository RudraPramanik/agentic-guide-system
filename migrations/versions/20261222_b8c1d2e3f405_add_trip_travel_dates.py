"""add trips.start_date and trips.end_date

Revision ID: b8c1d2e3f405
Revises: a7d3c9e1b254
Create Date: 2026-12-22 21:20:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b8c1d2e3f405"
down_revision: Union[str, Sequence[str], None] = "a7d3c9e1b254"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive nullable travel dates. Existing trips stay undated."""
    op.add_column("trips", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("trips", sa.Column("end_date", sa.Date(), nullable=True))


def downgrade() -> None:
    """Drop only the two travel-date columns."""
    op.drop_column("trips", "end_date")
    op.drop_column("trips", "start_date")
