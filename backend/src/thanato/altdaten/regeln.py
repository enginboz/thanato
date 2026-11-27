"""Regeln für die Übernahme aus der Altanwendung (docs/umstieg.md) – reine Funktionen, ohne
Datenbank, damit sie sich einzeln testen lassen."""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from thanato.domain.anschrift import rechnungsnummer


def bereinigt(text: str | None) -> str | None:
    """Überzählige Leerzeichen entfernen; leere Angaben werden zu None."""
    if text is None:
        return None
    sauber = " ".join(text.split())
    return sauber or None


# --- Organisationen ------------------------------------------------------------------------

_BEHOERDENBEGRIFFE = (
    "amt", "bezirk", "gemeinde", "stadt", "markt", "landkreis", "polizei", "kripo", "kriminal",
    "inspektion", "gericht", "heim", "klinik", "krankenhaus", "z.hd", "z. hd",
)  # fmt: skip


@dataclass(frozen=True)
class Betreuung:
    vorname: str | None
    nachname: str


def als_betreuung(name: str) -> Betreuung | None:
    """Erkennt Betreuer/innen in der alten Behördentabelle: „Nachname, Vorname“ oder ein Name mit
    „Betreuung“ – außer er enthält einen Behördenbegriff („Bezirk Musterland, z.Hd. …“)."""
    sauber = bereinigt(name) or ""
    klein = sauber.lower()
    if any(begriff in klein for begriff in _BEHOERDENBEGRIFFE):
        return None
    if "betreuung" in klein:
        return Betreuung(None, sauber)
    if sauber.count(",") == 1:
        nachname, vorname = (teil.strip() for teil in sauber.split(","))
        if nachname and vorname:
            return Betreuung(vorname, nachname)
    return None


class InstitutModus(StrEnum):
    """Spiegelt thanato.domain.empfaenger.InstitutRechnungen (Werte identisch)."""

    DIREKT = "direkt"
    WEITERLEITUNG = "weiterleitung"
    AN_ANGEHOERIGE = "an_angehoerige"


def institut_modus(anschreibbar: bool | None, modus_alt: str | None) -> InstitutModus:
    """Alt: „anschreibbar“ = nimmt Rechnungen an, der Modus bestimmt die Anschrift."""
    if anschreibbar is False:
        return InstitutModus.AN_ANGEHOERIGE
    if modus_alt in ("INSTITUT_WEITERLEITUNG", "ANGEHOERIGE"):
        # „Anschrift Angehörige, Zustellung Institut“ kennt Thanato nicht; der Vermerk kommt dem
        # am nächsten
        return InstitutModus.WEITERLEITUNG
    return InstitutModus.DIREKT


def anrede(geschlecht_alt: str | None) -> str | None:
    return {"WEIBLICH": "frau", "MAENNLICH": "herr"}.get(geschlecht_alt or "")


def geschlecht(geschlecht_alt: str | None) -> str:
    return {"WEIBLICH": "weiblich", "MAENNLICH": "maennlich", "DIVERS": "divers"}.get(
        geschlecht_alt or "", "unbekannt"
    )


# --- Verlauf -------------------------------------------------------------------------------

_ZAHLUNG = re.compile(r"Zahlungseingang quittiert:.*? am (\d{2})\.(\d{2})\.(\d{4})")


def zahlungsdatum(verlauf: list[str]) -> date | None:
    """Letztes im Verlauf quittiertes Zahlungsdatum („… am 18.11.2026 von …“)."""
    treffer = [m for text in verlauf if (m := _ZAHLUNG.search(text))]
    if not treffer:
        return None
    tag, monat, jahr = treffer[-1].groups()
    return date(int(jahr), int(monat), int(tag))


class Weg(StrEnum):
    EMAIL = "email"
    POST = "post"


def versandweg(verlauf: list[str], version: int) -> Weg:
    """Wie ging die Version hinaus? „Rechnung Version 2 verschickt an …“ = E-Mail,
    „Rechnung v2 für Postversand …“ = Brief; sonst nach allgemeinen Hinweisen im Verlauf."""
    for text in verlauf:
        if text.startswith(f"Rechnung v{version} für Post"):
            return Weg.POST
        if text.startswith(f"Rechnung Version {version} verschickt"):
            return Weg.EMAIL
    if any(re.search(r"postalisch|per post|postversand", t, re.IGNORECASE) for t in verlauf):
        return Weg.POST
    return Weg.EMAIL


# --- Rechnungen ----------------------------------------------------------------------------


@dataclass(frozen=True)
class AlteRechnung:
    id: int
    version: int
    art: str  # ERSTRECHNUNG | MAHNUNG | STORNO
    status: str  # CREATED | SENT | CANCELED | PAID
    versendet: bool


class Ziel(StrEnum):
    BEZAHLT = "bezahlt"
    OFFEN = "offen"  # versendet, Zahlung steht aus
    STORNIERT = "storniert"


@dataclass(frozen=True)
class Uebernahme:
    rechnung_id: int
    nummer: str
    ziel: Ziel


@dataclass
class Rechnungsplan:
    """Was aus den Rechnungen eines Auftrags wird."""

    gueltig: Uebernahme | None = None
    storniert: list[Uebernahme] = field(default_factory=list)
    mahnungen: list[int] = field(default_factory=list)  # alte „Mahnung“-Rechnungen → Mahnschreiben
    verworfen: list[int] = field(default_factory=list)  # nie versendet → nicht übernommen


def rechnungsplan(auftragsnummer: int, rechnungen: list[AlteRechnung]) -> Rechnungsplan:
    """Genau eine gültige Rechnung je Auftrag mit der gedruckten Nummer LS-xxxx: die bezahlte, sonst
    die letzte nicht stornierte. Bezahlte „Mahnungen“ der Altanwendung ersetzten die Rechnung nur
    formal – gültig ist dann die letzte Erstrechnung, die Mahnung wird ein Mahnschreiben.
    Andere Versionen: versendet → storniert (LS-xxxx-<Version>), nie versendet → verworfen."""
    plan = Rechnungsplan()
    erst = sorted((r for r in rechnungen if r.art == "ERSTRECHNUNG"), key=lambda r: r.version)
    mahn = [r for r in rechnungen if r.art == "MAHNUNG"]
    plan.mahnungen = [r.id for r in sorted(mahn, key=lambda r: r.version)]
    plan.verworfen = [r.id for r in rechnungen if r.art not in ("ERSTRECHNUNG", "MAHNUNG")]

    bezahlt = [r for r in erst if r.status == "PAID"]
    gueltig: AlteRechnung | None
    if bezahlt:
        gueltig, ziel = bezahlt[-1], Ziel.BEZAHLT
    elif any(r.status == "PAID" for r in mahn) and erst:
        gueltig, ziel = erst[-1], Ziel.BEZAHLT
    else:
        offen = [r for r in erst if r.status in ("SENT", "CREATED")]
        gueltig, ziel = (offen[-1], Ziel.OFFEN) if offen else (None, Ziel.OFFEN)
        if gueltig is not None and not gueltig.versendet:
            plan.verworfen.append(gueltig.id)  # nie versendet = nie ausgestellt
            gueltig = None

    basis = rechnungsnummer(auftragsnummer, 1)
    if gueltig is not None:
        plan.gueltig = Uebernahme(gueltig.id, basis, ziel)
    for r in erst:
        if r is gueltig or r.id in plan.verworfen:
            continue
        if r.versendet:
            plan.storniert.append(Uebernahme(r.id, f"{basis}-{r.version}", Ziel.STORNIERT))
        else:
            plan.verworfen.append(r.id)
    return plan


# --- Auftragsstatus ------------------------------------------------------------------------


@dataclass(frozen=True)
class Auftragsziel:
    status: str  # AuftragStatus-Wert
    mahnpause: bool
    wiedervorlage: date | None


def auftragsziel(
    status_alt: str,
    gueltig: Ziel | None,
    wartet_bis: date | None,
    empfaenger_ist_stelle: bool,
) -> Auftragsziel:
    """Status in Thanato. „Wartend“ (WAIT) wird zur Wiedervorlage; ist die Rechnung dabei schon
    versendet, ruht das Mahnen. Rechnungen an Behörden/Betreuungen bekommen ebenfalls die
    Mahnpause – gemahnt werden sie ohnehin nicht, die Pause macht die Absicht sichtbar."""
    wiedervorlage = wartet_bis if status_alt == "WAIT" else None
    if gueltig == Ziel.BEZAHLT:
        return Auftragsziel("bezahlt", False, None)
    if gueltig == Ziel.OFFEN:
        pause = status_alt == "WAIT" or empfaenger_ist_stelle
        return Auftragsziel("versendet", pause, wiedervorlage)
    return Auftragsziel("erfasst", False, wiedervorlage)


def betrag(wert: Decimal | float | str) -> Decimal:
    return Decimal(str(wert)).quantize(Decimal("0.01"))
