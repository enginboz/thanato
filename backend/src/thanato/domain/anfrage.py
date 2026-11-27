"""Anfrage an ein Bestattungsinstitut: Wurde es wirklich beauftragt?

Bei der Leichenschau nennen die Angehörigen oft das Institut, das sie beauftragen wollen. Manche
Institute möchten, dass die Beauftragung vor der Rechnung bestätigt wird; in unsicheren Fällen fragt
die Praxis ebenfalls nach. Eine Anfrage bündelt alle offenen Fälle eines Instituts in einer Mail.
Solange die Beauftragung nicht bestätigt ist, geht keine Rechnung an das Institut.
"""

from dataclasses import dataclass
from datetime import date
from html import escape

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.versandtermin import plus_werktage


def anfragbar_ab(leichenschau: date, wartezeit_werktage: int, bundesland: str) -> date:
    """Institute erfahren oft erst nach ein paar Tagen von einem Fall – vorher anzufragen, bringt
    nichts."""
    return plus_werktage(leichenschau, wartezeit_werktage, bundesland)


def pruefe_freigabe(beauftragung: str, empfaenger_ist_institut: bool, institut: str) -> None:
    if empfaenger_ist_institut and beauftragung in ("offen", "angefragt"):
        raise FachlicherFehler(
            f"Die Beauftragung von {institut} ist noch nicht bestätigt. Bitte erst anfragen und "
            "die Antwort erfassen – oder die Rechnung an die Angehörigen richten."
        )


@dataclass(frozen=True)
class Fall:
    leichenschau: date
    name: str  # „Nachname, Vorname“
    geburtsdatum: date
    adresse: str


@dataclass(frozen=True)
class Mail:
    betreff: str
    text: str
    html: str


def anfrage_mail(faelle: list[Fall], signatur: str) -> Mail:
    if not faelle:
        raise FachlicherFehler("Bitte mindestens einen Fall auswählen.")
    eins = len(faelle) == 1
    einleitung = (
        f"ich führte {'eine Leichenschau' if eins else 'Leichenschauen'} bei "
        f"{'der folgenden Person' if eins else 'den folgenden Personen'} durch. Die Angehörigen "
        "teilten mir mit, dass sie Ihr Bestattungsinstitut beauftragen würden. Bevor ich die "
        f"{'Rechnung' if eins else 'Rechnungen'} an Sie verschicke, möchte ich mir hiermit "
        f"bestätigen lassen, dass Sie für {'diesen Todesfall' if eins else 'diese Todesfälle'} "
        "beauftragt wurden."
    )
    spalten = ("Leichenschau", "Name", "Geburtsdatum", "Adresse")
    zeilen = [
        (f"{f.leichenschau:%d.%m.%Y}", f.name, f"{f.geburtsdatum:%d.%m.%Y}", f.adresse)
        for f in faelle
    ]
    text = "\n\n".join(
        [
            "Sehr geehrte Damen und Herren,",
            einleitung,
            "\n".join(" · ".join(z) for z in zeilen),
            f"Vielen Dank und freundliche Grüße\n{signatur}",
        ]
    )
    zelle = 'style="border:1px solid #999;padding:4px 8px;text-align:left"'
    tabelle = (
        '<table style="border-collapse:collapse">'
        + "<thead><tr>"
        + "".join(f"<th {zelle}>{escape(s)}</th>" for s in spalten)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join(f"<td {zelle}>{escape(w)}</td>" for w in z) + "</tr>" for z in zeilen
        )
        + "</tbody></table>"
    )
    html = (
        "<p>Sehr geehrte Damen und Herren,</p>"
        f"<p>{escape(einleitung)}</p>"
        f"{tabelle}"
        f"<p>Vielen Dank und freundliche Grüße<br>{escape(signatur).replace(chr(10), '<br>')}</p>"
    )
    betreff = "Anfrage zur Beauftragung – Leichenschau" + ("" if eins else "en")
    return Mail(betreff, text, html)
