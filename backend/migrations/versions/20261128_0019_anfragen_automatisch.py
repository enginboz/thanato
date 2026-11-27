"""Anfragen zur Beauftragung automatisch planen

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stammdaten",
        sa.Column("anfragen_automatisch", sa.Boolean(), server_default="true", nullable=False),
    )
    # Ohne RLS – nur IDs, Zeitpunkt und Fehlertext, wie versand_faellig (Migration 0007)
    op.create_table(
        "anfrage_faellig",
        sa.Column("auftrag_id", sa.Uuid(), nullable=False),
        sa.Column("mandant_id", sa.Uuid(), nullable=False),
        sa.Column("faellig_ab", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fehler", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["auftrag_id"], ["auftrag.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("auftrag_id"),
    )
    op.create_index("ix_anfrage_faellig_faellig_ab", "anfrage_faellig", ["faellig_ab"])


def downgrade() -> None:
    op.drop_table("anfrage_faellig")
    op.drop_column("stammdaten", "anfragen_automatisch")
