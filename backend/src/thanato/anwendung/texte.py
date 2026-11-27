"""Texte für E-Mails und Begleitschreiben. Werden bei der Freigabe festgelegt und im
Versandauftrag gespeichert – verschickt wird genau, was freigegeben wurde."""

from datetime import date
from typing import Any

from thanato.anwendung.empfaenger import WirksamerEmpfaenger
from thanato.domain.anschrift import voller_name
from thanato.domain.empfaenger import InstitutRechnungen
from thanato.domain.geld import formatiere_euro
from thanato.domain.mahnwesen import Mahnstufe
from thanato.models import Angehoeriger, Anrede, Organisation, Rechnung, Versandweg

_PFLICHT_DER_ANGEHOERIGEN = (
    "Es tut mir leid, Sie in dieser schweren Zeit mit der Bürokratie belästigen zu müssen. "
    "Ich führte eine Leichenschau zur Ausstellung einer endgültigen Todesbescheinigung durch. "
    "Da mit dem Eintritt des Todes die Leistungspflicht der Krankenkassen endet, sind die Kosten "
    "der Leichenschau von den bestattungspflichtigen Angehörigen zu tragen. Diese Information "
    "können Sie sich gerne von dem für Sie zuständigen Bestattungsunternehmen bestätigen lassen."
)


def anrede(empfaenger: WirksamerEmpfaenger) -> str:
    k = empfaenger.kontakt
    if isinstance(k, Organisation) and not (k.anrede and k.nachname):
        return "Sehr geehrte Damen und Herren"  # Betreuungen mit Anrede: persönlich
    if k.anrede == Anrede.FRAU:
        return f"Sehr geehrte Frau {k.nachname}"
    if k.anrede == Anrede.HERR:
        return f"Sehr geehrter Herr {k.nachname}"
    return f"Guten Tag {voller_name(k.vorname, k.nachname or '')}"


def signatur(praxis: dict[str, Any]) -> str:
    zeilen = [
        praxis.get("praxisname"),
        praxis.get("berufsbezeichnung"),
        praxis.get("zusatz"),
        praxis.get("adresse"),
        f"Tel. {praxis['telefon']}" if praxis.get("telefon") else None,
        praxis.get("email"),
    ]
    return "\n".join(z for z in zeilen if z)


def texte(empfaenger: WirksamerEmpfaenger, rechnung: Rechnung, weg: Versandweg) -> tuple[str, str]:
    """Betreff und Text – für E-Mail (Mailtext) bzw. Post (Begleitschreiben)."""
    nummer = rechnung.nummer
    k = empfaenger.kontakt
    if isinstance(k, Angehoeriger):
        anhang = (
            f"Im Anhang finden Sie die Rechnung {nummer}."
            if weg == Versandweg.EMAIL
            else f"Beiliegend finden Sie die Rechnung {nummer}."
        )
        gruss = (
            f"Beste Grüße\n{signatur(rechnung.praxis)}"
            if weg == Versandweg.EMAIL
            else f"Mit einem stillen Gruß\n{rechnung.praxis['praxisname']}"
        )
        text = "\n\n".join(
            [
                f"{anrede(empfaenger)},",
                "zunächst mein herzlichstes Beileid zu dem Todesfall in Ihrem Umfeld.",
                _PFLICHT_DER_ANGEHOERIGEN,
                anhang,
                gruss,
            ]
        )
        return "Leichenschau", text

    # Ein eigener Vermerk (z. B. „Zur Verrechnung …“) steht auf der Rechnung; der Satz mit der
    # Bitte um Weiterleitung passt nur zum Standardvermerk.
    weiterleitung = (
        " mit der Bitte um Weiterleitung an die Angehörigen"
        if k.rechnungsmodus == InstitutRechnungen.WEITERLEITUNG and not k.vermerk
        else ""
    )
    beilage = "anbei erhalten Sie" if weg == Versandweg.EMAIL else "beiliegend erhalten Sie"
    text = "\n\n".join(
        [
            f"{anrede(empfaenger)},",
            f"{beilage} die Rechnung {nummer} zur durchgeführten Leichenschau{weiterleitung}.",
            f"Beste Grüße\n{signatur(rechnung.praxis)}",
        ]
    )
    return f"Leichenschau – Rechnung {nummer}", text


def mahntexte(
    empfaenger: WirksamerEmpfaenger,
    rechnung: Rechnung,
    stufe: Mahnstufe,
    frist: date,
    weg: Versandweg,
    erinnert_am: date | None,
) -> tuple[str, str]:
    """Zahlungserinnerung bzw. Mahnung an Angehörige – freundlich, ohne Gebühren."""
    nummer = rechnung.nummer
    bezug = (
        f"Rechnung {nummer} vom {rechnung.rechnungsdatum:%d.%m.%Y} "
        f"über {formatiere_euro(rechnung.summe)} €"
    )
    anhang = (
        "Die Rechnung finden Sie noch einmal im Anhang."
        if weg == Versandweg.EMAIL
        else "Die Rechnung liegt noch einmal bei."
    )
    bitte = f"Ich bitte Sie, den Betrag bis zum {frist:%d.%m.%Y} zu überweisen. {anhang}"
    bezahlt = (
        "Sollten Sie inzwischen bezahlt haben, betrachten Sie dieses Schreiben bitte als "
        "gegenstandslos."
    )
    if stufe == Mahnstufe.ZAHLUNGSERINNERUNG:
        absaetze = [
            f"zu meiner {bezug} habe ich bisher keinen Zahlungseingang feststellen können. "
            "Vielleicht ist sie in dieser schweren Zeit untergegangen – das ist gut verständlich.",
            f"{bitte} {bezahlt}",
        ]
    else:
        erinnerung = (
            f"Zahlungserinnerung vom {erinnert_am:%d.%m.%Y}"
            if erinnert_am
            else ("Zahlungserinnerung")
        )
        absaetze = [
            f"trotz meiner {erinnerung} ist die {bezug} noch offen.",
            f"{bitte} Falls Sie Fragen zur Rechnung haben oder eine Ratenzahlung wünschen, "
            f"melden Sie sich gerne bei mir. {bezahlt}",
        ]
    gruss = (
        f"Mit freundlichen Grüßen\n{signatur(rechnung.praxis)}"
        if weg == Versandweg.EMAIL
        else f"Mit freundlichen Grüßen\n{rechnung.praxis['praxisname']}"
    )
    text = "\n\n".join([f"{anrede(empfaenger)},", *absaetze, gruss])
    return f"{stufe.bezeichnung} zur Rechnung {nummer}", text
