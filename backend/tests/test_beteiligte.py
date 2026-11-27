"""Beteiligte Stellen am Auftrag und Betreuungen als Rechnungsempfänger."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe


def _org(client: TestClient, **werte: Any) -> dict[str, Any]:
    antwort = client.post("/api/organisationen", json=werte)
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _betreuerin(client: TestClient) -> dict[str, Any]:
    return _org(
        client,
        typ="betreuung",
        anrede="frau",
        vorname="Petra",
        nachname="Vorbild",
        strasse="Lindenallee",
        hausnummer="5",
        plz="80333",
        ort="München",
        email="vorbild@betreuung.example",
    )


def test_betreuung_name_aus_vor_und_nachname(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    b = _betreuerin(client)
    assert (b["name"], b["anrede"]) == ("Petra Vorbild", "frau")

    buero = _org(client, typ="betreuung", nachname="Betreuungsbüro Beispiel")
    assert (buero["name"], buero["anrede"], buero["vorname"]) == (
        "Betreuungsbüro Beispiel",
        None,
        None,
    )

    ohne = client.post("/api/organisationen", json={"typ": "betreuung", "vorname": "X"})
    assert ohne.status_code == 422
    assert ohne.json()["detail"][0]["loc"] == ["body", "nachname"]
    # Behörden brauchen einen Namen; Personenfelder werden bei ihnen verworfen
    assert client.post("/api/organisationen", json={"typ": "behoerde"}).status_code == 422
    amt = _org(client, typ="behoerde", name="Amt", nachname="ignoriert")
    assert amt["nachname"] is None


def test_beteiligte_und_empfaenger_aus_ihnen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    polizei = _org(client, typ="behoerde", name="Polizeiinspektion Beispiel")
    betreuerin = _betreuerin(client)
    institut = _org(
        client, typ="bestattungsinstitut", name="Bestattungen Beispiel", email="i@b.example"
    )

    # Nur beteiligte Stellen können Empfänger sein
    nicht_beteiligt = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(empfaenger={"art": "behoerde", "organisation_id": polizei["id"]}),
    )
    assert nicht_beteiligt.status_code == 422
    # Institute sind keine beteiligten Stellen (dafür gibt es das Institutsfeld)
    assert (
        client.post("/api/auftraege", json=auftrag_eingabe(beteiligte=[institut["id"]])).status_code
        == 422
    )

    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            beteiligte=[polizei["id"], betreuerin["id"], polizei["id"]],
            empfaenger={"art": "behoerde", "organisation_id": betreuerin["id"]},
        ),
    ).json()
    assert [b["name"] for b in auftrag["beteiligte"]] == [
        "Polizeiinspektion Beispiel",
        "Petra Vorbild",
    ]
    assert auftrag["empfaenger"]["bezeichnung"] == "Petra Vorbild"
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert vorschau["empfaenger"] == ["Petra Vorbild", "Lindenallee 5", "80333 München"]

    # Reihenfolge ändern und eine Stelle entfernen – derselbe Eintrag bleibt erhalten
    neu = auftrag_eingabe(
        beteiligte=[betreuerin["id"]],
        empfaenger={"art": "behoerde", "organisation_id": betreuerin["id"]},
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu)
    assert geaendert.status_code == 200, geaendert.text
    assert [b["name"] for b in geaendert.json()["beteiligte"]] == ["Petra Vorbild"]

    # Wer die Empfängerin entfernt, muss einen anderen Empfänger wählen
    ohne = auftrag_eingabe(
        beteiligte=[], empfaenger={"art": "behoerde", "organisation_id": betreuerin["id"]}
    )
    assert client.put(f"/api/auftraege/{auftrag['id']}", json=ohne).status_code == 422


def test_betreuerin_wird_persoenlich_angeredet_und_nicht_automatisch_gemahnt(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    betreuerin = _betreuerin(client)
    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            beteiligte=[betreuerin["id"]],
            empfaenger={"art": "behoerde", "organisation_id": betreuerin["id"]},
        ),
    ).json()
    freigabe = client.post(f"/api/auftraege/{auftrag['id']}/freigabe", json={"sofort": True})
    assert freigabe.status_code == 200, freigabe.text
    versand = freigabe.json()["versand"]
    assert versand["weg"] == "email"
    [geplant] = client.get("/api/versand").json()["geplant"]
    assert geplant["text"].startswith("Sehr geehrte Frau Vorbild,")

    client.post(f"/api/versand/{versand['id']}/als-versendet")
    [posten] = client.get("/api/offene-posten").json()["posten"]
    assert posten["mahnung"]["automatisch"] is False
