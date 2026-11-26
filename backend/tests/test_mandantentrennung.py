"""Die Mandantentrennung wird von der Datenbank erzwungen – auch wenn der Code sie vergisst."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from tests.conftest import lege_benutzer_an, login
from thanato.db import assert_role_respects_rls, bind_mandant, get_engine
from thanato.models import Auftrag, Organisation, OrganisationTyp, Stammdaten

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


def test_mandant_id_kommt_automatisch_aus_dem_kontext(db: Session) -> None:
    a = lege_benutzer_an(db, "a@example.org")
    bind_mandant(db, a.mandant_id)
    org = Organisation(typ=OrganisationTyp.BEHOERDE, name="Gesundheitsamt")
    db.add(org)
    db.commit()
    assert org.mandant_id == a.mandant_id


def test_ohne_kontext_kann_nichts_angelegt_werden(db: Session) -> None:
    db.add(Organisation(typ=OrganisationTyp.BEHOERDE, name="Gesundheitsamt"))
    with pytest.raises(ProgrammingError, match="row-level security"):
        db.commit()


_AUFTRAG_MIT_INSTITUT = """
INSERT INTO auftrag (
    id, nummer, datum, uhrzeit, status, besondere_umstaende,
    verstorbene_nachname, verstorbene_vorname, verstorbene_geburtsdatum, verstorbene_geschlecht,
    einsatzort_strasse, einsatzort_hausnummer, einsatzort_plz, einsatzort_ort,
    bestattungsinstitut_id
) VALUES (
    gen_random_uuid(), 1, '2026-01-01', '12:00', 'erfasst', false,
    'X', 'Y', '1950-01-01', 'unbekannt',
    'S', '1', '80331', 'M',
    :fremd
)
"""


def test_verweis_auf_organisation_eines_fremden_mandanten_unmoeglich(db: Session) -> None:
    """Fremdschlüssel werden an RLS vorbei geprüft – deshalb zusammengesetzt mit mandant_id."""
    a = lege_benutzer_an(db, "a@example.org", "Praxis A")
    b = lege_benutzer_an(db, "b@example.org", "Praxis B")

    bind_mandant(db, b.mandant_id)
    fremd = Organisation(typ=OrganisationTyp.BESTATTUNGSINSTITUT, name="Institut B")
    db.add(fremd)
    db.commit()

    bind_mandant(db, a.mandant_id)
    with pytest.raises(IntegrityError, match="foreign key"):
        db.execute(
            text(_AUFTRAG_MIT_INSTITUT),
            {"fremd": fremd.id},
        )
    db.rollback()
    bind_mandant(db, a.mandant_id)
    assert db.scalars(select(Auftrag)).all() == []


def test_datenbank_erzwingt_vollstaendige_meldeadresse(db: Session) -> None:
    a = lege_benutzer_an(db, "a@example.org")
    bind_mandant(db, a.mandant_id)
    sql = _AUFTRAG_MIT_INSTITUT.replace("bestattungsinstitut_id", "meldeadresse_art").replace(
        ":fremd", "'abweichend'"
    )
    with pytest.raises(IntegrityError, match="meldeadresse_vollstaendig"):
        db.execute(text(sql))
    db.rollback()
