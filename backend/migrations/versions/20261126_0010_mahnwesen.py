"""Mahnwesen: Zahlungserinnerung, Mahnung, Ausbuchen

- Versandauftrag trägt auch Mahnschreiben (mahnstufe, frist, eigene Anschrift und Archiv-PDF)
- Rechnung: ausbuchen (uneinbringlich) und Mahnpause
- Stammdaten: Abstand nach dem Zahlungsziel und Frist in Mahnschreiben
- neuer Status „ausgebucht“ für Auftrag und Rechnung

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

AUFTRAG_ALT = "'erfasst', 'abgerechnet', 'freigegeben', 'versendet', 'bezahlt'"
RECHNUNG_ALT = "'offen', 'bezahlt', 'storniert'"


def _ohne_rls_zwang(tabellen: list[str], sql: str) -> None:
    """Datenmigration über alle Mandanten (siehe Migration 0005)."""
    for t in tabellen:
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
    op.execute(sql)
    for t in tabellen:
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")


def upgrade() -> None:
    op.add_column("rechnung", sa.Column("ausgebucht_am", sa.Date(), nullable=True))
    op.add_column("rechnung", sa.Column("ausbuchungsgrund", sa.Text(), nullable=True))
    op.add_column(
        "rechnung", sa.Column("mahnpause", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column(
        "stammdaten",
        sa.Column("erinnerung_nach_tagen", sa.Integer(), server_default="10", nullable=False),
    )
    op.add_column(
        "stammdaten", sa.Column("mahnfrist_tage", sa.Integer(), server_default="14", nullable=False)
    )
    op.add_column("versandauftrag", sa.Column("mahnstufe", sa.Integer(), nullable=True))
    op.add_column("versandauftrag", sa.Column("frist", sa.Date(), nullable=True))
    op.add_column(
        "versandauftrag",
        sa.Column("empfaenger_zeilen", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("versandauftrag", sa.Column("pdf_archiv", sa.LargeBinary(), nullable=True))
    op.create_check_constraint(
        "versandauftrag_mahnstufe", "versandauftrag", "mahnstufe IS NULL OR mahnstufe IN (1, 2)"
    )
    op.drop_constraint("auftragstatus", "auftrag", type_="check")
    op.create_check_constraint(
        "auftragstatus", "auftrag", f"status IN ({AUFTRAG_ALT}, 'ausgebucht')"
    )
    op.drop_constraint("rechnungstatus", "rechnung", type_="check")
    op.create_check_constraint(
        "rechnungstatus", "rechnung", f"status IN ({RECHNUNG_ALT}, 'ausgebucht')"
    )


def downgrade() -> None:
    _ohne_rls_zwang(
        ["auftrag", "rechnung", "versandauftrag"],
        """
        UPDATE auftrag SET status = 'versendet' WHERE status = 'ausgebucht';
        UPDATE rechnung SET status = 'offen' WHERE status = 'ausgebucht';
        DELETE FROM versandauftrag WHERE mahnstufe IS NOT NULL;
        """,
    )
    op.drop_constraint("rechnungstatus", "rechnung", type_="check")
    op.create_check_constraint("rechnungstatus", "rechnung", f"status IN ({RECHNUNG_ALT})")
    op.drop_constraint("auftragstatus", "auftrag", type_="check")
    op.create_check_constraint("auftragstatus", "auftrag", f"status IN ({AUFTRAG_ALT})")
    op.drop_constraint("versandauftrag_mahnstufe", "versandauftrag", type_="check")
    for spalte in ("pdf_archiv", "empfaenger_zeilen", "frist", "mahnstufe"):
        op.drop_column("versandauftrag", spalte)
    op.drop_column("stammdaten", "mahnfrist_tage")
    op.drop_column("stammdaten", "erinnerung_nach_tagen")
    for spalte in ("mahnpause", "ausbuchungsgrund", "ausgebucht_am"):
        op.drop_column("rechnung", spalte)
