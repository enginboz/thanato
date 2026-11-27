"""Anschriften und Bezeichnungen, wie sie auf der Rechnung erscheinen."""

from dataclasses import dataclass
from enum import StrEnum


class Geschlecht(StrEnum):
    MAENNLICH = "maennlich"
    WEIBLICH = "weiblich"
    DIVERS = "divers"
    UNBEKANNT = "unbekannt"


@dataclass(frozen=True)
class Adresse:
    strasse: str
    hausnummer: str
    plz: str
    ort: str

    def zeilen(self) -> list[str]:
        return [f"{self.strasse} {self.hausnummer}", f"{self.plz} {self.ort}"]

    def einzeilig(self) -> str:
        return ", ".join(self.zeilen())


def adresse_oder_none(
    strasse: str | None, hausnummer: str | None, plz: str | None, ort: str | None
) -> Adresse | None:
    if strasse and hausnummer and plz and ort:
        return Adresse(strasse, hausnummer, plz, ort)
    return None


def voller_name(vorname: str | None, nachname: str) -> str:
    return f"{vorname} {nachname}" if vorname else nachname


def anschrift_person(
    vorname: str | None, nachname: str, adresse: Adresse | None, email: str | None
) -> list[str]:
    zeilen = [voller_name(vorname, nachname)]
    if adresse:
        return zeilen + adresse.zeilen()
    if email:
        return [*zeilen, email]
    return [*zeilen, "Adresse unbekannt"]


VERMERK_WEITERLEITUNG = "Zur Weiterleitung an die Angehörigen"
"""Standardvermerk über der Anschrift; je Institut abweichend einstellbar (z. B. „Zur
Verrechnung mit den Angehörigen“)."""


def anschrift_organisation(
    name: str, adresse: Adresse | None, email: str | None, vermerk: str | None = None
) -> list[str]:
    zeilen = [vermerk] if vermerk else []
    zeilen.append(name)
    if adresse:
        return zeilen + adresse.zeilen()
    if email:
        return [*zeilen, email]
    return [*zeilen, "Adresse unbekannt"]


def bezeichnung_verstorbene(geschlecht: Geschlecht) -> str:
    return {
        Geschlecht.MAENNLICH: "Verstorbener",
        Geschlecht.WEIBLICH: "Verstorbene",
    }.get(geschlecht, "Verstorbene Person")


def rechnungsnummer(auftragsnummer: int, version: int) -> str:
    """LS-0042 für die erste Rechnung, LS-0042-2 für eine Neuausstellung nach Storno."""
    basis = f"LS-{auftragsnummer:04d}"
    return basis if version == 1 else f"{basis}-{version}"
