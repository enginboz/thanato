"""Rechnung an den Nachlass: Sind die Erben unbekannt, verlangt das Nachlassgericht für die Auskunft
über die Erben einen Nachweis des berechtigten Interesses – die Rechnung. Sie lautet auf den
Nachlass und geht per Post an das Gericht (Brief über die Druckliste; das PDF lässt sich auch über
das Portal für den geschützten Verkehr hochladen). Nachlassgerichte antworten oft erst nach Monaten,
daher eine Wiedervorlage nach drei Monaten statt Mahnungen. Sind die Erben bekannt, wird die
Rechnung storniert und neu an sie ausgestellt (anwendung/umstellen.py)."""

import calendar
from dataclasses import dataclass
from datetime import date

from thanato.domain.anschrift import Adresse

#: Erkennungszeichen in der Notiz der Wiedervorlage, solange die Antwort des Gerichts aussteht
MERKMAL = "zu den Erben"

FRIST_MONATE = 3


def notiz(gericht: str) -> str:
    return f"Antwort von {gericht} {MERKMAL} abwarten"


def wartet(wiedervorlage_notiz: str | None) -> bool:
    return bool(wiedervorlage_notiz) and MERKMAL in (wiedervorlage_notiz or "")


def wiedervorlage_am(versandtag: date) -> date:
    """Drei Monate nach dem Versand; am Monatsende auf den letzten Tag des Zielmonats gekürzt."""
    monat = versandtag.month - 1 + FRIST_MONATE
    jahr, monat = versandtag.year + monat // 12, monat % 12 + 1
    tag = min(versandtag.day, calendar.monthrange(jahr, monat)[1])
    return date(jahr, monat, tag)


@dataclass(frozen=True)
class Fall:
    """Was Anschrift und Anschreiben über den Todesfall wissen müssen."""

    verstorbene: str
    geburtsdatum: date
    leichenschau: date
    wohnhaft: str | None  # letzte Wohnanschrift, einzeilig; None, wenn unbekannt


def bezeichnung(fall: Fall) -> str:
    return f"Nachlass {fall.verstorbene} (Erben unbekannt)"


def ist_anschrift(zeilen: list[str]) -> bool:
    """Lautet eine (gespeicherte) Rechnungsanschrift auf den Nachlass?"""
    return bool(zeilen) and zeilen[0].startswith("Nachlass ") and "(Erben unbekannt)" in zeilen[0]


def anschrift(fall: Fall, gericht: str, adresse: Adresse | None) -> list[str]:
    """Schuldner ist der Nachlass, zugestellt wird an das Gericht."""
    zeilen = [bezeichnung(fall), f"c/o {gericht}"]
    return zeilen + (adresse.zeilen() if adresse else ["Adresse unbekannt"])


def anschreiben(fall: Fall, rechnungsnummer: str, betrag: str, gruss: str) -> tuple[str, str]:
    """Betreff und Text des Begleitschreibens an das Nachlassgericht."""
    wo = f", zuletzt wohnhaft in {fall.wohnhaft}," if fall.wohnhaft else ","
    text = "\n\n".join(
        [
            "Sehr geehrte Damen und Herren,",
            f"am {fall.leichenschau:%d.%m.%Y} führte ich bei {fall.verstorbene}, geboren am "
            f"{fall.geburtsdatum:%d.%m.%Y}{wo} die ärztliche Leichenschau durch. Die Kosten der "
            "Leichenschau tragen die Erben bzw. die Bestattungspflichtigen; sie sind mir nicht "
            "bekannt.",
            "Ich bitte Sie daher, mir Namen und Anschriften der Erben mitzuteilen. Als Nachweis "
            f"meines berechtigten Interesses füge ich meine Rechnung {rechnungsnummer} über "
            f"{betrag} € bei. Alternativ bitte ich Sie, die Rechnung an die Erben bzw. einen "
            "Nachlasspfleger weiterzuleiten.",
            f"Vielen Dank und freundliche Grüße\n{gruss}",
        ]
    )
    betreff = (
        f"Nachlass {fall.verstorbene}, geb. {fall.geburtsdatum:%d.%m.%Y} – Bitte um Mitteilung "
        "der Erben"
    )
    return betreff, text
