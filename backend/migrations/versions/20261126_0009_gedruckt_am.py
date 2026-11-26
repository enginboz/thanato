"""Briefe: echter Druckzeitpunkt statt „Rechnung vorhanden“

Bisher galt ein Brief als gedruckt, sobald es eine Rechnung gab – das stimmt nicht, wenn die
Rechnung schon vor der Freigabe existierte. Bestehende Briefe gelten als noch nicht gedruckt.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "versandauftrag", sa.Column("gedruckt_am", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("versandauftrag", "gedruckt_am")
