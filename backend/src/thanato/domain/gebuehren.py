"""Gebührenberechnung für die ärztliche Leichenschau.

Die Beträge stehen als versionierte Gebührenordnung in Daten, nicht im Code. Ändert sich die GOÄ,
kommt eine neue Version mit eigenem Gültigkeitsdatum hinzu; bestehende Rechnungen bleiben
unverändert, weil ihre Positionen gespeichert sind.

Zeitfenster sind halboffene Intervalle [Beginn, Ende): 20:00 gehört zu „20–22 Uhr“, 22:00 zu
„22–6 Uhr“, 8:00 ist wieder Tageszeit. Siehe docs/adr/0005-gebuehrenberechnung.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.geld import formatiere_euro, runde


@dataclass(frozen=True)
class Position:
    kurz: str
    beschreibung: str
    betrag: Decimal


@dataclass(frozen=True)
class Leistungsfall:
    """Alles, was die Höhe der Rechnung bestimmt."""

    datum: date
    uhrzeit: time
    fahrstrecke_km: int
    besondere_umstaende: bool
    ist_feiertag: bool


@dataclass(frozen=True)
class Wegegeldstufe:
    unter_km: int | None  # None = bis zur Grenze der Reiseentschädigung
    bezeichnung: str
    tags: Decimal
    nachts: Decimal


@dataclass(frozen=True)
class Gebuehrenordnung:
    kennung: str
    gueltig_ab: date
    leichenschau: Position
    auslagen: Position
    zuschlag_f: Position
    zuschlag_g: Position
    zuschlag_h: Position
    besondere_umstaende: Position
    wegegeld: Sequence[Wegegeldstufe]
    reiseentschaedigung_ab_km: int
    km_satz: Decimal
    abwesenheitsgeld: Decimal


GOAE_2020 = Gebuehrenordnung(
    kennung="GOÄ 2020",
    gueltig_ab=date(2020, 1, 1),
    leichenschau=Position(
        "GOÄ-Nr. 101",
        "Untersuchung eines/r Toten einschließlich Feststellung des Todes / "
        "Ausstellung eines Leichenschauscheines",
        Decimal("165.77"),
    ),
    auslagen=Position("Auslagen", "Formular Todesbescheinigung + Materialien", Decimal("3.50")),
    zuschlag_f=Position("Zuschlag F", "Leistungszeit 20-22 Uhr oder 6-8 Uhr", Decimal("15.15")),
    zuschlag_g=Position("Zuschlag G", "Leistungszeit 22-6 Uhr", Decimal("26.23")),
    zuschlag_h=Position(
        "Zuschlag H", "Leistung an Samstagen, Sonntagen oder Feiertagen", Decimal("19.82")
    ),
    besondere_umstaende=Position(
        "GOÄ-Nr. 102", "Zuschlag bei besonderen Todesumständen", Decimal("27.63")
    ),
    wegegeld=(
        Wegegeldstufe(2, "< 2 km", Decimal("3.58"), Decimal("7.16")),
        Wegegeldstufe(5, "2 - 5 km", Decimal("6.65"), Decimal("10.23")),
        Wegegeldstufe(10, "5 - 10 km", Decimal("10.23"), Decimal("15.34")),
        Wegegeldstufe(None, "10 - 25 km", Decimal("15.34"), Decimal("25.56")),
    ),
    reiseentschaedigung_ab_km=26,
    km_satz=Decimal("0.26"),
    abwesenheitsgeld=Decimal("51.13"),
)

GEBUEHRENORDNUNGEN: Sequence[Gebuehrenordnung] = (GOAE_2020,)


def gebuehrenordnung_fuer(datum: date) -> Gebuehrenordnung:
    """Die am Leistungstag gültige Gebührenordnung."""
    gueltige = [g for g in GEBUEHRENORDNUNGEN if g.gueltig_ab <= datum]
    if not gueltige:
        raise FachlicherFehler(f"Für den {datum:%d.%m.%Y} ist keine Gebührenordnung hinterlegt.")
    return max(gueltige, key=lambda g: g.gueltig_ab)


def _zwischen(t: time, beginn: time, ende: time) -> bool:
    return beginn <= t < ende


def ist_nachts(t: time) -> bool:
    """Nachtzeit für das Wegegeld: 20 bis 8 Uhr."""
    return not _zwischen(t, time(8), time(20))


def _zeitzuschlag(ordnung: Gebuehrenordnung, t: time) -> Position | None:
    if _zwischen(t, time(20), time(22)) or _zwischen(t, time(6), time(8)):
        return ordnung.zuschlag_f
    if t >= time(22) or t < time(6):
        return ordnung.zuschlag_g
    return None


def _fahrtkosten(ordnung: Gebuehrenordnung, km: int, t: time) -> Position:
    if km < 0:
        raise FachlicherFehler("Die Fahrstrecke kann nicht negativ sein.")
    if km >= ordnung.reiseentschaedigung_ab_km:
        betrag = runde(2 * km * ordnung.km_satz + ordnung.abwesenheitsgeld)
        text = (
            f"> 25 km ({km} km): Kilometererstattung ({formatiere_euro(ordnung.km_satz)} €/km, "
            f"Hin- und Rückweg) + Abwesenheitsgebühr < 8 Std. "
            f"({formatiere_euro(ordnung.abwesenheitsgeld)} €)"
        )
        return Position("Reiseentschädigung", text, betrag)

    nachts = ist_nachts(t)
    for stufe in ordnung.wegegeld:
        if stufe.unter_km is None or km < stufe.unter_km:
            tageszeit = "nachts" if nachts else "tags"
            betrag = stufe.nachts if nachts else stufe.tags
            return Position("Wegegeld", f"{stufe.bezeichnung} ({tageszeit})", betrag)
    raise AssertionError("Die letzte Wegegeldstufe muss offen sein")  # pragma: no cover


def berechne_positionen(
    fall: Leistungsfall,
    ordnung: Gebuehrenordnung,
    fahrtkosten_abweichend: Decimal | None = None,
) -> list[Position]:
    """Alle Rechnungspositionen für einen Leistungsfall.

    `fahrtkosten_abweichend` ersetzt den Betrag für Wegegeld/Reiseentschädigung, z. B. wenn mehrere
    Leichenschauen im selben Haushalt stattfanden und die Fahrtkosten aufgeteilt werden.
    """
    positionen = [ordnung.leichenschau, ordnung.auslagen]

    if (zuschlag := _zeitzuschlag(ordnung, fall.uhrzeit)) is not None:
        positionen.append(zuschlag)
    if fall.datum.weekday() >= 5 or fall.ist_feiertag:
        positionen.append(ordnung.zuschlag_h)

    fahrt = _fahrtkosten(ordnung, fall.fahrstrecke_km, fall.uhrzeit)
    if fahrtkosten_abweichend is not None:
        if fahrtkosten_abweichend < 0:
            raise FachlicherFehler("Abweichende Fahrtkosten können nicht negativ sein.")
        fahrt = Position(
            fahrt.kurz, f"{fahrt.beschreibung} (anteilig berechnet)", runde(fahrtkosten_abweichend)
        )
    positionen.append(fahrt)

    if fall.besondere_umstaende:
        positionen.append(ordnung.besondere_umstaende)
    return positionen


def summe(positionen: Sequence[Position]) -> Decimal:
    return runde(sum((p.betrag for p in positionen), Decimal("0")))
