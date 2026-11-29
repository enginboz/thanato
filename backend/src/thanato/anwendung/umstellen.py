"""Institut zahlt nicht: Rechnung stornieren und an die Angehörigen stellen. Committet nicht.

Häufigster Ausgang bei Instituten, die nicht zahlen (oft beim ersten Kontakt – vorher weiß man
nicht, ob sie Rechnungen annehmen): Nach der Schonfrist (domain/uebersicht.py) wird die Rechnung
storniert, die Angehörigen werden Empfänger, und das Institut wird auf Wunsch künftig als „nimmt
keine Rechnungen an“ geführt. Danach liegt der Auftrag wieder zur Freigabe bereit.
"""

from datetime import date

from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.empfaenger import erreichbare_angehoerige, wirksamer_empfaenger
from thanato.anwendung.mahnwesen import offene_mahnschreiben_abbrechen
from thanato.anwendung.rechnungen import gueltige_rechnung, storniere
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
    institut = w.kontakt if w is not None else None
    if (
        w is None
        or w.art != EmpfaengerArt.BESTATTUNGSINSTITUT
        or not isinstance(institut, Organisation)
    ):
        raise FachlicherFehler("Die Rechnung geht nicht an ein Bestattungsinstitut.")
    rechnung = gueltige_rechnung(auftrag)
    if rechnung is None or rechnung.status != RechnungStatus.OFFEN:
        raise FachlicherFehler("Es gibt keine offene Rechnung an das Institut.")
    neu = erreichbare_angehoerige(auftrag)
    if neu is None:
        raise FachlicherFehler(
            "Für die Angehörigen fehlt eine E-Mail-Adresse oder Postanschrift – bitte zuerst "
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
    protokolliere(
        auftrag,
        benutzer,
        f"Rechnung geht künftig an {voller_name(neu.vorname, neu.nachname)} statt an "
        f"{institut.name}",
    )
    if institut_sperren and institut.rechnungsmodus != InstitutRechnungen.AN_ANGEHOERIGE:
        institut.rechnungsmodus = InstitutRechnungen.AN_ANGEHOERIGE
        protokolliere(auftrag, benutzer, f"{institut.name} nimmt künftig keine Rechnungen an")
