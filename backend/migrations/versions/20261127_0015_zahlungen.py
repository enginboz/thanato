"""Zahlungen: Zahlungseingang, auch für mehrere Rechnungen (Sammelzahlung)

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

MANDANT_AUS_KONTEXT = sa.text("nullif(current_setting('app.mandant_id', true), '')::uuid")


def _rls(tabelle: str) -> None:
    op.execute(f"ALTER TABLE {tabelle} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {tabelle} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY mandantentrennung ON {tabelle} "
        "USING (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid) "
        "WITH CHECK (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid)"
    )


def upgrade() -> None:
    op.create_table(
        "zahlung",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mandant_id", sa.Uuid(), server_default=MANDANT_AUS_KONTEXT, nullable=False),
        sa.Column("eingang_am", sa.Date(), nullable=False),
        sa.Column("betrag", sa.Numeric(10, 2), nullable=False),
        sa.Column("zahler", sa.String(200), nullable=True),
        sa.Column("verwendungszweck", sa.Text(), nullable=True),
        sa.Column(
            "quelle",
            sa.Enum(
                "von_hand",
                "kontoauszug",
                name="zahlungquelle",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("benutzer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "erstellt_am", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("geaendert_am", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("betrag > 0", name="zahlung_betrag_positiv"),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["benutzer_id"], ["benutzer.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mandant_id", "id"),
    )
    op.create_index("ix_zahlung_mandant_id", "zahlung", ["mandant_id"])
    op.create_table(
        "zahlungsposten",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mandant_id", sa.Uuid(), server_default=MANDANT_AUS_KONTEXT, nullable=False),
        sa.Column("zahlung_id", sa.Uuid(), nullable=False),
        sa.Column("rechnung_id", sa.Uuid(), nullable=False),
        sa.Column("betrag", sa.Numeric(10, 2), nullable=False),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["mandant_id", "zahlung_id"],
            ["zahlung.mandant_id", "zahlung.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["mandant_id", "rechnung_id"], ["rechnung.mandant_id", "rechnung.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("zahlung_id", "rechnung_id"),
    )
    op.create_index("ix_zahlungsposten_mandant_id", "zahlungsposten", ["mandant_id"])
    op.create_index("ix_zahlungsposten_zahlung_id", "zahlungsposten", ["zahlung_id"])
    op.create_index("ix_zahlungsposten_rechnung_id", "zahlungsposten", ["rechnung_id"])
    _rls("zahlung")
    _rls("zahlungsposten")


def downgrade() -> None:
    op.drop_table("zahlungsposten")
    op.drop_table("zahlung")
