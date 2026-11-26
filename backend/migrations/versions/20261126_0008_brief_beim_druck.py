"""Briefe: Rechnung entsteht beim Druck – Versandauftrag hängt am Auftrag, Nummer ab Freigabe

- versandauftrag.auftrag_id (Pflicht) und versandauftrag.rechnungsnummer (Pflicht), aus der
  bisherigen Rechnung übernommen
- versandauftrag.rechnung_id darf leer sein (Brief vor dem ersten Druck)
- „höchstens ein laufender Versand“ gilt je Auftrag statt je Rechnung

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OFFEN = "status IN ('geplant', 'in_arbeit', 'fehlgeschlagen', 'unklar')"


def _ohne_rls_zwang(sql: str) -> None:
    """Datenmigration über alle Mandanten (siehe Migration 0005)."""
    op.execute("ALTER TABLE versandauftrag NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE rechnung NO FORCE ROW LEVEL SECURITY")
    op.execute(sql)
    op.execute("ALTER TABLE versandauftrag FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE rechnung FORCE ROW LEVEL SECURITY")


def upgrade() -> None:
    op.add_column("versandauftrag", sa.Column("auftrag_id", sa.Uuid(), nullable=True))
    op.add_column("versandauftrag", sa.Column("rechnungsnummer", sa.String(30), nullable=True))
    _ohne_rls_zwang("""
        UPDATE versandauftrag v SET auftrag_id = r.auftrag_id, rechnungsnummer = r.nummer
          FROM rechnung r WHERE r.id = v.rechnung_id;
    """)
    op.alter_column("versandauftrag", "auftrag_id", nullable=False)
    op.alter_column("versandauftrag", "rechnungsnummer", nullable=False)
    op.alter_column("versandauftrag", "rechnung_id", nullable=True)

    op.drop_index("ux_versandauftrag_ein_offener", table_name="versandauftrag")
    op.create_index(
        "ux_versandauftrag_ein_offener",
        "versandauftrag",
        ["auftrag_id"],
        unique=True,
        postgresql_where=sa.text(OFFEN),
    )
    op.create_index("ix_versandauftrag_auftrag_id", "versandauftrag", ["auftrag_id"])
    op.create_foreign_key(
        "versandauftrag_mandant_id_auftrag_id_fkey",
        "versandauftrag",
        "auftrag",
        ["mandant_id", "auftrag_id"],
        ["mandant_id", "id"],
    )


def downgrade() -> None:
    # Briefe ohne Rechnung (vor dem ersten Druck) gab es im alten Modell nicht.
    _ohne_rls_zwang("DELETE FROM versandauftrag WHERE rechnung_id IS NULL;")
    op.drop_constraint(
        "versandauftrag_mandant_id_auftrag_id_fkey", "versandauftrag", type_="foreignkey"
    )
    op.drop_index("ix_versandauftrag_auftrag_id", table_name="versandauftrag")
    op.drop_index("ux_versandauftrag_ein_offener", table_name="versandauftrag")
    op.create_index(
        "ux_versandauftrag_ein_offener",
        "versandauftrag",
        ["rechnung_id"],
        unique=True,
        postgresql_where=sa.text(OFFEN),
    )
    op.alter_column("versandauftrag", "rechnung_id", nullable=False)
    op.drop_column("versandauftrag", "rechnungsnummer")
    op.drop_column("versandauftrag", "auftrag_id")
