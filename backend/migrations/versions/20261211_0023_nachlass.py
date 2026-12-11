"""Rechnungsempfänger „Nachlass“ (Erben unbekannt, über das Nachlassgericht)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-11
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_ARTEN_ALT = "'automatisch', 'bestattungsinstitut', 'angehoeriger', 'behoerde'"


def _entfernen() -> None:
    op.drop_constraint("empfaenger_behoerde_passend", "auftrag", type_="check")
    op.drop_constraint("empfaengerart", "auftrag", type_="check")


def _anlegen(arten: str, mit_behoerde: str) -> None:
    op.create_check_constraint("empfaengerart", "auftrag", f"empfaenger_art IN ({arten})")
    op.create_check_constraint(
        "empfaenger_behoerde_passend",
        "auftrag",
        f"(empfaenger_art IN ({mit_behoerde})) = (empfaenger_behoerde_id IS NOT NULL)",
    )


def upgrade() -> None:
    _entfernen()
    _anlegen(f"{_ARTEN_ALT}, 'nachlass'", "'behoerde', 'nachlass'")


def downgrade() -> None:
    # Nachlass-Empfänger werden wieder zur Behörde (dem Nachlassgericht)
    _entfernen()
    op.execute("ALTER TABLE auftrag NO FORCE ROW LEVEL SECURITY")
    op.execute("UPDATE auftrag SET empfaenger_art = 'behoerde' WHERE empfaenger_art = 'nachlass'")
    op.execute("ALTER TABLE auftrag FORCE ROW LEVEL SECURITY")
    _anlegen(_ARTEN_ALT, "'behoerde'")
