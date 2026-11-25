from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import lege_benutzer_an, login
from tests.test_mandantentrennung import STAMMDATEN


def test_speichern_und_lesen(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "a@example.org")
    login(client, "a@example.org")

    assert client.get("/api/stammdaten").json() is None
    gespeichert = client.put("/api/stammdaten", json=STAMMDATEN).json()
    assert gespeichert["iban"] == "DE89370400440532013000"  # normalisiert

    geaendert = client.put("/api/stammdaten", json={**STAMMDATEN, "ort": "Augsburg"}).json()
    assert geaendert["ort"] == "Augsburg"
    assert client.get("/api/stammdaten").json()["ort"] == "Augsburg"


def test_ungueltige_iban_abgelehnt(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "a@example.org")
    login(client, "a@example.org")
    antwort = client.put("/api/stammdaten", json={**STAMMDATEN, "iban": "DE00370400440532013000"})
    assert antwort.status_code == 422
    assert "IBAN" in antwort.text
