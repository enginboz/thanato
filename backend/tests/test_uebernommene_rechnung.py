"""Aus der Altanwendung übernommene Rechnungen: ohne Positionen, maßgeblich ist das Original-PDF."""

from io import BytesIO
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_mahnwesen import _mahnen, _nach_dem_termin, _sql
from tests.test_offene_posten import _versenden, _versendet_vor
from tests.test_versand import MIT_EMAIL, NUR_POST, Mailer, _worker


def _original() -> bytes:
    """Ein leeres einseitiges PDF – steht für das Original aus der Altanwendung."""
    schreiber = PdfWriter()
    schreiber.add_blank_page(width=595, height=842)
    puffer = BytesIO()
    schreiber.write(puffer)
    return puffer.getvalue()


ORIGINAL = _original()


def _als_uebernommen(db: Session, auftrag: dict[str, Any]) -> tuple[str, str]:
    """Macht aus der Rechnung des Auftrags eine übernommene: Kennung, Original, keine Positionen."""
    rechnung = auftrag["rechnungen"][0]
    _sql(
        db,
        "UPDATE rechnung SET gebuehrenordnung = 'Altanwendung', pdf_archiv = :pdf WHERE id = :id",
        pdf=ORIGINAL,
        id=rechnung["id"],
    )
    _sql(db, "DELETE FROM rechnungsposition WHERE rechnung_id = :id", id=rechnung["id"])
    return rechnung["nummer"], rechnung["id"]


def _seiten(pdf: bytes) -> list[str]:
    return [seite.extract_text() for seite in PdfReader(BytesIO(pdf)).pages]


def test_pdf_ist_das_original(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _, rid = _als_uebernommen(db, _versenden(client, MIT_EMAIL))
    assert client.get(f"/api/rechnungen/{rid}/pdf").content == ORIGINAL


def test_zahlungserinnerung_per_mail_mit_schreiben_und_original(
    client: TestClient, db: Session
) -> None:
    """Auf dem Original kann ein altes Konto stehen: Angehängt wird deshalb das Schreiben mit
    GiroCode und aktueller Bankverbindung, dahinter das Original."""
    angemeldet_mit_praxis(client, db)
    nummer, rid = _als_uebernommen(db, _versenden(client, MIT_EMAIL))
    _versendet_vor(db, nummer, 40)
    assert _mahnen(client, rid)["ok"] is True

    mailer = Mailer()
    assert _worker(mailer, _nach_dem_termin) is True
    [mail] = mailer.gesendet
    [(name, anhang)] = mail.anhaenge
    assert name == f"Zahlungserinnerung_{nummer}.pdf"
    schreiben, original = _seiten(anhang)
    assert "Sehr geehrte Frau Beispiel" in schreiben
    assert "GiroCode" in schreiben
    assert "DE" in schreiben  # Bankverbindung im Briefkopf
    assert original == ""

    [versand] = [v for v in client.get("/api/versand").json()["versendet"] if v["mahnstufe"] == 1]
    assert client.get(f"/api/versand/{versand['id']}/pdf").content == anhang


def test_zahlungserinnerung_per_brief_mit_original(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    nummer, rid = _als_uebernommen(db, _versenden(client, NUR_POST))
    _versendet_vor(db, nummer, 43)
    _mahnen(client, rid)
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    schreiben, original = _seiten(
        client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]}).content
    )
    assert "Sehr geehrter Herr Post" in schreiben and "GiroCode" in schreiben
    assert original == ""


def test_eigene_rechnungen_bleiben_wie_bisher(client: TestClient, db: Session) -> None:
    """Thanato-Rechnungen tragen den GiroCode selbst – im Mahnschreiben steht keiner."""
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, NUR_POST)
    nummer, rid = auftrag["rechnungen"][0]["nummer"], auftrag["rechnungen"][0]["id"]
    assert client.get(f"/api/rechnungen/{rid}/pdf").content.startswith(b"%PDF")
    _versendet_vor(db, nummer, 43)
    _mahnen(client, rid)
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    schreiben, rechnung = _seiten(
        client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]}).content
    )
    assert "GiroCode" not in schreiben
    assert nummer in rechnung and "GiroCode" in rechnung
