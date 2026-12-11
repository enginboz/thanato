"""Institut zahlt nicht: Rechnung stornieren und an die Angehörigen stellen. Committet nicht.

Ebenso, wenn eine Rechnung an den Nachlass ging (Erben unbekannt, domain/nachlass.py) und das
Nachlassgericht die Erben mitgeteilt hat: Die Erben werden als Angehörige eingetragen, die Rechnung
wird storniert und neu an sie ausgestellt.

Häufigster Ausgang bei Instituten, die nicht zahlen (oft beim ersten Kontakt – vorher weiß man
nicht, ob sie Rechnungen annehmen): Nach der Schonfrist (domain/uebersicht.py) wird die Rechnung
storniert, die Angehörigen werden Empfänger, und das Institut wird auf Wunsch künftig als „nimmt
keine Rechnungen an“ geführt. Danach liegt der Auftrag wieder zur Freigabe bereit.
"""

from datetime import date

from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere, wiedervorlage_setzen
from thanato.anwendung.empfaenger import erreichbare_angehoerige, wirksamer_empfaenger
from thanato.anwendung.mahnwesen import offene_mahnschreiben_abbrechen
from thanato.anwendung.rechnungen import gueltige_rechnung, storniere
from thanato.domain import nachlass
from thanato.domain.anschrift import voller_name
from thanato.domain.empfaenger import EmpfaengerArt, InstitutRechnungen
from thanato.domain.fehler import FachlicherFehler
from thanato.models import Auftrag, Benutzer, Organisation, RechnungStatus


def an_angehoerige_umstellen(
    db: Session,
    auftrag: Auftrag,
    benutzer: Benutzer,
    grund: str,
    institut_sperren: bool,
    heute: date,
) -> None:
    w = wirksamer_empfaenger(auftrag)
    bisher = w.kontakt if w is not None else None
    an_nachlass = w is not None and w.nachlassfall is not None
    if (
        w is None
        or not isinstance(bisher, Organisation)
        or not (an_nachlass or w.art == EmpfaengerArt.BESTATTUNGSINSTITUT)
    ):
        raise FachlicherFehler(
            "Die Rechnung geht nicht an ein Bestattungsinstitut oder den Nachlass."
        )
    rechnung = gueltige_rechnung(auftrag)
    if rechnung is None or rechnung.status != RechnungStatus.OFFEN:
        raise FachlicherFehler(f"Es gibt keine offene Rechnung an {w.bezeichnung}.")
    neu = erreichbare_angehoerige(auftrag)
    if neu is None:
        raise FachlicherFehler(
            "Bitte zuerst die Erben als Angehörige mit E-Mail-Adresse oder Postanschrift im "
            "Auftrag eintragen."
            if an_nachlass
            else "Für die Angehörigen fehlt eine E-Mail-Adresse oder Postanschrift – bitte zuerst "
            "im Auftrag ergänzen."
        )

    storniere(rechnung, benutzer, grund, heute)
    offene_mahnschreiben_abbrechen(db, rechnung)
    # Erst alle Markierungen lösen, dann neu setzen – höchstens eine Empfängerin je Auftrag
    for a in auftrag.angehoerige:
        a.ist_rechnungsempfaenger = False
    db.flush()
    neu.ist_rechnungsempfaenger = True
    auftrag.empfaenger_art = EmpfaengerArt.ANGEHOERIGER
    auftrag.empfaenger_behoerde = None
    auftrag.empfaenger_behoerde_id = None
    protokolliere(
        auftrag,
        benutzer,
        f"Rechnung geht künftig an {voller_name(neu.vorname, neu.nachname)} statt an "
        f"{w.bezeichnung}",
    )
    if an_nachlass:
        if nachlass.wartet(auftrag.wiedervorlage_notiz):
            wiedervorlage_setzen(auftrag, benutzer, None, "Erben bekannt", heute)
        return
    if institut_sperren and bisher.rechnungsmodus != InstitutRechnungen.AN_ANGEHOERIGE:
        bisher.rechnungsmodus = InstitutRechnungen.AN_ANGEHOERIGE
        protokolliere(auftrag, benutzer, f"{bisher.name} nimmt künftig keine Rechnungen an")
