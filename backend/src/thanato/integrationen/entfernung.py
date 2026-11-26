"""Fahrstrecke zwischen Praxis und Einsatzort (Port + Adapter, ADR 0001)."""

import hashlib
import logging
from typing import Protocol

import httpx

from thanato.domain.anschrift import Adresse
from thanato.integrationen.nominatim import Geocoder, GeocodingNichtErreichbar

logger = logging.getLogger(__name__)


class EntfernungNichtErmittelbar(Exception):
    pass


class Entfernungsdienst(Protocol):
    def fahrstrecke_km(self, start: Adresse, ziel: Adresse) -> int: ...


class FakeEntfernungsdienst:
    """Deterministische Pseudo-Entfernung für Tests und die öffentliche Demo.

    Darf nie produktiv laufen: Die Werte haben nichts mit der Wirklichkeit zu tun.
    """

    def fahrstrecke_km(self, start: Adresse, ziel: Adresse) -> int:
        if start == ziel:
            return 0
        schluessel = f"{start.einzeilig()}|{ziel.einzeilig()}".lower().encode()
        return int(hashlib.sha256(schluessel).hexdigest(), 16) % 40 + 1


class OrsEntfernungsdienst:
    """Koordinaten über den Geocoder (Nominatim), kürzeste Fahrstrecke über openrouteservice."""

    # api.openrouteservice.org wurde am 24.11.2026 abgeschaltet; der Schlüssel gilt weiter.
    ORS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-car"

    def __init__(
        self, *, api_key: str, geocoder: Geocoder, client: httpx.Client | None = None
    ) -> None:
        self._api_key = api_key
        self._geocoder = geocoder
        self._client = client or httpx.Client(timeout=10.0)

    def _koordinaten(self, adresse: Adresse) -> tuple[float, float]:
        try:
            treffer = self._geocoder.suche(adresse)
        except GeocodingNichtErreichbar as e:
            raise EntfernungNichtErmittelbar("Der Geocoding-Dienst ist nicht erreichbar.") from e
        if treffer is None:
            raise EntfernungNichtErmittelbar(f"Adresse nicht gefunden: {adresse.einzeilig()}")
        return treffer.lon, treffer.lat

    def fahrstrecke_km(self, start: Adresse, ziel: Adresse) -> int:
        von, nach = self._koordinaten(start), self._koordinaten(ziel)
        try:
            antwort = self._client.post(
                self.ORS_URL,
                headers={"Authorization": self._api_key},
                json={"coordinates": [von, nach], "preference": "shortest"},
            )
            antwort.raise_for_status()
            meter = float(antwort.json()["routes"][0]["summary"]["distance"])
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise EntfernungNichtErmittelbar("Die Route konnte nicht berechnet werden.") from e
        km = round(meter / 1000)
        logger.info("Fahrstrecke berechnet: %s km", km)  # Adressen bewusst nicht loggen
        return km
