"""Mahnwesen: Wann ist welche Mahnstufe fällig?

Zwei Stufen, beide kostenlos (keine Mahngebühren, keine Zinsen):

  Rechnung ── Zahlungsziel (30 Tage ab Zugang) ── +10 Tage ──▶ 1. Zahlungserinnerung (Frist 14 Tage)
                                         Frist abgelaufen ──▶ 2. Mahnung (Frist 14 Tage)
                                         Frist abgelaufen ──▶ ausgeschöpft: von Hand entscheiden

Fristen laufen ab Zugang des Schreibens – bei Briefen also nach der Postlaufzeit. Der Abstand
nach dem Zahlungsziel und die Frist sind Praxiseinstellungen. Automatisch gemahnt werden nur
Angehörige; Institute und Behörden erscheinen nur als überfällig.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import IntEnum

from thanato.domain.zahlungsziel import POSTLAUFZEIT_TAGE, Zustellweg


class Mahnstufe(IntEnum):
    ZAHLUNGSERINNERUNG = 1
    MAHNUNG = 2

    @property
    def bezeichnung(self) -> str:
        return "Zahlungserinnerung" if self == Mahnstufe.ZAHLUNGSERINNERUNG else "Mahnung"


LETZTE_STUFE = Mahnstufe.MAHNUNG


@dataclass(frozen=True)
class GesendeteMahnung:
    stufe: Mahnstufe
    frist: date


@dataclass(frozen=True)
class Mahnstand:
    stufe: int  # 0 = noch nicht gemahnt, sonst höchste versendete Mahnstufe
    naechste: Mahnstufe | None  # None: alle Stufen versendet
    naechste_ab: date | None  # ab wann die nächste Stufe fällig ist
    ausgeschoepft_ab: date | None  # nach der letzten Stufe: ab wann von Hand zu entscheiden
    heute: date

    @property
    def faellig(self) -> bool:
        return self.naechste_ab is not None and self.heute >= self.naechste_ab

    @property
    def ausgeschoepft(self) -> bool:
        return self.ausgeschoepft_ab is not None and self.heute >= self.ausgeschoepft_ab


def mahnstand(
    zahlungsziel: date,
    gesendet: list[GesendeteMahnung],
    erinnerung_nach_tagen: int,
    heute: date,
) -> Mahnstand:
    """`zahlungsziel`: letzter Tag vor Verzug (siehe `zahlungsziel.zahlungsstand`)."""
    if not gesendet:
        return Mahnstand(
            0,
            Mahnstufe.ZAHLUNGSERINNERUNG,
            zahlungsziel + timedelta(days=erinnerung_nach_tagen),
            None,
            heute,
        )
    letzte = max(gesendet, key=lambda m: m.stufe)
    nach_frist = letzte.frist + timedelta(days=1)
    if letzte.stufe >= LETZTE_STUFE:
        return Mahnstand(int(letzte.stufe), None, None, nach_frist, heute)
    return Mahnstand(int(letzte.stufe), Mahnstufe(letzte.stufe + 1), nach_frist, None, heute)


def frist(versandtag: date, weg: Zustellweg, frist_tage: int) -> date:
    """Zahlungsfrist im Mahnschreiben: ab Zugang."""
    zugang = versandtag + timedelta(days=POSTLAUFZEIT_TAGE if weg == Zustellweg.POST else 0)
    return zugang + timedelta(days=frist_tage)
