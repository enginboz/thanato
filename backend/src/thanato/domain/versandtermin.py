"""Wann geht eine freigegebene Rechnung hinaus?

Aus Pietät und weil die Verwaltung der Bestattungsinstitute oft erst nach ein paar Tagen von einem
Fall erfährt, wird nicht sofort versendet, sondern frühestens nach einer Wartefrist in Werktagen
(Mo–Fr ohne Feiertage im Bundesland der Praxis) ab dem Tag der Leichenschau – und immer zu einer
festen, vernünftigen Uhrzeit, nie nachts.
"""

from datetime import date, datetime, time, timedelta

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.feiertage import ist_feiertag
from thanato.domain.zeit import ZEITZONE

__all__ = ["ZEITZONE"]  # bisheriger Importort
VERSANDZEIT = time(9, 0)
# Liegt der Termin schon zurück, wird innerhalb dieses Fensters sofort versendet, sonst am
# nächsten Werktag um VERSANDZEIT.
VERSANDFENSTER = (time(8, 0), time(20, 0))


def ist_werktag(tag: date, bundesland: str) -> bool:
    return tag.weekday() < 5 and not ist_feiertag(tag, bundesland)


def plus_werktage(tag: date, anzahl: int, bundesland: str) -> date:
    while anzahl > 0:
        tag += timedelta(days=1)
        if ist_werktag(tag, bundesland):
            anzahl -= 1
    return tag


def naechster_werktag(tag: date, bundesland: str) -> date:
    while not ist_werktag(tag, bundesland):
        tag += timedelta(days=1)
    return tag


def versandtermin(
    leichenschau: date, wartezeit_werktage: int, bundesland: str, jetzt: datetime
) -> datetime:
    """Geplanter Versandzeitpunkt (zeitzonenbewusst, Europe/Berlin)."""
    jetzt = jetzt.astimezone(ZEITZONE)
    frist = naechster_werktag(
        plus_werktage(leichenschau, wartezeit_werktage, bundesland), bundesland
    )
    termin = datetime.combine(frist, VERSANDZEIT, tzinfo=ZEITZONE)
    if termin > jetzt:
        return termin
    # Frist ist schon abgelaufen: jetzt, falls Werktag und tagsüber – sonst nächster Werktag 9 Uhr
    if (
        ist_werktag(jetzt.date(), bundesland)
        and VERSANDFENSTER[0] <= jetzt.time() < VERSANDFENSTER[1]
    ):
        return jetzt
    tag = jetzt.date() if jetzt.time() < VERSANDFENSTER[0] else jetzt.date() + timedelta(days=1)
    return datetime.combine(naechster_werktag(tag, bundesland), VERSANDZEIT, tzinfo=ZEITZONE)


def pruefe_selbstversand(am: date, rechnungsdatum: date, heute: date) -> None:
    """Versanddatum einer selbst verschickten Rechnung: nicht in der Zukunft, nicht vor ihr."""
    if am > heute:
        raise FachlicherFehler("Das Versanddatum liegt in der Zukunft.")
    if am < rechnungsdatum:
        raise FachlicherFehler(
            f"Das Versanddatum liegt vor dem Rechnungsdatum ({rechnungsdatum:%d.%m.%Y})."
        )


def mahnversandtermin(jetzt: datetime, bundesland: str) -> datetime:
    """Mahnschreiben per E-Mail gehen am nächsten Werktag um 9 Uhr hinaus – nie noch am selben Tag.

    Zahlungen werden von Hand erfasst; die Nacht dazwischen gibt Gelegenheit, einen gerade
    eingegangenen Betrag zu verbuchen – das bricht das geplante Schreiben automatisch ab. Und
    Angehörige bekommen keine Erinnerung am Abend oder am Wochenende."""
    morgen = jetzt.astimezone(ZEITZONE).date() + timedelta(days=1)
    return datetime.combine(naechster_werktag(morgen, bundesland), VERSANDZEIT, tzinfo=ZEITZONE)
