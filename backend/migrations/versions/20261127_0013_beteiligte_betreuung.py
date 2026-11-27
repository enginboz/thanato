"""Betreuung als Organisationstyp, beteiligte Stellen am Auftrag

- organisation: Typ „betreuung“, dazu Anrede, Vor- und Nachname (für die persönliche Anrede)
- beteiligung: Behörden und Betreuungen, die an einem Auftrag beteiligt sind; der Empfänger
  „Behörde“ wird aus ihnen gewählt. Bestehende Empfänger-Behörden werden als beteiligt übernommen.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

MANDANT_POLICY = """
ALTER TABLE beteiligung ENABLE ROW LEVEL SECURITY;
ALTER TABLE beteiligung FORCE ROW LEVEL SECURITY;
CREATE POLICY mandantentrennung ON beteiligung
    USING (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid)
    WITH CHECK (mandant_id = nullif(current_setting('app.mandant_id', true), '')::uuid);
"""


def _typ_constraint(werte: list[str]) -> None:
    op.drop_constraint("organisationtyp", "organisation", type_="check")
    liste = ", ".join(f"'{w}'" for w in werte)
    op.create_check_constraint("organisationtyp", "organisation", f"typ IN ({liste})")


def upgrade() -> None:
    _typ_constraint(["bestattungsinstitut", "behoerde", "betreuung"])
    op.add_column(
        "organisation",
        sa.Column(
            "anrede",
            sa.Enum(
                "frau", "herr", name="anrede", native_enum=False, create_constraint=True, length=20
            ),
            nullable=True,
        ),
    )
    op.add_column("organisation", sa.Column("vorname", sa.String(120), nullable=True))
    op.add_column("organisation", sa.Column("nachname", sa.String(120), nullable=True))

    op.create_table(
        "beteiligung",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "mandant_id",
            sa.Uuid(),
            server_default=sa.text("nullif(current_setting('app.mandant_id', true), '')::uuid"),
            nullable=False,
        ),
        sa.Column("auftrag_id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("reihenfolge", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(["mandant_id"], ["mandant.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["mandant_id", "auftrag_id"],
            ["auftrag.mandant_id", "auftrag.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["mandant_id", "organisation_id"], ["organisation.mandant_id", "organisation.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("auftrag_id", "organisation_id"),
    )
    op.create_index("ix_beteiligung_mandant_id", "beteiligung", ["mandant_id"])
    op.create_index("ix_beteiligung_auftrag_id", "beteiligung", ["auftrag_id"])
    op.create_index("ix_beteiligung_organisation_id", "beteiligung", ["organisation_id"])
    op.execute(MANDANT_POLICY)

    # Bisherige Empfänger-Behörden sind ab jetzt beteiligte Stellen (Datenmigration über alle
    # Mandanten, siehe Migration 0005).
    op.execute("ALTER TABLE auftrag NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE beteiligung NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "INSERT INTO beteiligung (id, mandant_id, auftrag_id, organisation_id) "
        "SELECT gen_random_uuid(), mandant_id, id, empfaenger_behoerde_id FROM auftrag "
        "WHERE empfaenger_behoerde_id IS NOT NULL"
    )
    op.execute("ALTER TABLE beteiligung FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE auftrag FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("beteiligung")
    op.drop_column("organisation", "nachname")
    op.drop_column("organisation", "vorname")
    op.drop_column("organisation", "anrede")
    op.execute("ALTER TABLE organisation NO FORCE ROW LEVEL SECURITY")
    op.execute("UPDATE organisation SET typ = 'behoerde' WHERE typ = 'betreuung'")
    op.execute("ALTER TABLE organisation FORCE ROW LEVEL SECURITY")
    _typ_constraint(["bestattungsinstitut", "behoerde"])
