from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import STAMMDATEN, angemeldet_mit_praxis, auftrag_eingabe


def _auftrag(client: TestClient, **abweichend: object) -> dict:  # type: ignore[type-arg]
    antwort = client.post("/api/auftraege", json=auftrag_eingabe(**abweichend))
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_vorschau_zeigt_positionen_und_empfaenger(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert vorschau["gebuehrenordnung"] == "GOÄ 2020"
    assert [p["kurz"] for p in vorschau["positionen"]] == ["GOÄ-Nr. 101", "Auslagen", "Wegegeld"]
    assert vorschau["summe"] == "179.50"
    assert vorschau["empfaenger"] == ["Anna Beispiel", "Ahornweg 3", "80335 München"]


def test_vorschau_nennt_fehlende_angaben(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, angehoerige=[], empfaenger={"art": "automatisch"})
    antwort = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau")
    assert antwort.status_code == 409
    assert "Rechnungsempfänger" in antwort.json()["detail"]


def test_vollstaendiger_ablauf(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, nummer=42)

    antwort = client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": "2026-03-12"}
    )
    assert antwort.status_code == 201, antwort.text
    rechnung = antwort.json()
    assert (rechnung["nummer"], rechnung["summe"], rechnung["status"]) == (
        "LS-0042",
        "179.50",
        "offen",
    )

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "abgerechnet"
    assert set(detail["erlaubte_aktionen"]) == {
        "Rechnung freigeben",
        "Als versendet erfassen",
        "Rechnung stornieren",
        "Zahlung erfassen",
    }

    pdf = client.get(f"/api/rechnungen/{rechnung['id']}/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    bezahlt = client.post(
        f"/api/rechnungen/{rechnung['id']}/bezahlt", json={"am": "2026-03-20"}
    ).json()
    assert (bezahlt["status"], bezahlt["bezahlt_am"]) == ("bezahlt", "2026-03-20")
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["status"] == "bezahlt"

    # Bezahlte Rechnungen lassen sich nicht stornieren
    storno = client.post(f"/api/rechnungen/{rechnung['id']}/storno", json={"grund": "Test"})
    assert storno.status_code == 409


def test_storno_und_neuausstellung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, nummer=7)
    pfad = f"/api/auftraege/{auftrag['id']}/rechnungen"
    erste = client.post(pfad, json={"rechnungsdatum": "2026-03-12"}).json()

    assert client.post(pfad, json={"rechnungsdatum": "2026-03-12"}).status_code == 409
    client.post(f"/api/rechnungen/{erste['id']}/storno", json={"grund": "Falscher Empfänger"})

    zweite = client.post(
        pfad, json={"rechnungsdatum": "2026-03-13", "fahrtkosten_abweichend": "5.12"}
    ).json()
    assert zweite["nummer"] == "LS-0007-2"
    assert zweite["summe"] == "174.39"
    assert zweite["positionen"][-1]["beschreibung"].endswith("(anteilig berechnet)")

    rechnungen = client.get(f"/api/auftraege/{auftrag['id']}").json()["rechnungen"]
    assert [(r["nummer"], r["status"]) for r in rechnungen] == [
        ("LS-0007", "storniert"),
        ("LS-0007-2", "offen"),
    ]


def test_rechnung_bleibt_unveraendert_wenn_sich_daten_aendern(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    rechnung = client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": "2026-03-12"}
    ).json()

    client.put("/api/stammdaten", json={**STAMMDATEN, "iban": "AT611904300234573201"})
    neu = auftrag_eingabe(angehoerige=[{**auftrag["angehoerige"][0], "nachname": "Geändert"}])
    client.put(f"/api/auftraege/{auftrag['id']}", json=neu)

    gespeichert = client.get(f"/api/rechnungen/{rechnung['id']}").json()
    assert gespeichert["empfaenger_zeilen"][0] == "Anna Beispiel"
    assert gespeichert == rechnung


def test_rechnungsdatum_vor_leichenschau_abgelehnt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    antwort = client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": "2026-03-01"}
    )
    assert antwort.status_code == 409
    assert "vor dem Tag" in antwort.json()["detail"]


def test_feiertag_aus_bundesland_der_praxis(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, datum="2026-01-06")  # Heilige Drei Könige, Dienstag
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert "Zuschlag H" in [p["kurz"] for p in vorschau["positionen"]]

    client.put("/api/stammdaten", json={**STAMMDATEN, "bundesland": "NW"})
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert "Zuschlag H" not in [p["kurz"] for p in vorschau["positionen"]]
