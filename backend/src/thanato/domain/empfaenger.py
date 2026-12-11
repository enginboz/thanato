"""Wer bekommt die Rechnung?

Standard ist „automatisch“ nach der Regel der Praxis:
  1. das zugeordnete Bestattungsinstitut, sofern es Rechnungen annimmt
  2. sonst die erste Angehörige mit E-Mail-Adresse
  3. sonst die erste Angehörige mit Postanschrift
  4. sonst noch offen
Von Hand kann jederzeit ein bestimmter Empfänger gewählt werden – bei unbekannten Erben auch der
Nachlass, zugestellt über das Nachlassgericht (domain/nachlass.py). Festgelegt wird der automatische
Empfänger erst beim Erstellen der Rechnung (dort als Schnappschuss gespeichert).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class EmpfaengerArt(StrEnum):
    AUTOMATISCH = "automatisch"
    BESTATTUNGSINSTITUT = "bestattungsinstitut"
    ANGEHOERIGER = "angehoeriger"
    BEHOERDE = "behoerde"
    NACHLASS = "nachlass"  # Erben unbekannt: an den Nachlass über das Nachlassgericht


class InstitutRechnungen(StrEnum):
    """Ob und wie ein Bestattungsinstitut Rechnungen annimmt."""

    DIREKT = "direkt"
    WEITERLEITUNG = "weiterleitung"  # Vermerk „Zur Weiterleitung an die Angehörigen“
    AN_ANGEHOERIGE = "an_angehoerige"  # Institut nimmt keine Rechnungen an

    @property
    def nimmt_an(self) -> bool:
        return self != InstitutRechnungen.AN_ANGEHOERIGE


@dataclass(frozen=True)
class Kontakt:
    """Was die Regel über eine Angehörige wissen muss."""

    hat_email: bool
    hat_adresse: bool


@dataclass(frozen=True)
class AutomatischeWahl:
    art: EmpfaengerArt  # BESTATTUNGSINSTITUT oder ANGEHOERIGER
    index: int | None = None  # Position der Angehörigen


def automatische_wahl(
    institut: InstitutRechnungen | None, angehoerige: Sequence[Kontakt]
) -> AutomatischeWahl | None:
    if institut is not None and institut.nimmt_an:
        return AutomatischeWahl(EmpfaengerArt.BESTATTUNGSINSTITUT)
    for i, kontakt in enumerate(angehoerige):
        if kontakt.hat_email:
            return AutomatischeWahl(EmpfaengerArt.ANGEHOERIGER, i)
    for i, kontakt in enumerate(angehoerige):
        if kontakt.hat_adresse:
            return AutomatischeWahl(EmpfaengerArt.ANGEHOERIGER, i)
    return None
