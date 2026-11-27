"""Anlagen zum Auftrag (Dateien in der Datenbank)

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

MANDANT_AUS_KONTEXT = sa.text("nullif(current_setting('app.mandant_id', true), '')::uuid")


def upgrade() -> None:
    op.create_table(
        "anlage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mandant_id", sa.Uuid(), server_default=MANDANT_AUS_KONTEXT, nullable=False),
        sa.Column("auftrag_id", sa.Uuid(), nullable=False),
        sa.Column("dateiname", sa.String(255), nullable=False),
        sa.Column("beschreibung", sa.String(255), nullable=True),
        sa.Column("art", sa.String(20), nullable=False),
        sa.Column("groesse", sa.Integer(), nullable=False),
        sa.Column("inhalt", sa.LargeBinary(), nullable=False),
        sa.Column("benutzer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "erstellt_am", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("geaendert_am", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("groesse >= 0", name="anlage_groesse"),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["mandant_id", "auftrag_id"],
            ["auftrag.mandant_id", "auftrag.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["benutzer_id"], ["benutzer.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_anlage_mandant_id", "anlage", ["mandant_id"])
    op.create_index("ix_anlage_auftrag_id", "anlage", ["auftrag_id"])
    op.execute("ALTER TABLE anlage ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE anlage FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY mandantentrennung ON anlage "
        "USING (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid) "
        "WITH CHECK (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid)"
    )


def downgrade() -> None:
    op.drop_table("anlage")
