from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok", "datenbank": True}


def test_info_ohne_anmeldung(client: TestClient) -> None:
    info = client.get("/api/info").json()
    assert info["lizenz"] == "AGPL-3.0-or-later"
    assert info["quellcode_url"].startswith("https://")
    assert info["version"]
