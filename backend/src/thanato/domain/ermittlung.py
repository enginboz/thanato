"""Bestattungsinstitut erfragen: Sind weder Institut noch erreichbare Angehörige bekannt, gibt eine
Auskunftsstelle (z. B. die Städtischen Friedhöfe München) Auskunft, welches Institut beauftragt
wurde. Das Institut, das sie nennt, gilt als beauftragt – eine Anfrage dort ist nicht mehr nötig."""

from dataclasses import dataclass
from datetime import date
from html import escape

from thanato.domain.anfrage import Mail

#: Erkennungszeichen in der Notiz der Wiedervorlage, solange die Antwort aussteht
MERKMAL = "zum Bestattungsinstitut"


@dataclass(frozen=True)
class Verstorbene:
    vorname: str
    nachname: str
    geburtsdatum: date


def notiz(stelle: str) -> str:
    return f"Antwort von {stelle} {MERKMAL} abwarten"


def wartet(wiedervorlage_notiz: str | None) -> bool:
    return bool(wiedervorlage_notiz) and MERKMAL in (wiedervorlage_notiz or "")


def ermittlung_mail(
    leichenschau: date,
    person: Verstorbene,
    einsatzort: str,
    meldeadresse: str | None,
    signatur: str,
) -> Mail:
    """Kurze Anfrage, wie die Praxis sie bisher von Hand schrieb. Die Meldeadresse steht nur dabei,
    wenn sie vom Einsatzort abweicht."""
    ort = f"Einsatzort: {einsatzort}" + (f"; Meldeadresse: {meldeadresse}" if meldeadresse else "")
    absaetze = [
        "Sehr geehrte Damen und Herren,",
        f"am {leichenschau:%d.%m.%Y} führte ich eine Leichenschau bei {person.vorname} "
        f"{person.nachname} (* {person.geburtsdatum:%d.%m.%Y}) durch. {ort}.",
        "Könnten Sie mir bitte das zuständige Bestattungsinstitut mitteilen?",
        f"Vielen Dank und freundliche Grüße\n{signatur}",
    ]
    html = "".join(f"<p>{escape(a).replace(chr(10), '<br>')}</p>" for a in absaetze)
    betreff = f"Anfrage: zuständiges Bestattungsinstitut (Leichenschau vom {leichenschau:%d.%m.%Y})"
    return Mail(betreff, "\n\n".join(absaetze), html)
