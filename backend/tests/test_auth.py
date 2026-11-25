from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import PASSWORT, lege_benutzer_an, login


def test_ohne_login_kein_zugriff(client: TestClient) -> None:
    assert client.get("/api/auth/ich").status_code == 401
    assert client.get("/api/stammdaten").status_code == 401


def test_login_und_logout(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "aerztin@example.org", "Praxis A")

    login(client, "aerztin@example.org")
    ich = client.get("/api/auth/ich").json()
    assert ich["email"] == "aerztin@example.org"
    assert ich["mandant"]["name"] == "Praxis A"

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/ich").status_code == 401


def test_falsches_passwort_und_unbekannte_email_gleiche_antwort(
    client: TestClient, db: Session
) -> None:
    lege_benutzer_an(db, "aerztin@example.org")
    falsch = client.post(
        "/api/auth/login", json={"email": "aerztin@example.org", "passwort": "falsch"}
    )
    unbekannt = client.post(
        "/api/auth/login", json={"email": "niemand@example.org", "passwort": PASSWORT}
    )
    assert falsch.status_code == unbekannt.status_code == 401
    assert falsch.json() == unbekannt.json()


def test_email_gross_klein_egal(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "aerztin@example.org")
    login(client, "Aerztin@Example.org")


def test_schreibende_anfrage_ohne_csrf_header_abgelehnt(db: Session) -> None:
    from thanato.main import create_app

    with TestClient(create_app()) as ohne_header:
        antwort = ohne_header.post(
            "/api/auth/login", json={"email": "a@example.org", "passwort": "x"}
        )
    assert antwort.status_code == 403
