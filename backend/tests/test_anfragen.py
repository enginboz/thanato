"""Anfragen an Institute zur Beauftragung."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import STAMMDATEN, angemeldet_mit_praxis, auftrag_eingabe
from tests.test_mahnwesen import _sql
from thanato.anwendung.anfragen import naechste_anfragen
from thanato.anwendung.worker import _fake_mailer
from thanato.db import get_sessionmaker
from thanato.domain import zeit
from thanato.integrationen.mail import FakeMailer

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
    frist = (zeit.heute() + timedelta(days=7)).isoformat()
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
    heute = _auftrag(client, lindner, erfragen=True, datum=zeit.heute().isoformat())
    assert heute["beauftragung_ab"] > zeit.heute().isoformat()
    faelle = {f["nummer"]: f for g in client.get("/api/anfragen").json() for f in g["faelle"]}
    assert faelle[heute["nummer"]]["faellig"] is False


# --- Automatisch -----------------------------------------------------------------------------


def _worker(mailer: Any, tage: int = 400) -> bool:
    """Worker-Durchlauf mit einer Uhr weit in der Zukunft – alles Geplante ist dann fällig."""
    spaeter = datetime.now(UTC) + timedelta(days=tage)
    return naechste_anfragen(
        get_sessionmaker(), lambda db, m: (mailer, "praxis@example.org"), lambda: spaeter
    )


def _geplant(client: TestClient) -> dict[int, dict[str, Any]]:
    return {f["nummer"]: f for g in client.get("/api/anfragen").json() for f in g["faelle"]}


def test_automatisch_gebuendelt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    a, b = _auftrag(client, lindner, erfragen=True), _auftrag(client, lindner, erfragen=True)
    geplant = _geplant(client)
    assert geplant[a["nummer"]]["geplant_fuer"] is not None
    assert client.get(f"/api/auftraege/{a['id']}").json()["anfrage_geplant_fuer"] is not None

    mailer = FakeMailer()
    assert _worker(mailer) is True
    assert _worker(mailer) is False  # alles erledigt
    [mail] = mailer.gesendet  # eine Mail für beide Fälle
    assert mail.empfaenger == "info@lindner.example" and mail.text.count("Beispiel, Hans") == 2
    for x in (a, b):
        detail = client.get(f"/api/auftraege/{x['id']}").json()
        assert detail["beauftragung"] == "angefragt"
        assert detail["anfrage_geplant_fuer"] is None
        assert any("gesendet (automatisch)" in e["text"] for e in detail["verlauf"])


def test_geplante_anfrage_entfaellt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    a = _auftrag(client, lindner, erfragen=True)
    _antwort(client, a["id"], bestaetigt=True)  # Lindner hat vorher angerufen
    b = _auftrag(client, lindner, erfragen=True)
    ohne = auftrag_eingabe(
        bestattungsinstitut_id=lindner, beauftragung_erfragen=False, angehoerige=ANGEHOERIGE
    )
    client.put(f"/api/auftraege/{b['id']}", json=ohne)  # Haken heraus
    mailer = FakeMailer()
    _worker(mailer)
    assert mailer.gesendet == []


def test_automatik_aus_und_wieder_an(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    client.put("/api/stammdaten", json={**STAMMDATEN, "anfragen_automatisch": False})
    lindner = _institut(client, "Lindner", erfragen=True)
    a = _auftrag(client, lindner, erfragen=True)
    assert _geplant(client)[a["nummer"]]["geplant_fuer"] is None
    mailer = FakeMailer()
    _worker(mailer)
    assert mailer.gesendet == []

    client.put("/api/stammdaten", json={**STAMMDATEN, "anfragen_automatisch": True})
    assert _geplant(client)[a["nummer"]]["geplant_fuer"] is not None


def test_fehlschlag_und_ohne_email(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    lindner = _institut(client, "Lindner", erfragen=True)
    a = _auftrag(client, lindner, erfragen=True)

    class Kaputt(FakeMailer):
        def senden(self, nachricht: Any) -> str:
            raise ConnectionError("Bridge nicht erreichbar")

    _worker(Kaputt())
    f = _geplant(client)[a["nummer"]]
    assert (f["beauftragung"], f["fehler"]) == ("offen", "ConnectionError: Bridge nicht erreichbar")
    assert f["geplant_fuer"] is not None  # wird erneut versucht
    mailer = FakeMailer()
    _worker(mailer, tage=401)
    assert len(mailer.gesendet) == 1

    # Institut ohne E-Mail: nichts senden, Grund anzeigen
    ohne_mail = client.post(
        "/api/organisationen",
        json={"typ": "bestattungsinstitut", "name": "Ohne Mail", "email": "x@example.org"},
    ).json()
    _sql(db, "UPDATE organisation SET email = NULL WHERE id = :id", id=ohne_mail["id"])
    b = _auftrag(client, ohne_mail["id"], erfragen=True)
    _worker(mailer, tage=402)
    assert len(mailer.gesendet) == 1
    assert "keine E-Mail-Adresse" in _geplant(client)[b["nummer"]]["fehler"]


def test_mehrere_bestaetigen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    denk = _institut(client, "Denk", erfragen=True)
    a, b, c = (_auftrag(client, denk, erfragen=True) for _ in range(3))
    ids = [x["id"] for x in (a, b, c)]
    client.post("/api/anfragen", json={"institut_id": denk, "auftrag_ids": ids})

    # Nur angefragte Fälle dieses Instituts – sonst wird nichts geändert
    andere = _institut(client, "Andere", erfragen=True)
    falsch = client.post(
        "/api/anfragen/bestaetigungen", json={"institut_id": andere, "auftrag_ids": ids[:1]}
    )
    assert falsch.status_code == 409 and "nicht angefragt" in falsch.json()["detail"]

    antwort = client.post(
        "/api/anfragen/bestaetigungen",
        json={"institut_id": denk, "auftrag_ids": ids[:2], "notiz": "Mail vom 05.12."},
    )
    assert antwort.status_code == 200, antwort.text
    assert antwort.json()["detail"] == "2 Fälle als bestätigt erfasst."
    for x in (a, b):
        detail = client.get(f"/api/auftraege/{x['id']}").json()
        assert (detail["beauftragung"], detail["wiedervorlage"]) == ("bestaetigt", None)
        assert any("bestätigt: Mail vom 05.12." in e["text"] for e in detail["verlauf"])
        assert client.post(f"/api/auftraege/{x['id']}/freigabe", json={}).status_code == 200

    # Nicht angehakt: bleibt angefragt, mit Wiedervorlage
    rest = client.get(f"/api/auftraege/{c['id']}").json()
    assert rest["beauftragung"] == "angefragt" and rest["wiedervorlage"] is not None

    # Schon bestätigt: nicht noch einmal
    noch = client.post(
        "/api/anfragen/bestaetigungen", json={"institut_id": denk, "auftrag_ids": ids[:1]}
    )
    assert noch.status_code == 409
