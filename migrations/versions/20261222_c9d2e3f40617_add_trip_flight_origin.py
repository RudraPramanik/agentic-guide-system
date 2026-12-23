"""add trips.origin_city and trips.origin_iata

Revision ID: c9d2e3f40617
Revises: b8c1d2e3f405
Create Date: 2026-12-22 23:10:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c9d2e3f40617"
down_revision: Union[str, Sequence[str], None] = "b8c1d2e3f405"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive nullable flight origin. Existing trips stay without stored origin."""
    op.add_column("trips", sa.Column("origin_city", sa.String(length=120), nullable=True))
    op.add_column("trips", sa.Column("origin_iata", sa.String(length=3), nullable=True))


def downgrade() -> None:
    """Drop only the two flight-origin columns."""
    op.drop_column("trips", "origin_iata")
    op.drop_column("trips", "origin_city")
