"""Die Mandantentrennung wird von der Datenbank erzwungen – auch wenn der Code sie vergisst."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from tests.conftest import lege_benutzer_an, login
from thanato.db import assert_role_respects_rls, bind_mandant, get_engine
from thanato.models import Stammdaten

STAMMDATEN = {
    "praxisname": "Dr. A",
    "strasse": "Hauptstraße",
    "hausnummer": "1",
    "plz": "80331",
    "ort": "München",
    "iban": "DE89 3704 0044 0532 0130 00",
}


def test_db_rolle_umgeht_rls_nicht() -> None:
    assert_role_respects_rls(get_engine())


def test_api_zeigt_nur_eigene_stammdaten(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "a@example.org", "Praxis A")
    lege_benutzer_an(db, "b@example.org", "Praxis B")

    login(client, "a@example.org")
    assert client.put("/api/stammdaten", json=STAMMDATEN).status_code == 200

    login(client, "b@example.org")
    assert client.get("/api/stammdaten").json() is None


def test_ungefilterte_abfrage_sieht_trotzdem_nur_eigenen_mandanten(db: Session) -> None:
    a = lege_benutzer_an(db, "a@example.org", "Praxis A")
    b = lege_benutzer_an(db, "b@example.org", "Praxis B")
    for benutzer in (a, b):
        bind_mandant(db, benutzer.mandant_id)
        db.add(
            Stammdaten(
                mandant_id=benutzer.mandant_id, **{**STAMMDATEN, "iban": "DE89370400440532013000"}
            )
        )
        db.commit()

    bind_mandant(db, a.mandant_id)
    # Absichtlich ohne WHERE mandant_id = … – die Policy filtert.
    alle = db.scalars(select(Stammdaten)).all()
    assert [s.mandant_id for s in alle] == [a.mandant_id]


def test_ohne_mandantenkontext_keine_daten(db: Session) -> None:
    a = lege_benutzer_an(db, "a@example.org")
    bind_mandant(db, a.mandant_id)
    db.add(Stammdaten(mandant_id=a.mandant_id, **{**STAMMDATEN, "iban": "DE89370400440532013000"}))
    db.commit()

    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM stammdaten")).scalar_one() == 0


def test_schreiben_fuer_fremden_mandanten_verboten(db: Session) -> None:
    a = lege_benutzer_an(db, "a@example.org", "Praxis A")
    b = lege_benutzer_an(db, "b@example.org", "Praxis B")

    bind_mandant(db, a.mandant_id)
    db.add(Stammdaten(mandant_id=b.mandant_id, **{**STAMMDATEN, "iban": "DE89370400440532013000"}))
    with pytest.raises(ProgrammingError, match="row-level security"):
        db.commit()
