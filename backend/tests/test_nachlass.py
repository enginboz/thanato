"""Rechnung an den Nachlass über das Nachlassgericht – Ablauf über die API."""

from io import BytesIO
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe
from thanato.domain import nachlass, zeit

GERICHT = "Amtsgericht München – Nachlassgericht"


def _org(client: TestClient, **daten: Any) -> dict[str, Any]:
    antwort = client.post("/api/organisationen", json=daten)
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _gericht(client: TestClient) -> dict[str, Any]:
    # Mit E-Mail-Adresse – an den Nachlass geht es trotzdem per Post
    return _org(
        client,
        typ="behoerde",
        name=GERICHT,
        email="nachlass@gericht.example",
        strasse="Infanteriestraße",
        hausnummer="5",
        plz="80097",
        ort="München",
    )


def _eingabe(gericht_id: str, **weiter: Any) -> dict[str, object]:
    daten: dict[str, Any] = {
        "angehoerige": [],
        "beteiligte": [gericht_id],
        "empfaenger": {"art": "nachlass", "organisation_id": gericht_id},
    }
    return auftrag_eingabe(**(daten | weiter))


def test_an_den_nachlass_und_spaeter_an_die_erben(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    gericht = _gericht(client)
    antwort = client.post("/api/auftraege", json=_eingabe(gericht["id"]))
    assert antwort.status_code == 201, antwort.text
    a = antwort.json()
    assert (a["empfaenger_wahl"], a["empfaenger"]["bezeichnung"]) == (
        "nachlass",
        "Nachlass Hans Beispiel (Erben unbekannt)",
    )
    assert a["empfaenger"]["email"] is None

    antwort = client.post(f"/api/auftraege/{a['id']}/freigabe", json={})
    assert antwort.status_code == 200, antwort.text
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    assert brief["betreff"] == (
        "Nachlass Hans Beispiel, geb. 01.05.1940 – Bitte um Mitteilung der Erben"
    )

    druck = client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]})
    anschreiben, rechnung = (
        " ".join(s.extract_text().split()) for s in PdfReader(BytesIO(druck.content)).pages
    )
    for text in (anschreiben, rechnung):
        assert "Nachlass Hans Beispiel (Erben unbekannt)" in text
        assert f"c/o {GERICHT}" in text
    assert "Bitte um Mitteilung der Erben" in anschreiben  # sichtbarer Betreff
    assert "zuletzt wohnhaft in Lindenstraße 12, 80333 München" in anschreiben
    assert "Vielen Dank und freundliche Grüße" in anschreiben

    # Versendet: Wiedervorlage in drei Monaten statt Mahnungen
    assert client.post(f"/api/versand/{brief['id']}/als-versendet").status_code == 200
    detail = client.get(f"/api/auftraege/{a['id']}").json()
    assert detail["status"] == "versendet"
    assert detail["wiedervorlage"] == {
        "am": nachlass.wiedervorlage_am(zeit.heute()).isoformat(),
        "notiz": f"Antwort von {GERICHT} zu den Erben abwarten",
        "faellig": False,
    }
    assert detail["offener_posten"]["mahnung"]["automatisch"] is False

    # Ohne eingetragene Erben lässt sich nicht umstellen
    antwort = client.post(f"/api/auftraege/{a['id']}/an-angehoerige", json={"grund": "x"})
    assert antwort.status_code == 409 and "Erben als Angehörige" in antwort.json()["detail"]

    # Das Gericht nennt die Erbin: eintragen (Empfänger bleibt der Nachlass) und umstellen
    erbin = {
        "vorname": "Erna",
        "nachname": "Erbin",
        "strasse": "Ahornweg",
        "hausnummer": "3",
        "plz": "80335",
        "ort": "München",
    }
    neu = _eingabe(gericht["id"], angehoerige=[erbin])
    antwort = client.put(f"/api/auftraege/{a['id']}", json=neu)
    assert antwort.status_code == 200, antwort.text
    assert antwort.json()["empfaenger"]["art"] == "nachlass"
    antwort = client.post(
        f"/api/auftraege/{a['id']}/an-angehoerige", json={"grund": "Erben bekannt"}
    )
    assert antwort.status_code == 200, antwort.text
    detail = antwort.json()
    assert (detail["status"], detail["rechnungen"][0]["status"]) == ("erfasst", "storniert")
    assert detail["rechnungen"][0]["storno_grund"] == "Erben bekannt"
    assert (detail["empfaenger"]["art"], detail["empfaenger"]["bezeichnung"]) == (
        "angehoeriger",
        "Erna Erbin",
    )
    assert detail["wiedervorlage"] is None
    texte = [e["text"] for e in detail["verlauf"]]
    assert (
        "Rechnung geht künftig an Erna Erbin statt an Nachlass Hans Beispiel (Erben unbekannt)"
        in texte
    )
    assert "Wiedervorlage erledigt: Erben bekannt" in texte


def test_nachlassgericht_muss_beteiligte_behoerde_sein(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    betreuung = _org(client, typ="betreuung", name="Betreuung Exempel", nachname="Exempel")
    antwort = client.post("/api/auftraege", json=_eingabe(betreuung["id"]))
    assert antwort.status_code == 422 and "Nachlassgericht" in antwort.json()["detail"]

    gericht = _gericht(client)
    ohne = _eingabe(gericht["id"], beteiligte=[])
    antwort = client.post("/api/auftraege", json=ohne)
    assert antwort.status_code == 422
