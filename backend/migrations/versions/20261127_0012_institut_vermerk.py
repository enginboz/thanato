"""Vermerk über der Anschrift je Institut (z. B. „Zur Verrechnung mit den Angehörigen“)

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organisation", sa.Column("vermerk", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("organisation", "vermerk")
