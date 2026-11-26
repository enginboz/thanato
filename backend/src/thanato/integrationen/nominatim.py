"""Gemeinsamer Zugang zu Nominatim (OpenStreetMap) für Adressprüfung und Entfernung.

Ein Objekt pro Prozess: So gilt das Tempolimit der Nutzungsrichtlinie (höchstens eine Anfrage pro
Sekunde) für alle Aufrufer zusammen, und Treffer werden zwischengespeichert.
"""

import threading
import time
from typing import Any, Protocol

import httpx

from thanato.domain.adresspruefung import Treffer
from thanato.domain.anschrift import Adresse


class GeocodingNichtErreichbar(Exception):
    pass


class Geocoder(Protocol):
    def suche(self, adresse: Adresse) -> Treffer | None: ...


class Nominatim:
    _MINDESTABSTAND_S = 1.0

    def __init__(self, *, url: str, user_agent: str, client: httpx.Client | None = None) -> None:
        self._url = url
        self._client = client or httpx.Client(timeout=10.0)
        self._client.headers["User-Agent"] = user_agent
        self._cache: dict[Adresse, Treffer | None] = {}
        self._sperre = threading.Lock()
        self._letzte_anfrage = 0.0

    def suche(self, adresse: Adresse) -> Treffer | None:
        if adresse in self._cache:
            return self._cache[adresse]
        with self._sperre:
            warten = self._letzte_anfrage + self._MINDESTABSTAND_S - time.monotonic()
            if warten > 0:
                time.sleep(warten)
            try:
                antwort = self._client.get(
                    self._url,
                    params={
                        # Freitext findet auch bei Tippfehlern in PLZ oder Ort den richtigen
                        # Treffer – die Abweichung meldet anschließend die Prüfung.
                        "q": f"{adresse.strasse} {adresse.hausnummer}, {adresse.plz} {adresse.ort}",
                        "countrycodes": "de",
                        "addressdetails": 1,
                        "format": "jsonv2",
                        "limit": 1,
                    },
                )
                antwort.raise_for_status()
                daten: list[dict[str, Any]] = antwort.json()
            except (httpx.HTTPError, ValueError) as e:
                raise GeocodingNichtErreichbar from e
            finally:
                self._letzte_anfrage = time.monotonic()
        treffer = _treffer(daten[0]) if daten else None
        self._cache[adresse] = treffer
        return treffer


def _treffer(eintrag: dict[str, Any]) -> Treffer:
    teile: dict[str, str] = eintrag.get("address") or {}

    def erstes(*schluessel: str) -> str | None:
        return next((teile[s] for s in schluessel if teile.get(s)), None)

    return Treffer(
        lon=float(eintrag["lon"]),
        lat=float(eintrag["lat"]),
        strasse=erstes("road", "pedestrian", "footway", "path", "square"),
        hausnummer=erstes("house_number"),
        plz=erstes("postcode"),
        ort=erstes("city", "town", "village", "municipality", "hamlet"),
    )
