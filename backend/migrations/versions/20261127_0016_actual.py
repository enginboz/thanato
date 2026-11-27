"""Buchung von Zahlungseingängen in Actual Budget

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "zahlung",
        sa.Column(
            "buchung",
            sa.Enum(
                "keine",
                "ausstehend",
                "gebucht",
                "fehlgeschlagen",
                name="buchungstatus",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            server_default="keine",
            nullable=False,
        ),
    )
    op.add_column("zahlung", sa.Column("buchung_fehler", sa.Text(), nullable=True))
    op.add_column("zahlung", sa.Column("gebucht_am", sa.DateTime(timezone=True), nullable=True))

    # Ohne RLS – nur IDs und Zeitpunkte, wie versand_faellig (Migration 0007)
    op.create_table(
        "buchung_faellig",
        sa.Column("zahlung_id", sa.Uuid(), nullable=False),
        sa.Column("mandant_id", sa.Uuid(), nullable=False),
        sa.Column("faellig_ab", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["zahlung_id"], ["zahlung.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("zahlung_id"),
    )
    op.create_index("ix_buchung_faellig_faellig_ab", "buchung_faellig", ["faellig_ab"])

    op.create_table(
        "actual_einstellungen",
        sa.Column("mandant_id", sa.Uuid(), nullable=False),
        sa.Column("aktiv", sa.Boolean(), nullable=False),
        sa.Column("server_url", sa.String(255), nullable=False),
        sa.Column("passwort_verschluesselt", sa.Text(), nullable=False),
        sa.Column("datei", sa.String(255), nullable=False),
        sa.Column("datei_passwort_verschluesselt", sa.Text(), nullable=True),
        sa.Column("konto", sa.String(255), nullable=False),
        sa.Column("empfaenger", sa.String(100), server_default="Leichenschau", nullable=False),
        sa.Column("rest_kategorie", sa.String(255), nullable=False),
        sa.Column(
            "aufteilung",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "erstellt_am", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("geaendert_am", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("mandant_id"),
    )
    op.execute("ALTER TABLE actual_einstellungen ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE actual_einstellungen FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY mandantentrennung ON actual_einstellungen "
        "USING (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid) "
        "WITH CHECK (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid)"
    )


def downgrade() -> None:
    op.drop_table("actual_einstellungen")
    op.drop_table("buchung_faellig")
    op.drop_column("zahlung", "gebucht_am")
    op.drop_column("zahlung", "buchung_fehler")
    op.drop_column("zahlung", "buchung")
