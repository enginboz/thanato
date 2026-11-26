"""Empfängerregel: Rechnungsmodus am Institut, Empfänger-Art am Auftrag, Reihenfolge der Angehörigen

- organisation.zur_weiterleitung → organisation.rechnungsmodus
  (direkt | weiterleitung | an_angehoerige)
- auftrag.empfaenger_organisation_id → auftrag.empfaenger_art
  (+ empfaenger_behoerde_id für Behörden).
  Ein Institut als Empfänger ist künftig immer das zugeordnete Institut.
- angehoeriger.reihenfolge: „die erste Angehörige“ muss eindeutig sein; erstellt_am ist es nicht
  (gleicher Zeitstempel für alle Angehörigen einer Transaktion).

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TABELLEN = ("organisation", "auftrag", "angehoeriger")


def _ohne_rls_zwang(sql: str) -> None:
    """Datenmigration über alle Mandanten.

    Die Migration läuft ohne Mandantenkontext; mit FORCE ROW LEVEL SECURITY würden UPDATEs
    stillschweigend keine Zeile treffen. Der Tabelleneigentümer hebt den Zwang deshalb nur für die
    Dauer dieser Transaktion auf (DDL ist in PostgreSQL transaktional).
    """
    for t in TABELLEN:
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
    op.execute(sql)
    for t in TABELLEN:
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")


def upgrade() -> None:
    op.add_column(
        "organisation",
        sa.Column(
            "rechnungsmodus",
            sa.Enum("direkt", "weiterleitung", "an_angehoerige", name="institutrechnungen",
                    native_enum=False, create_constraint=True, length=20),
            server_default="direkt",
            nullable=False,
        ),
    )  # fmt: skip
    op.add_column(
        "auftrag",
        sa.Column(
            "empfaenger_art",
            sa.Enum("automatisch", "bestattungsinstitut", "angehoeriger", "behoerde",
                    name="empfaengerart", native_enum=False, create_constraint=True, length=20),
            server_default="automatisch",
            nullable=False,
        ),
    )  # fmt: skip
    op.add_column("auftrag", sa.Column("empfaenger_behoerde_id", sa.Uuid(), nullable=True))
    op.add_column(
        "angehoeriger", sa.Column("reihenfolge", sa.Integer(), server_default="0", nullable=False)
    )

    _ohne_rls_zwang("""
        UPDATE organisation SET rechnungsmodus = 'weiterleitung' WHERE zur_weiterleitung;

        UPDATE auftrag a SET empfaenger_art = 'behoerde', empfaenger_behoerde_id = o.id
          FROM organisation o
         WHERE o.id = a.empfaenger_organisation_id AND o.typ = 'behoerde';

        -- War ein Institut Empfänger, wird es zugeordnet (Empfänger = zugeordnetes Institut)
        UPDATE auftrag a SET empfaenger_art = 'bestattungsinstitut', bestattungsinstitut_id = o.id
          FROM organisation o
         WHERE o.id = a.empfaenger_organisation_id AND o.typ = 'bestattungsinstitut';

        UPDATE auftrag a SET empfaenger_art = 'angehoeriger'
         WHERE EXISTS (SELECT 1 FROM angehoeriger g
                        WHERE g.auftrag_id = a.id AND g.ist_rechnungsempfaenger);

        UPDATE angehoeriger g SET reihenfolge = r.nr
          FROM (SELECT id, row_number() OVER (PARTITION BY auftrag_id ORDER BY erstellt_am, id) - 1
                       AS nr FROM angehoeriger) r
         WHERE r.id = g.id;
    """)

    op.drop_constraint(
        "auftrag_mandant_id_empfaenger_organisation_id_fkey", "auftrag", type_="foreignkey"
    )
    op.drop_column("auftrag", "empfaenger_organisation_id")
    op.drop_column("organisation", "zur_weiterleitung")
    op.create_foreign_key(
        "auftrag_mandant_id_empfaenger_behoerde_id_fkey",
        "auftrag",
        "organisation",
        ["mandant_id", "empfaenger_behoerde_id"],
        ["mandant_id", "id"],
    )
    op.create_check_constraint(
        "empfaenger_behoerde_passend",
        "auftrag",
        "(empfaenger_art = 'behoerde') = (empfaenger_behoerde_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.add_column(
        "organisation",
        sa.Column("zur_weiterleitung", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("auftrag", sa.Column("empfaenger_organisation_id", sa.Uuid(), nullable=True))
    _ohne_rls_zwang("""
        UPDATE organisation SET zur_weiterleitung = (rechnungsmodus = 'weiterleitung');
        UPDATE auftrag SET empfaenger_organisation_id = empfaenger_behoerde_id
         WHERE empfaenger_art = 'behoerde';
        UPDATE auftrag SET empfaenger_organisation_id = bestattungsinstitut_id
         WHERE empfaenger_art = 'bestattungsinstitut';
    """)
    op.drop_constraint("empfaenger_behoerde_passend", "auftrag", type_="check")
    op.drop_constraint(
        "auftrag_mandant_id_empfaenger_behoerde_id_fkey", "auftrag", type_="foreignkey"
    )
    op.create_foreign_key(
        "auftrag_mandant_id_empfaenger_organisation_id_fkey",
        "auftrag",
        "organisation",
        ["mandant_id", "empfaenger_organisation_id"],
        ["mandant_id", "id"],
    )
    op.drop_column("auftrag", "empfaenger_behoerde_id")
    op.drop_column("auftrag", "empfaenger_art")
    op.drop_column("organisation", "rechnungsmodus")
    op.drop_column("angehoeriger", "reihenfolge")
