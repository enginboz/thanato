"""Vergleich einer eingegebenen Adresse mit dem Treffer eines Geocoding-Dienstes.

Die Prüfung warnt nur, sie sperrt nichts: OpenStreetMap kennt nicht jede Hausnummer (Neubauten,
ländliche Gegenden). Abweichungen werden benannt und als Vorschlag angeboten.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum

from thanato.domain.anschrift import Adresse


class PruefStatus(StrEnum):
    GEFUNDEN = "gefunden"
    ABWEICHUNG = "abweichung"
    NICHT_GEFUNDEN = "nicht_gefunden"
    NICHT_ERREICHBAR = "nicht_erreichbar"
    NICHT_EINGERICHTET = "nicht_eingerichtet"


@dataclass(frozen=True)
class Treffer:
    """Was der Geocoding-Dienst zu einer Adresse gefunden hat. Teile können fehlen."""

    lon: float
    lat: float
    strasse: str | None
    hausnummer: str | None
    plz: str | None
    ort: str | None


@dataclass(frozen=True)
class Pruefergebnis:
    status: PruefStatus
    hinweise: list[str] = field(default_factory=list)
    vorschlag: Adresse | None = None


def _norm_strasse(s: str) -> str:
    s = " ".join(s.lower().split()).replace("ß", "ss")
    return re.sub(r"(strasse|str\.?)$", "str", s).replace("-", " ")


def _norm(s: str) -> str:
    return "".join(s.lower().split()).replace("ß", "ss")


def vergleiche(eingabe: Adresse, treffer: Treffer) -> Pruefergebnis:
    hinweise: list[str] = []
    paare = [
        ("Straße", eingabe.strasse, treffer.strasse, _norm_strasse),
        ("Hausnummer", eingabe.hausnummer, treffer.hausnummer, _norm),
        ("PLZ", eingabe.plz, treffer.plz, _norm),
        ("Ort", eingabe.ort, treffer.ort, _norm),
    ]
    for name, eingegeben, gefunden, norm in paare:
        if gefunden is None:
            if name == "Hausnummer":
                hinweise.append("Hausnummer ist dem Kartendienst nicht bekannt.")
            continue
        if norm(eingegeben) != norm(gefunden):
            hinweise.append(f"{name} weicht ab (gefunden: {gefunden}).")

    if not hinweise:
        return Pruefergebnis(PruefStatus.GEFUNDEN)
    vorschlag = Adresse(
        strasse=treffer.strasse or eingabe.strasse,
        hausnummer=treffer.hausnummer or eingabe.hausnummer,
        plz=treffer.plz or eingabe.plz,
        ort=treffer.ort or eingabe.ort,
    )
    return Pruefergebnis(
        PruefStatus.ABWEICHUNG, hinweise, vorschlag if vorschlag != eingabe else None
    )
