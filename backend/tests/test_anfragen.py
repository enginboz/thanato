"""Anfragen an Institute zur Beauftragung."""

from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe
from thanato.anwendung.worker import _fake_mailer

ANGEHOERIGE = [
    {"vorname": "Anna", "nachname": "Beispiel", "anrede": "frau", "email": "anna@example.org"}
]


def _institut(client: TestClient, name: str, erfragen: bool) -> str:
    antwort = client.post(
        "/api/organisationen",
        json={
            "typ": "bestattungsinstitut",
            "name": name,
            "email": f"info@{name.lower().replace(' ', '-')}.example",
            "beauftragung_erfragen": erfragen,
        },
    )
    assert antwort.status_code == 201, antwort.text
    return antwort.json()["id"]  # type: ignore[no-any-return]


def _auftrag(client: TestClient, institut: str, erfragen: bool, **weiter: Any) -> dict[str, Any]:
    antwort = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            bestattungsinstitut_id=institut,
            beauftragung_erfragen=erfragen,
            angehoerige=ANGEHOERIGE,
            empfaenger={"art": "automatisch"},
            **weiter,
        ),
    )
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _antwort(client: TestClient, aid: str, **eingabe: Any) -> dict[str, Any]:
    antwort = client.post(f"/api/auftraege/{aid}/beauftragung", json=eingabe)
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_anfrage_und_bestaetigung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    a = _auftrag(client, lindner, erfragen=True)
    assert a["beauftragung"] == "offen"
    assert a["empfaenger"]["bezeichnung"] == "Lindner"

    # Keine Rechnung an das Institut, solange nicht bestätigt
    for pfad, body in (("freigabe", {}), ("rechnungen", {"rechnungsdatum": "2026-03-12"})):
        antwort = client.post(f"/api/auftraege/{a['id']}/{pfad}", json=body)
        assert antwort.status_code == 409
        assert "Beauftragung von Lindner" in antwort.json()["detail"]

    [gruppe] = client.get("/api/anfragen").json()
    assert (gruppe["name"], [f["nummer"] for f in gruppe["faelle"]]) == ("Lindner", [a["nummer"]])
    assert gruppe["faelle"][0]["faellig"] is True  # Leichenschau liegt lange zurück

    vorher = len(_fake_mailer.gesendet)
    antwort = client.post("/api/anfragen", json={"institut_id": lindner, "auftrag_ids": [a["id"]]})
    assert antwort.status_code == 200, antwort.text
    mail = _fake_mailer.gesendet[vorher]
    assert (mail.empfaenger, mail.betreff) == (
        "info@lindner.example",
        "Anfrage zur Beauftragung – Leichenschau",
    )
    assert "Beispiel, Hans" in mail.text and "<table" in (mail.html or "")

    detail = client.get(f"/api/auftraege/{a['id']}").json()
    assert detail["beauftragung"] == "angefragt"
    frist = (date.today() + timedelta(days=7)).isoformat()
    assert detail["wiedervorlage"]["am"] == frist
    assert "Antwort von Lindner" in detail["wiedervorlage"]["notiz"]

    detail = _antwort(client, a["id"], bestaetigt=True, notiz="per Mail bestätigt")
    assert (detail["beauftragung"], detail["wiedervorlage"]) == ("bestaetigt", None)
    assert any("bestätigt: per Mail bestätigt" in e["text"] for e in detail["verlauf"])
    assert client.get("/api/anfragen").json() == []
    assert client.post(f"/api/auftraege/{a['id']}/freigabe", json={}).status_code == 200


def test_nicht_beauftragt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    zweite = _institut(client, "Peter Paul Lindner", erfragen=False)

    # Ohne neues Institut: Rechnung an die Angehörigen
    a = _auftrag(client, lindner, erfragen=True)
    detail = _antwort(client, a["id"], bestaetigt=False)
    assert (detail["bestattungsinstitut"], detail["beauftragung"]) == (None, "nicht_erfragen")
    assert detail["empfaenger"]["bezeichnung"] == "Anna Beispiel"

    # Anderes Institut, dort ebenfalls anfragen
    b = _auftrag(client, lindner, erfragen=True)
    detail = _antwort(
        client, b["id"], bestaetigt=False, neues_institut_id=zweite, dort_erfragen=True
    )
    assert (detail["bestattungsinstitut"]["name"], detail["beauftragung"]) == (
        "Peter Paul Lindner",
        "offen",
    )
    assert [g["name"] for g in client.get("/api/anfragen").json()] == ["Peter Paul Lindner"]


def test_formular_und_ohne_anfrage(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    andere = _institut(client, "Bestattungen Beispiel", erfragen=False)

    ohne = _auftrag(client, andere, erfragen=False)
    assert ohne["beauftragung"] == "nicht_erfragen"
    assert client.post(f"/api/auftraege/{ohne['id']}/freigabe", json={}).status_code == 200

    # Bestätigt bleibt bestätigt, solange das Institut gleich ist – ein Wechsel fragt neu
    a = _auftrag(client, lindner, erfragen=True)
    _antwort(client, a["id"], bestaetigt=True)
    gleich = auftrag_eingabe(
        bestattungsinstitut_id=lindner, beauftragung_erfragen=True, angehoerige=ANGEHOERIGE
    )
    assert (
        client.put(f"/api/auftraege/{a['id']}", json=gleich).json()["beauftragung"] == "bestaetigt"
    )
    gewechselt = {**gleich, "bestattungsinstitut_id": andere}
    assert (
        client.put(f"/api/auftraege/{a['id']}", json=gewechselt).json()["beauftragung"] == "offen"
    )

    # Frisch erfasste Leichenschau: noch nicht anfragbar
    heute = _auftrag(client, lindner, erfragen=True, datum=date.today().isoformat())
    assert heute["beauftragung_ab"] > date.today().isoformat()
    faelle = {f["nummer"]: f for g in client.get("/api/anfragen").json() for f in g["faelle"]}
    assert faelle[heute["nummer"]]["faellig"] is False
