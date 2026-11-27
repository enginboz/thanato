"""Zuordnung eines Zahlungseingangs zu Rechnungen.

Eine Zahlung begleicht eine oder mehrere Rechnungen vollständig (Teilzahlungen sind bisher nicht
vorgesehen). Weicht der Betrag von der Summe der Rechnungen ab, muss das ausdrücklich bestätigt
werden – die Rechnungen gelten dann trotzdem als bezahlt, die Differenz wird festgehalten.
"""

from dataclasses import dataclass
from decimal import Decimal

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.geld import formatiere_euro


@dataclass(frozen=True)
class Zuordnung:
    summe: Decimal
    differenz: Decimal  # Betrag − Summe der Rechnungen; positiv = zu viel gezahlt


def zuordnen(betrag: Decimal, rechnungssummen: list[Decimal], bestaetigt: bool) -> Zuordnung:
    if not rechnungssummen:
        raise FachlicherFehler("Bitte mindestens eine Rechnung auswählen.")
    if betrag <= 0:
        raise FachlicherFehler("Der Betrag muss größer als 0 sein.")
    summe = sum(rechnungssummen, Decimal("0"))
    differenz = betrag - summe
    if differenz and not bestaetigt:
        richtung = "mehr" if differenz > 0 else "weniger"
        raise FachlicherFehler(
            f"Der Betrag ist {formatiere_euro(abs(differenz))} € {richtung} als die Summe der "
            f"Rechnungen ({formatiere_euro(summe)} €). Bitte die Abweichung bestätigen."
        )
    return Zuordnung(summe, differenz)
