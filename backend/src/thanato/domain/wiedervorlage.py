"""Wiedervorlage: ein Datum und eine Notiz am Auftrag – „hier muss ich mich wieder kümmern“.

Unabhängig vom Status: Sie passt zu einem erfassten Auftrag, bei dem noch die Angehörigen fehlen,
genauso wie zu einer versendeten Rechnung, bei der man beim Amt nachfragen will. Sie erinnert nur
die Praxis selbst und löst nie etwas aus (anders als die Mahnpause, die das Mahnwesen anhält).
"""

from dataclasses import dataclass
from datetime import date

from thanato.domain.fehler import FachlicherFehler


@dataclass(frozen=True)
class Wiedervorlage:
    am: date
    notiz: str | None = None


def ist_faellig(wiedervorlage: Wiedervorlage | None, heute: date) -> bool:
    return wiedervorlage is not None and wiedervorlage.am <= heute


def pruefe_neue(wiedervorlage: Wiedervorlage, heute: date) -> None:
    """Eine neu gesetzte Wiedervorlage muss in der Zukunft liegen (heute zählt mit) – sonst wäre
    sie schon beim Setzen fällig und damit sinnlos."""
    if wiedervorlage.am < heute:
        raise FachlicherFehler("Die Wiedervorlage liegt in der Vergangenheit.")


def _beschreibung(w: Wiedervorlage) -> str:
    return f"{w.am:%d.%m.%Y}" + (f": {w.notiz}" if w.notiz else "")


def protokolltexte(
    alt: Wiedervorlage | None, neu: Wiedervorlage | None, vermerk: str | None
) -> list[str]:
    """Einträge für den Verlauf. Ein Vermerk („Amt angerufen, zahlt im Januar“) oder das Entfernen
    schließt die bisherige Wiedervorlage als erledigt ab; ohne Vermerk wird sie nur geändert."""
    texte: list[str] = []
    erledigt = alt is not None and (vermerk is not None or neu is None)
    if erledigt:
        texte.append("Wiedervorlage erledigt" + (f": {vermerk}" if vermerk else ""))
    if neu is not None and neu != alt:
        texte.append(
            ("Neue Wiedervorlage am " if erledigt or alt is None else "Wiedervorlage geändert: ")
            + _beschreibung(neu)
        )
    return texte
