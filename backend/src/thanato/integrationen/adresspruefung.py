"""Adressprüfung (Port + Adapter, ADR 0001). Warnt nur, sperrt nie."""

import logging
from typing import Protocol

from thanato.domain.adresspruefung import Pruefergebnis, PruefStatus, vergleiche
from thanato.domain.anschrift import Adresse
from thanato.integrationen.nominatim import Geocoder, GeocodingNichtErreichbar

logger = logging.getLogger(__name__)


class Adresspruefer(Protocol):
    def pruefe(self, adresse: Adresse) -> Pruefergebnis: ...


class GeocoderAdresspruefer:
    def __init__(self, geocoder: Geocoder) -> None:
        self._geocoder = geocoder

    def pruefe(self, adresse: Adresse) -> Pruefergebnis:
        try:
            treffer = self._geocoder.suche(adresse)
        except GeocodingNichtErreichbar:
            logger.warning("Adressprüfung: Geocoding-Dienst nicht erreichbar")
            return Pruefergebnis(
                PruefStatus.NICHT_ERREICHBAR, ["Adressdienst nicht erreichbar – nicht geprüft."]
            )
        if treffer is None:
            return Pruefergebnis(PruefStatus.NICHT_GEFUNDEN, ["Adresse wurde nicht gefunden."])
        return vergleiche(adresse, treffer)


class FakeAdresspruefer:
    """Für Tests und Demo: Adressen mit „Unbekannt“ in der Straße gelten als nicht gefunden,
    alle anderen als gefunden."""

    def pruefe(self, adresse: Adresse) -> Pruefergebnis:
        if "unbekannt" in adresse.strasse.lower():
            return Pruefergebnis(PruefStatus.NICHT_GEFUNDEN, ["Adresse wurde nicht gefunden."])
        return Pruefergebnis(PruefStatus.GEFUNDEN)
