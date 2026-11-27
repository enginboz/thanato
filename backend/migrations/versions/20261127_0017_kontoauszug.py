"""Zahlungen aus dem Kontoauszug: Fingerabdruck der Bankzeile gegen Doppelübernahmen

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("zahlung", sa.Column("bank_schluessel", sa.String(64), nullable=True))
    op.create_unique_constraint(
        "zahlung_mandant_id_bank_schluessel_key", "zahlung", ["mandant_id", "bank_schluessel"]
    )


def downgrade() -> None:
    op.drop_constraint("zahlung_mandant_id_bank_schluessel_key", "zahlung", type_="unique")
    op.drop_column("zahlung", "bank_schluessel")
