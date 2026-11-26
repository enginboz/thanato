"""Baut die Geodienste aus der Konfiguration – einmal pro Prozess."""

import logging
from dataclasses import dataclass
from functools import lru_cache

from thanato.config import get_settings
from thanato.integrationen.adresspruefung import (
    Adresspruefer,
    FakeAdresspruefer,
    GeocoderAdresspruefer,
)
from thanato.integrationen.entfernung import (
    Entfernungsdienst,
    FakeEntfernungsdienst,
    OrsEntfernungsdienst,
)
from thanato.integrationen.nominatim import Nominatim

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Geodienste:
    entfernung: Entfernungsdienst | None
    adresspruefung: Adresspruefer | None


@lru_cache
def geodienste() -> Geodienste:
    s = get_settings()
    nominatim = (
        Nominatim(url=s.nominatim_url, user_agent=s.nominatim_user_agent)
        if s.nominatim_user_agent
        else None
    )

    entfernung: Entfernungsdienst | None = None
    if s.entfernung == "fake":
        logger.warning("Entfernungsberechnung läuft mit Fake-Werten (nur für Demo/Tests)")
        entfernung = FakeEntfernungsdienst()
    elif s.entfernung == "ors" and s.ors_api_key and nominatim:
        entfernung = OrsEntfernungsdienst(
            api_key=s.ors_api_key.get_secret_value(), geocoder=nominatim
        )

    pruefung: Adresspruefer | None = None
    if s.adresspruefung_wirksam == "fake":
        pruefung = FakeAdresspruefer()
    elif s.adresspruefung_wirksam == "nominatim" and nominatim:
        pruefung = GeocoderAdresspruefer(nominatim)

    return Geodienste(entfernung, pruefung)
