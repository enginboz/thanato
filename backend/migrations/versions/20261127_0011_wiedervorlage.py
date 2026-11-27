"""Wiedervorlage am Auftrag: Datum und Notiz

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auftrag", sa.Column("wiedervorlage_am", sa.Date(), nullable=True))
    op.add_column("auftrag", sa.Column("wiedervorlage_notiz", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("auftrag", "wiedervorlage_notiz")
    op.drop_column("auftrag", "wiedervorlage_am")
