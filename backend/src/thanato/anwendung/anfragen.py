"""Anfragen an Institute zur Beauftragung (domain/anfrage.py). Committet nicht – das übernimmt die
API-Schicht. Anders als Rechnungen und Mahnschreiben gehen Anfragen sofort beim Klick hinaus: Die
Praxis löst sie selbst aus, sieht Erfolg oder Fehler direkt, und eine doppelte Anfrage wäre
harmlos – deshalb ohne Warteschlange."""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere, wiedervorlage, wiedervorlage_setzen
from thanato.anwendung.rechnungen import praxis_schnappschuss
from thanato.anwendung.texte import signatur
from thanato.domain.anfrage import Fall, anfragbar_ab, anfrage_mail
from thanato.domain.anschrift import adresse_oder_none
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.fehler import FachlicherFehler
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

OFFEN_ODER_ANGEFRAGT = (Beauftragung.OFFEN, Beauftragung.ANGEFRAGT)


def beauftragung_nach_eingabe(
    auftrag: Auftrag, erfragen: bool, institut_vorher: Organisation | None
) -> None:
    """Haken „Beauftragung erfragen“ aus dem Auftragsformular übernehmen. Eine laufende oder
    bestätigte Anfrage bleibt, solange das Institut dasselbe ist."""
    if auftrag.bestattungsinstitut is None or not erfragen:
        auftrag.beauftragung = Beauftragung.NICHT_ERFRAGEN
        return
    gleich = institut_vorher is not None and institut_vorher.id == auftrag.bestattungsinstitut.id
    if not (gleich and auftrag.beauftragung in (Beauftragung.ANGEFRAGT, Beauftragung.BESTAETIGT)):
        auftrag.beauftragung = Beauftragung.OFFEN


def _adresse(a: Auftrag) -> str:
    if a.meldeadresse_art == MeldeadresseArt.ABWEICHEND:
        teile = (a.melde_strasse, a.melde_hausnummer, a.melde_plz, a.melde_ort)
    else:
        teile = (a.einsatzort_strasse, a.einsatzort_hausnummer, a.einsatzort_plz, a.einsatzort_ort)
    adresse = adresse_oder_none(*teile)
    return ", ".join(adresse.zeilen()) if adresse else "–"


@dataclass(frozen=True)
class OffenerFall:
    auftrag: Auftrag
    ab: date
    faellig: bool


def offene_faelle(db: Session, stammdaten: Stammdaten | None, heute: date) -> list[OffenerFall]:
    """Alle Fälle mit offener oder laufender Anfrage, älteste zuerst."""
    wartezeit = stammdaten.anfrage_wartezeit_werktage if stammdaten else 2
    bundesland = stammdaten.bundesland if stammdaten else "BY"
    auftraege = db.scalars(
        select(Auftrag)
        .where(Auftrag.beauftragung.in_(OFFEN_ODER_ANGEFRAGT))
        .order_by(Auftrag.datum, Auftrag.nummer)
    ).unique()
    ergebnis = []
    for a in auftraege:
        ab = anfragbar_ab(a.datum, wartezeit, bundesland)
        ergebnis.append(OffenerFall(a, ab, heute >= ab))
    return ergebnis


def anfrage_senden(
    institut: Organisation,
    auftraege: list[Auftrag],
    *,
    stammdaten: Stammdaten | None,
    mailer: Mailer,
    absender: str,
    benutzer: Benutzer,
    heute: date,
) -> None:
    """Eine Mail an das Institut mit allen ausgewählten Fällen; danach wartet jeder Fall mit
    Wiedervorlage auf die Antwort."""
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    if institut.typ != OrganisationTyp.BESTATTUNGSINSTITUT or not institut.email:
        raise FachlicherFehler(f"Für {institut.name} ist keine E-Mail-Adresse hinterlegt.")
    for a in auftraege:
        if a.bestattungsinstitut_id != institut.id or a.beauftragung not in OFFEN_ODER_ANGEFRAGT:
            raise FachlicherFehler(
                f"Auftrag {a.nummer} wartet nicht auf eine Anfrage bei {institut.name}."
            )
    faelle = [
        Fall(
            a.datum,
            f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
            a.verstorbene_geburtsdatum,
            _adresse(a),
        )
        for a in auftraege
    ]
    mail = anfrage_mail(faelle, signatur(praxis_schnappschuss(stammdaten)))
    mailer.senden(
        Nachricht(
            absender=absender,
            empfaenger=institut.email,
            betreff=mail.betreff,
            text=mail.text,
            html=mail.html,
        )
    )
    frist = heute + timedelta(days=stammdaten.anfrage_frist_tage)
    for a in auftraege:
        erneut = a.beauftragung == Beauftragung.ANGEFRAGT
        a.beauftragung = Beauftragung.ANGEFRAGT
        protokolliere(
            a,
            benutzer,
            f"{'Erneute ' if erneut else ''}Anfrage zur Beauftragung an {institut.name} "
            f"({institut.email}) gesendet",
        )
        wiedervorlage_setzen(
            a,
            benutzer,
            Wiedervorlage(frist, f"Antwort von {institut.name} zur Beauftragung abwarten"),
            None,
            heute,
        )


def antwort_erfassen(
    auftrag: Auftrag,
    benutzer: Benutzer,
    *,
    bestaetigt: bool,
    neues_institut: Organisation | None,
    dort_erfragen: bool,
    notiz: str | None,
    heute: date,
) -> None:
    """Antwort des Instituts. Nicht beauftragt: ohne neues Institut gehen Rechnungen nach der Regel
    an die Angehörigen; mit neuem Institut wird dort auf Wunsch ebenfalls angefragt."""
    institut = auftrag.bestattungsinstitut
    if institut is None or auftrag.beauftragung not in OFFEN_ODER_ANGEFRAGT:
        raise FachlicherFehler("Für diesen Auftrag wird keine Antwort zur Beauftragung erwartet.")
    zusatz = f": {notiz}" if notiz else ""
    if bestaetigt:
        auftrag.beauftragung = Beauftragung.BESTAETIGT
        ergebnis = f"Beauftragung durch {institut.name} bestätigt"
    else:
        ergebnis = f"{institut.name} wurde nicht beauftragt"
        if neues_institut is not None:
            if neues_institut.typ != OrganisationTyp.BESTATTUNGSINSTITUT:
                raise FachlicherFehler("Bitte ein Bestattungsinstitut auswählen.")
            auftrag.bestattungsinstitut = neues_institut
            auftrag.beauftragung = (
                Beauftragung.OFFEN if dort_erfragen else Beauftragung.NICHT_ERFRAGEN
            )
            ergebnis += f", stattdessen {neues_institut.name}"
        else:
            auftrag.bestattungsinstitut = None
            auftrag.beauftragung = Beauftragung.NICHT_ERFRAGEN
            ergebnis += " – Rechnung an die Angehörigen"
        # Der Empfänger folgt wieder der Regel (Institut, das Rechnungen annimmt, sonst Angehörige)
        auftrag.empfaenger_art = EmpfaengerArt.AUTOMATISCH
    protokolliere(auftrag, benutzer, ergebnis + zusatz)
    w = wiedervorlage(auftrag)
    if w is not None and w.notiz and "zur Beauftragung" in w.notiz:
        wiedervorlage_setzen(auftrag, benutzer, None, ergebnis, heute)
