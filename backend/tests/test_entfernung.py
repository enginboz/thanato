import httpx
import pytest

from thanato.domain.anschrift import Adresse
from thanato.integrationen.entfernung import (
    EntfernungNichtErmittelbar,
    FakeEntfernungsdienst,
    OrsEntfernungsdienst,
)
from thanato.integrationen.nominatim import Nominatim

PRAXIS = Adresse("Praxisweg", "1", "80331", "München")
ZIEL = Adresse("Lindenstraße", "12", "80333", "München")

NOMINATIM_TREFFER = [
    {
        "lat": "48.1",
        "lon": "11.5",
        "address": {
            "road": "Lindenstraße",
            "house_number": "12",
            "postcode": "80333",
            "city": "München",
        },
    }
]


def _nominatim(transport: httpx.MockTransport) -> Nominatim:
    n = Nominatim(
        url="https://nominatim.test/search",
        user_agent="Thanato-Test/1.0 (test@example.org)",
        client=httpx.Client(transport=transport),
    )
    n._MINDESTABSTAND_S = 0  # Tests sollen nicht warten
    return n


def _dienst(transport: httpx.MockTransport) -> OrsEntfernungsdienst:
    return OrsEntfernungsdienst(
        api_key="geheim", geocoder=_nominatim(transport), client=httpx.Client(transport=transport)
    )


def test_ors_berechnet_gerundete_kilometer() -> None:
    anfragen: list[httpx.Request] = []

    def antwort(request: httpx.Request) -> httpx.Response:
        anfragen.append(request)
        if request.url.host == "nominatim.test":
            return httpx.Response(200, json=NOMINATIM_TREFFER)
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 12_600.0}}]})

    dienst = _dienst(httpx.MockTransport(antwort))
    assert dienst.fahrstrecke_km(PRAXIS, ZIEL) == 13
    assert anfragen[0].headers["User-Agent"].startswith("Thanato-Test")
    assert anfragen[-1].url.host == "api.heigit.org"
    assert anfragen[-1].headers["Authorization"] == "geheim"

    # Geocoding wird zwischengespeichert: zweite Berechnung nur noch Routing
    dienst.fahrstrecke_km(PRAXIS, ZIEL)
    assert len(anfragen) == 4


def test_unbekannte_adresse() -> None:
    dienst = _dienst(httpx.MockTransport(lambda r: httpx.Response(200, json=[])))
    with pytest.raises(EntfernungNichtErmittelbar, match="nicht gefunden"):
        dienst.fahrstrecke_km(PRAXIS, ZIEL)


def test_dienst_nicht_erreichbar() -> None:
    dienst = _dienst(httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(EntfernungNichtErmittelbar, match="nicht erreichbar"):
        dienst.fahrstrecke_km(PRAXIS, ZIEL)


def test_fake_ist_deterministisch() -> None:
    fake = FakeEntfernungsdienst()
    assert fake.fahrstrecke_km(PRAXIS, ZIEL) == fake.fahrstrecke_km(PRAXIS, ZIEL)
    assert 1 <= fake.fahrstrecke_km(PRAXIS, ZIEL) <= 40
    assert fake.fahrstrecke_km(PRAXIS, PRAXIS) == 0
