"""Bestattungsinstitut bei einer Auskunftsstelle erfragen (domain/ermittlung.py). Committet nicht.

Kommt selten vor und bleibt eine bewusste Entscheidung: von Hand, sofort beim Klick, ohne
Warteschlange (wie die Anfrage an ein Institut von Hand). Danach wartet der Auftrag mit einer
Wiedervorlage auf die Antwort.
"""

from datetime import date, timedelta

from thanato.anwendung.anfragen import _adresse
from thanato.anwendung.auftraege import protokolliere, wiedervorlage, wiedervorlage_setzen
from thanato.anwendung.rechnungen import praxis_schnappschuss
from thanato.anwendung.texte import signatur
from thanato.domain.anfrage import Mail
from thanato.domain.anschrift import adresse_oder_none
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.ermittlung import Verstorbene, ermittlung_mail, notiz, wartet
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.status import AuftragStatus
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.integrationen.mail import Mailer, Nachricht
from thanato.models import (
    Auftrag,
    Beauftragung,
    Benutzer,
    MeldeadresseArt,
    Organisation,
    OrganisationTyp,
    Stammdaten,
)


def _einsatzort(a: Auftrag) -> str:
    adresse = adresse_oder_none(
        a.einsatzort_strasse, a.einsatzort_hausnummer, a.einsatzort_plz, a.einsatzort_ort
    )
    return ", ".join(adresse.zeilen()) if adresse else "–"


def mail(auftrag: Auftrag, stelle: Organisation, stammdaten: Stammdaten | None) -> Mail:
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    if not stelle.auskunft_bestattungsinstitut or not stelle.email:
        raise FachlicherFehler(
            f"{stelle.name} ist nicht als Auskunftsstelle mit E-Mail-Adresse hinterlegt."
        )
    if auftrag.bestattungsinstitut is not None or auftrag.status != AuftragStatus.ERFASST:
        raise FachlicherFehler(
            f"Für Auftrag {auftrag.nummer} ist schon ein Bestattungsinstitut eingetragen."
            if auftrag.bestattungsinstitut is not None
            else f"Auftrag {auftrag.nummer} ist bereits abgerechnet."
        )
    abweichend = auftrag.meldeadresse_art == MeldeadresseArt.ABWEICHEND
    return ermittlung_mail(
        auftrag.datum,
        Verstorbene(
            auftrag.verstorbene_vorname,
            auftrag.verstorbene_nachname,
            auftrag.verstorbene_geburtsdatum,
        ),
        _einsatzort(auftrag),
        _adresse(auftrag) if abweichend else None,
        signatur(praxis_schnappschuss(stammdaten)),
    )


def erfragen(
    auftrag: Auftrag,
    stelle: Organisation,
    stammdaten: Stammdaten | None,
    mailer: Mailer,
    absender: str,
    benutzer: Benutzer,
    heute: date,
) -> None:
    m = mail(auftrag, stelle, stammdaten)
    frist_tage = stammdaten.anfrage_frist_tage if stammdaten else 7
    mailer.senden(
        Nachricht(
            absender=absender,
            empfaenger=stelle.email or "",
            betreff=m.betreff,
            text=m.text,
            html=m.html,
        )
    )
    protokolliere(
        auftrag, benutzer, f"Bestattungsinstitut bei {stelle.name} ({stelle.email}) erfragt"
    )
    frist = heute + timedelta(days=frist_tage)
    wiedervorlage_setzen(auftrag, benutzer, Wiedervorlage(frist, notiz(stelle.name)), None, heute)


def ermittelt(
    auftrag: Auftrag,
    institut: Organisation | None,
    benutzer: Benutzer,
    vermerk: str | None,
    heute: date,
) -> None:
    """Antwort der Auskunftsstelle. Ein genanntes Institut gilt als beauftragt; ohne Auskunft
    bleibt der Auftrag unvollständig und taucht in der Übersicht wieder auf."""
    if institut is not None:
        if institut.typ != OrganisationTyp.BESTATTUNGSINSTITUT:
            raise FachlicherFehler("Bitte ein Bestattungsinstitut auswählen.")
        auftrag.bestattungsinstitut = institut
        auftrag.beauftragung = Beauftragung.BESTAETIGT
        auftrag.empfaenger_art = EmpfaengerArt.AUTOMATISCH  # Institut, sofern es Rechnungen annimmt
        ergebnis = f"Auskunft: beauftragt ist {institut.name}"
    else:
        ergebnis = "Auskunft: kein Bestattungsinstitut bekannt"
    if vermerk:
        ergebnis += f" ({vermerk})"
    protokolliere(auftrag, benutzer, ergebnis)
    w = wiedervorlage(auftrag)
    if w is not None and wartet(w.notiz):
        wiedervorlage_setzen(auftrag, benutzer, None, ergebnis, heute)
