"""Anlagen zum Auftrag: hochladen, ansehen bzw. herunterladen, löschen."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe, lege_benutzer_an, login
from thanato.domain.anlage import MAX_GROESSE

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
EML = b"From: betreuung@example.org\r\nSubject: Absage\r\n\r\nNicht zustaendig."


def _auftrag(client: TestClient) -> dict[str, Any]:
    return client.post("/api/auftraege", json=auftrag_eingabe()).json()  # type: ignore[no-any-return]


def _hoch(
    client: TestClient, aid: str, inhalt: bytes, name: str, beschreibung: str | None = None
) -> Any:
    params = {"dateiname": name} | ({"beschreibung": beschreibung} if beschreibung else {})
    return client.post(
        f"/api/auftraege/{aid}/anlagen",
        params=params,
        content=inhalt,
        headers={"Content-Type": "application/octet-stream"},
    )


def test_pdf_im_browser(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client)
    antwort = _hoch(client, a["id"], PDF, "Schreiben Betreuerin.pdf", "Absage der Betreuerin")
    assert antwort.status_code == 201, antwort.text
    anlage = antwort.json()
    assert (anlage["art"], anlage["groesse"], anlage["beschreibung"]) == (
        "pdf",
        len(PDF),
        "Absage der Betreuerin",
    )

    datei = client.get(f"/api/anlagen/{anlage['id']}")
    assert datei.content == PDF
    assert datei.headers["content-type"] == "application/pdf"
    assert datei.headers["content-disposition"].startswith("inline;")
    assert datei.headers["x-content-type-options"] == "nosniff"

    detail = client.get(f"/api/auftraege/{a['id']}").json()
    assert [x["dateiname"] for x in detail["anlagen"]] == ["Schreiben Betreuerin.pdf"]
    assert any(
        e["text"] == "Anlage hinzugefügt: Schreiben Betreuerin.pdf" for e in detail["verlauf"]
    )


def test_eml_und_verkleidetes_html_nur_herunterladen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client)
    eml = _hoch(client, a["id"], EML, "Absage Müller.eml").json()
    assert eml["art"] == "datei"
    datei = client.get(f"/api/anlagen/{eml['id']}")
    assert datei.headers["content-type"] == "application/octet-stream"
    assert datei.headers["content-disposition"].startswith("attachment;")
    assert "filename*=UTF-8''Absage%20M%C3%BCller.eml" in datei.headers["content-disposition"]

    # HTML mit Endung .pdf wird am Inhalt erkannt und nicht angezeigt
    html = _hoch(client, a["id"], b"<html><script>alert(1)</script>", "harmlos.pdf").json()
    assert html["art"] == "datei"
    assert (
        client.get(f"/api/anlagen/{html['id']}")
        .headers["content-disposition"]
        .startswith("attachment;")
    )

    # Pfade im Namen werden entfernt
    assert _hoch(client, a["id"], PDF, "../../etc/passwd").json()["dateiname"] == "passwd"


def test_groesse(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client)
    assert _hoch(client, a["id"], b"", "leer.pdf").status_code == 409
    zu_gross = _hoch(client, a["id"], b"0" * (MAX_GROESSE + 1), "gross.bin")
    assert zu_gross.status_code == 409
    assert "20 MB" in zu_gross.json()["detail"]


def test_loeschen_und_mandantentrennung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client)
    anlage = _hoch(client, a["id"], PDF, "Brief.pdf").json()

    lege_benutzer_an(db, "fremd@example.org", "Andere Praxis")
    login(client, "fremd@example.org")
    assert client.get(f"/api/anlagen/{anlage['id']}").status_code == 404
    assert client.delete(f"/api/anlagen/{anlage['id']}").status_code == 404

    login(client, "a@example.org")
    assert client.delete(f"/api/anlagen/{anlage['id']}").status_code == 200
    assert client.get(f"/api/anlagen/{anlage['id']}").status_code == 404
    detail = client.get(f"/api/auftraege/{a['id']}").json()
    assert detail["anlagen"] == []
    assert any(e["text"] == "Anlage gelöscht: Brief.pdf" for e in detail["verlauf"])
