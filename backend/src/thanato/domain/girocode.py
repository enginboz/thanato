"""GiroCode (EPC-QR-Code, EPC069-12 Version 002) für SEPA-Überweisungen.

Banking-Apps lesen daraus Empfänger, IBAN, Betrag und Verwendungszweck. Der Name muss dem
Kontoinhaber entsprechen, wie ihn die Bank führt: Seit Oktober 2025 gleichen Banken Name und IBAN
ab (Empfängerüberprüfung) und warnen den Zahlenden bei Abweichungen.
"""

from decimal import Decimal

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.iban import normalisiere_iban

MAX_NAME = 70
MAX_VERWENDUNGSZWECK = 140
MAX_BETRAG = Decimal("999999999.99")


def girocode_inhalt(
    *, name: str, iban: str, betrag: Decimal, verwendungszweck: str, bic: str | None = None
) -> str:
    name = " ".join(name.split())
    if not name:
        raise FachlicherFehler("Für den GiroCode fehlt der Kontoinhaber.")
    if len(name) > MAX_NAME:
        raise FachlicherFehler(f"Der Kontoinhaber darf höchstens {MAX_NAME} Zeichen lang sein.")
    if len(verwendungszweck) > MAX_VERWENDUNGSZWECK:
        raise FachlicherFehler("Der Verwendungszweck ist zu lang für einen GiroCode.")
    if not Decimal("0.01") <= betrag <= MAX_BETRAG:
        raise FachlicherFehler("Der Betrag liegt außerhalb dessen, was ein GiroCode erlaubt.")
    zeilen = [
        "BCD",  # Kennung
        "002",  # Version (BIC innerhalb des EWR optional)
        "1",  # Zeichensatz UTF-8
        "SCT",  # SEPA Credit Transfer
        (bic or "").replace(" ", "").upper(),
        name,
        normalisiere_iban(iban),
        f"EUR{betrag.quantize(Decimal('0.01'))}",
        "",  # Purpose-Code
        "",  # strukturierte Referenz (nicht zusammen mit Freitext)
        verwendungszweck,
    ]
    return "\n".join(zeilen)
