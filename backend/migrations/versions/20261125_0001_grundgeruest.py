"""Grundgerüst: Mandant, Benutzer, Sitzung, Stammdaten (mit Row-Level-Security)

Revision ID: 0001
Revises:
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Policy-Vorlage für alle mandantenbezogenen Tabellen (siehe docs/adr/0002).
MANDANT_POLICY = """
ALTER TABLE {tabelle} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {tabelle} FORCE ROW LEVEL SECURITY;
CREATE POLICY mandantentrennung ON {tabelle}
    USING (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid)
    WITH CHECK (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid);
"""


def upgrade() -> None:
    zeit = {
        "erstellt_am": lambda: sa.Column(
            "erstellt_am", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        "geaendert_am": lambda: sa.Column("geaendert_am", sa.DateTime(timezone=True)),
    }

    op.create_table(
        "mandant",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        zeit["erstellt_am"](),
        zeit["geaendert_am"](),
    )
    op.create_table(
        "benutzer",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "mandant_id", sa.Uuid(), sa.ForeignKey("mandant.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("passwort_hash", sa.String(200), nullable=False),
        sa.Column("aktiv", sa.Boolean(), nullable=False),
        zeit["erstellt_am"](),
        zeit["geaendert_am"](),
    )
    op.create_index("ix_benutzer_mandant_id", "benutzer", ["mandant_id"])
    op.create_table(
        "sitzung",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "benutzer_id",
            sa.Uuid(),
            sa.ForeignKey("benutzer.id", ondelete="CASCADE"),
            nullable=False,
        ),
        zeit["erstellt_am"](),
        sa.Column("laeuft_ab_am", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sitzung_benutzer_id", "sitzung", ["benutzer_id"])
    op.create_table(
        "stammdaten",
        sa.Column(
            "mandant_id",
            sa.Uuid(),
            sa.ForeignKey("mandant.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("praxisname", sa.String(200), nullable=False),
        sa.Column("berufsbezeichnung", sa.String(200)),
        sa.Column("zusatz", sa.String(200)),
        sa.Column("strasse", sa.String(120), nullable=False),
        sa.Column("hausnummer", sa.String(20), nullable=False),
        sa.Column("plz", sa.String(10), nullable=False),
        sa.Column("ort", sa.String(120), nullable=False),
        sa.Column("telefon", sa.String(50)),
        sa.Column("email", sa.String(254)),
        sa.Column("iban", sa.String(34), nullable=False),
        sa.Column("bic", sa.String(11)),
        sa.Column("steuernummer", sa.String(30)),
        zeit["erstellt_am"](),
        zeit["geaendert_am"](),
    )
    op.execute(MANDANT_POLICY.format(tabelle="stammdaten"))


def downgrade() -> None:
    op.drop_table("stammdaten")
    op.drop_table("sitzung")
    op.drop_table("benutzer")
    op.drop_table("mandant")
