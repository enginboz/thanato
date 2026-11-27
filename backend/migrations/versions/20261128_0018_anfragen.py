"""Anfragen an Institute: Beauftragung vor der Rechnung bestätigen lassen

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "organisation",
        sa.Column("beauftragung_erfragen", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "auftrag",
        sa.Column(
            "beauftragung",
            sa.Enum(
                "nicht_erfragen",
                "offen",
                "angefragt",
                "bestaetigt",
                name="beauftragung",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            server_default="nicht_erfragen",
            nullable=False,
        ),
    )
    op.add_column(
        "stammdaten",
        sa.Column("anfrage_wartezeit_werktage", sa.Integer(), server_default="2", nullable=False),
    )
    op.add_column(
        "stammdaten",
        sa.Column("anfrage_frist_tage", sa.Integer(), server_default="7", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("stammdaten", "anfrage_frist_tage")
    op.drop_column("stammdaten", "anfrage_wartezeit_werktage")
    op.drop_column("auftrag", "beauftragung")
    op.drop_column("organisation", "beauftragung_erfragen")
