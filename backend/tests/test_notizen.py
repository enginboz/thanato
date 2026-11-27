"""Eigene Notizen im Verlauf eines Auftrags."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.conftest import PASSWORT, angemeldet_mit_praxis, auftrag_eingabe, login
from thanato.models import Benutzer
from thanato.security import hash_passwort


def _auftrag(client: TestClient) -> dict[str, Any]:
    antwort = client.post("/api/auftraege", json=auftrag_eingabe())
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _notiz(client: TestClient, aid: str, **eingabe: object) -> dict[str, Any]:
    antwort = client.post(f"/api/auftraege/{aid}/notizen", json=eingabe)
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_notiz_hinzufuegen_auch_nachtraeglich(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    a = _notiz(client, auftrag["id"], text="Tochter angerufen:\nZahlt nächste Woche.")
    neueste = a["verlauf"][0]
    assert (neueste["text"], neueste["notiz"], neueste["benutzer"]) == (
        "Tochter angerufen:\nZahlt nächste Woche.",
        True,
        "a@example.org",
    )

    # Ein Telefonat von gestern landet an der richtigen Stelle – vor dem Anlegen des Auftrags
    gestern = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    a = _notiz(client, auftrag["id"], text="Anruf der Polizei", zeitpunkt=gestern)
    assert [e["text"] for e in a["verlauf"]][-1] == "Anruf der Polizei"
    assert not any(e["notiz"] for e in a["verlauf"] if e["text"].startswith("Auftrag"))

    morgen = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    antwort = client.post(
        f"/api/auftraege/{auftrag['id']}/notizen", json={"text": "x", "zeitpunkt": morgen}
    )
    assert antwort.status_code == 409
    leer = client.post(f"/api/auftraege/{auftrag['id']}/notizen", json={"text": "  "})
    assert leer.status_code == 422


def test_nur_eigene_notizen_loeschen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    a = _notiz(client, auftrag["id"], text="Vertippt")
    notiz = a["verlauf"][0]
    protokoll = next(e for e in a["verlauf"] if not e["notiz"])

    assert (
        client.delete(f"/api/auftraege/{auftrag['id']}/notizen/{protokoll['id']}").status_code
        == 409
    )

    # Eine Kollegin im selben Mandanten darf fremde Notizen nicht löschen
    ich = db.scalars(select(Benutzer).where(Benutzer.email == "a@example.org")).one()
    db.add(
        Benutzer(
            mandant_id=ich.mandant_id,
            email="b@example.org",
            name="Kollegin",
            passwort_hash=hash_passwort(PASSWORT),
        )
    )
    db.commit()
    login(client, "b@example.org")
    assert client.delete(f"/api/auftraege/{auftrag['id']}/notizen/{notiz['id']}").status_code == 409

    login(client, "a@example.org")
    antwort = client.delete(f"/api/auftraege/{auftrag['id']}/notizen/{notiz['id']}")
    assert antwort.status_code == 200, antwort.text
    assert "Vertippt" not in [e["text"] for e in antwort.json()["verlauf"]]
