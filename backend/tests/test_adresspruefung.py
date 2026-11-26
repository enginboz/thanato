import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import lege_benutzer_an, login
from tests.test_entfernung import NOMINATIM_TREFFER, _nominatim
from thanato.domain.adresspruefung import PruefStatus, Treffer, vergleiche
from thanato.domain.anschrift import Adresse
from thanato.integrationen.adresspruefung import GeocoderAdresspruefer

EINGABE = Adresse("Lindenstraße", "12", "80333", "München")


def treffer(**abweichend: str | None) -> Treffer:
    teile: dict[str, str | None] = {
        "strasse": "Lindenstraße", "hausnummer": "12", "plz": "80333", "ort": "München",
    }  # fmt: skip
    teile.update(abweichend)
    return Treffer(lon=11.5, lat=48.1, **teile)


def test_exakter_treffer() -> None:
    assert vergleiche(EINGABE, treffer()).status == PruefStatus.GEFUNDEN


def test_schreibweisen_gelten_als_gleich() -> None:
    eingabe = Adresse("lindenstr.", "12 ", "80333", "münchen")
    assert vergleiche(eingabe, treffer()).status == PruefStatus.GEFUNDEN
    assert vergleiche(Adresse("Lindenstrasse", "12", "80333", "München"), treffer()).status == (
        PruefStatus.GEFUNDEN
    )
    assert vergleiche(
        Adresse("Lindenstraße", "4 a", "80333", "München"), treffer(hausnummer="4a")
    ).status == (PruefStatus.GEFUNDEN)


def test_abweichende_plz_mit_vorschlag() -> None:
    ergebnis = vergleiche(Adresse("Lindenstraße", "12", "80335", "München"), treffer())
    assert ergebnis.status == PruefStatus.ABWEICHUNG
    assert ergebnis.hinweise == ["PLZ weicht ab (gefunden: 80333)."]
    assert ergebnis.vorschlag == EINGABE


def test_unbekannte_hausnummer_ohne_vorschlag() -> None:
    ergebnis = vergleiche(EINGABE, treffer(hausnummer=None))
    assert ergebnis.status == PruefStatus.ABWEICHUNG
    assert ergebnis.hinweise == ["Hausnummer ist dem Kartendienst nicht bekannt."]
    assert ergebnis.vorschlag is None  # nichts zu übernehmen


def test_pruefer_ueber_nominatim() -> None:
    pruefer = GeocoderAdresspruefer(
        _nominatim(httpx.MockTransport(lambda r: httpx.Response(200, json=NOMINATIM_TREFFER)))
    )
    assert pruefer.pruefe(EINGABE).status == PruefStatus.GEFUNDEN

    leer = GeocoderAdresspruefer(
        _nominatim(httpx.MockTransport(lambda r: httpx.Response(200, json=[])))
    )
    assert leer.pruefe(EINGABE).status == PruefStatus.NICHT_GEFUNDEN

    kaputt = GeocoderAdresspruefer(_nominatim(httpx.MockTransport(lambda r: httpx.Response(500))))
    assert kaputt.pruefe(EINGABE).status == PruefStatus.NICHT_ERREICHBAR


def test_api_endpunkt(client: TestClient, db: Session) -> None:
    lege_benutzer_an(db, "a@example.org")
    login(client, "a@example.org")
    adresse = {"strasse": "Lindenstraße", "hausnummer": "12", "plz": "80333", "ort": "München"}
    assert client.post("/api/adressen/pruefen", json=adresse).json() == {
        "status": "gefunden",
        "hinweise": [],
        "vorschlag": None,
    }
    unbekannt = client.post("/api/adressen/pruefen", json={**adresse, "strasse": "Unbekannter Weg"})
    assert unbekannt.json()["status"] == "nicht_gefunden"


def test_api_ohne_login(client: TestClient) -> None:
    adresse = {"strasse": "Lindenstraße", "hausnummer": "12", "plz": "80333", "ort": "München"}
    assert client.post("/api/adressen/pruefen", json=adresse).status_code == 401
