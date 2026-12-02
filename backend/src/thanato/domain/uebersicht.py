"""Übersicht: Welche offene Rechnung braucht jetzt eine Handlung – und welche nur Aufmerksamkeit?

Rot ohne Handlungsbedarf stumpft ab. Deshalb trennt die Startseite „Zu tun“ (handeln) von „Im Blick“
(nur zur Information). Eine offene, versendete Rechnung landet in genau einer Lage:

- **Zurückgestellt**: Wer eine Wiedervorlage setzt, hat entschieden, wann es weitergeht. Bis dahin
  ist ein pausierter, ausgeschöpfter oder nachzufassender Fall nur „im Blick“; ist sie fällig, steht
  der Auftrag unter „Wiedervorlagen“ – immer nur an einer Stelle. Fällige Mahnschreiben hält sie
  nicht auf, dafür gibt es die Mahnpause. Pause **ohne** Wiedervorlage (Altfälle): Datum setzen.
- **Angehörige** werden gemahnt: Stufe fällig → Mahnschreiben freigeben; Stufen ausgeschöpft →
  von Hand entscheiden; dazwischen läuft das Mahnverfahren.
- **Institute und Behörden** werden nicht gemahnt. Manche zahlen spät; erst nach einer Schonfrist
  über das Zahlungsziel hinaus (Praxiseinstellung, Standard 14 Tage) heißt es nachfassen – bei
  Instituten meist: Rechnung stornieren und an die Angehörigen stellen.
"""

from dataclasses import dataclass
from enum import StrEnum

NACHFASSEN_NACH_TAGEN = 14


class Lage(StrEnum):
    OFFEN = "offen"  # Zahlungsziel läuft noch
    MAHNVERFAHREN = "mahnverfahren"  # Schreiben unterwegs oder Frist läuft
    MAHNSCHREIBEN_FAELLIG = "mahnschreiben_faellig"
    AUSGESCHOEPFT = "ausgeschoepft"
    ZURUECKGESTELLT = "zurueckgestellt"  # bis zur Wiedervorlage
    PAUSE_OHNE_WIEDERVORLAGE = "pause_ohne_wiedervorlage"
    VERZUG = "verzug"  # Institut/Behörde überfällig, Schonfrist läuft
    NACHFASSEN = "nachfassen"

    @property
    def zu_tun(self) -> bool:
        return self in (
            Lage.MAHNSCHREIBEN_FAELLIG,
            Lage.AUSGESCHOEPFT,
            Lage.PAUSE_OHNE_WIEDERVORLAGE,
            Lage.NACHFASSEN,
        )


@dataclass(frozen=True)
class Fakten:
    an_angehoerige: bool  # nur Angehörige werden gemahnt
    pausiert: bool
    hat_wiedervorlage: bool
    tage_ueberfaellig: int
    mahnschreiben_unterwegs: bool  # freigegeben, noch nicht versendet
    gemahnt: bool  # mindestens ein Mahnschreiben versendet
    stufe_faellig: bool
    ausgeschoepft: bool


def einordnen(f: Fakten, nachfassen_nach_tagen: int = NACHFASSEN_NACH_TAGEN) -> Lage:
    if f.pausiert:
        return Lage.ZURUECKGESTELLT if f.hat_wiedervorlage else Lage.PAUSE_OHNE_WIEDERVORLAGE
    if f.mahnschreiben_unterwegs:
        return Lage.MAHNVERFAHREN
    if f.an_angehoerige:
        if f.ausgeschoepft:
            return Lage.ZURUECKGESTELLT if f.hat_wiedervorlage else Lage.AUSGESCHOEPFT
        if f.stufe_faellig:
            return Lage.MAHNSCHREIBEN_FAELLIG
        return Lage.MAHNVERFAHREN if f.gemahnt else Lage.OFFEN
    if f.tage_ueberfaellig >= max(nachfassen_nach_tagen, 1):
        return Lage.ZURUECKGESTELLT if f.hat_wiedervorlage else Lage.NACHFASSEN
    return Lage.VERZUG if f.tage_ueberfaellig > 0 else Lage.OFFEN
