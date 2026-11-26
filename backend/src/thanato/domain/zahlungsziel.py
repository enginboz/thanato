"""Wann ist eine Rechnung überfällig?

Auf der Rechnung steht: „Gemäß § 12 Abs. 1 GOÄ ist die Rechnung sofort fällig. Spätestens 30 Tage
nach Zugang tritt gemäß § 286 Abs. 3 BGB Verzug ein.“ Zugang ist bei E-Mail der Versandtag, bei
Briefen rechnen wir eine Postlaufzeit hinzu. „Überfällig“ wird daraus berechnet, nie gespeichert.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

ZAHLUNGSZIEL_TAGE = 30
POSTLAUFZEIT_TAGE = 3


class Zustellweg(StrEnum):
    EMAIL = "email"
    POST = "post"


@dataclass(frozen=True)
class Zahlungsstand:
    zugang: date
    faellig_am: date  # letzter Tag vor Verzug
    tage_seit_versand: int
    tage_ueberfaellig: int  # 0, solange nicht überfällig

    @property
    def ueberfaellig(self) -> bool:
        return self.tage_ueberfaellig > 0


def zahlungsstand(versendet_am: date, weg: Zustellweg, heute: date) -> Zahlungsstand:
    zugang = versendet_am + timedelta(days=POSTLAUFZEIT_TAGE if weg == Zustellweg.POST else 0)
    faellig_am = zugang + timedelta(days=ZAHLUNGSZIEL_TAGE)
    return Zahlungsstand(
        zugang=zugang,
        faellig_am=faellig_am,
        tage_seit_versand=(heute - versendet_am).days,
        tage_ueberfaellig=max(0, (heute - faellig_am).days),
    )
