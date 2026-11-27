"""Buchung eines Zahlungseingangs in der Buchhaltung (z. B. Actual Budget).

Ein Eingang wird nach Prozentsätzen auf Kategorien aufgeteilt – etwa Rücklagen für Steuer,
Versorgungswerk und Kammer –, der Rest geht in eine Einnahmen-Kategorie. Jeder Anteil wird
kaufmännisch auf den Cent gerundet; der Rest bekommt die Differenz, sodass die Summe immer exakt
dem Eingang entspricht.

Kategorienamen dürfen das Jahr des Zahlungseingangs enthalten: `{jahr}` (2026) oder `{jj}` (26) –
so passt die Einstellung über den Jahreswechsel, wenn die Kategorien jährlich neu angelegt werden.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from thanato.domain.fehler import FachlicherFehler

CENT = Decimal("0.01")


@dataclass(frozen=True)
class Anteil:
    kategorie: str  # Muster, z. B. "Steuer '{jj}"
    prozent: Decimal


@dataclass(frozen=True)
class Teilbetrag:
    kategorie: str  # aufgelöster Name, z. B. "Steuer '26"
    betrag: Decimal


def kategoriename(muster: str, datum: date) -> str:
    return muster.replace("{jahr}", str(datum.year)).replace("{jj}", f"{datum.year % 100:02d}")


def pruefe_anteile(anteile: list[Anteil]) -> None:
    if any(a.prozent <= 0 for a in anteile):
        raise FachlicherFehler("Prozentsätze müssen größer als 0 sein.")
    if sum((a.prozent for a in anteile), Decimal("0")) >= 100:
        raise FachlicherFehler("Die Anteile müssen zusammen unter 100 % bleiben.")
    if any(not a.kategorie.strip() for a in anteile):
        raise FachlicherFehler("Bitte für jeden Anteil eine Kategorie angeben.")


def aufteilen(
    betrag: Decimal, anteile: list[Anteil], rest_kategorie: str, datum: date
) -> list[Teilbetrag]:
    """Rest zuerst (wie bisher in Actual), dann die Anteile in der angegebenen Reihenfolge."""
    pruefe_anteile(anteile)
    teile = [
        Teilbetrag(
            kategoriename(a.kategorie, datum),
            (betrag * a.prozent / 100).quantize(CENT, rounding=ROUND_HALF_UP),
        )
        for a in anteile
    ]
    rest = betrag - sum((t.betrag for t in teile), Decimal("0"))
    return [Teilbetrag(kategoriename(rest_kategorie, datum), rest), *teile]


def vermerk(rechnungsnummern: list[str]) -> str:
    return "Leichenschau " + " + ".join(rechnungsnummern) if rechnungsnummern else "Leichenschau"
