"""Anfragen an Institute zur Beauftragung (domain/anfrage.py). Committet nicht – das übernimmt die
API-Schicht. Anders als Rechnungen und Mahnschreiben gehen Anfragen sofort beim Klick hinaus: Die
Praxis löst sie selbst aus, sieht Erfolg oder Fehler direkt, und eine doppelte Anfrage wäre
harmlos – deshalb ohne Warteschlange."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from thanato.anwendung.auftraege import protokolliere, wiedervorlage, wiedervorlage_setzen
from thanato.anwendung.rechnungen import praxis_schnappschuss
from thanato.anwendung.texte import signatur
from thanato.db import bind_mandant
from thanato.domain.anfrage import Fall, Mail, anfragbar_ab, anfrage_mail
from thanato.domain.anschrift import adresse_oder_none
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.versandtermin import ZEITZONE, versandtermin
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.integrationen.mail import Mailer, Nachricht
from thanato.models import (
    AnfrageFaellig,
    Auftrag,
    Beauftragung,
    Benutzer,
    MeldeadresseArt,
    Organisation,
    OrganisationTyp,
    Stammdaten,
)

logger = logging.getLogger(__name__)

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


def _mail(institut: Organisation, auftraege: list[Auftrag], stammdaten: Stammdaten) -> Mail:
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
    return anfrage_mail(faelle, signatur(praxis_schnappschuss(stammdaten)))


def _als_angefragt(
    institut: Organisation,
    auftraege: list[Auftrag],
    benutzer: Benutzer | None,
    stammdaten: Stammdaten,
    heute: date,
) -> None:
    frist = heute + timedelta(days=stammdaten.anfrage_frist_tage)
    for a in auftraege:
        erneut = a.beauftragung == Beauftragung.ANGEFRAGT
        a.beauftragung = Beauftragung.ANGEFRAGT
        wie = "" if benutzer else " (automatisch)"
        protokolliere(
            a,
            benutzer,
            f"{'Erneute ' if erneut else ''}Anfrage zur Beauftragung an {institut.name} "
            f"({institut.email}) gesendet{wie}",
        )
        wiedervorlage_setzen(
            a,
            benutzer,
            Wiedervorlage(frist, f"Antwort von {institut.name} zur Beauftragung abwarten"),
            None,
            heute,
        )


def anfrage_senden(
    db: Session,
    institut: Organisation,
    auftraege: list[Auftrag],
    *,
    stammdaten: Stammdaten | None,
    mailer: Mailer,
    absender: str,
    benutzer: Benutzer,
    heute: date,
) -> None:
    """Von Hand: eine Mail an das Institut mit allen ausgewählten Fällen, sofort. Danach wartet
    jeder Fall mit Wiedervorlage auf die Antwort; geplante automatische Anfragen entfallen."""
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    mail = _mail(institut, auftraege, stammdaten)
    mailer.senden(_nachricht(absender, institut, mail))
    _als_angefragt(institut, auftraege, benutzer, stammdaten, heute)
    db.execute(
        delete(AnfrageFaellig).where(AnfrageFaellig.auftrag_id.in_([a.id for a in auftraege]))
    )


def _nachricht(absender: str, institut: Organisation, mail: Mail) -> Nachricht:
    return Nachricht(
        absender=absender,
        empfaenger=institut.email or "",
        betreff=mail.betreff,
        text=mail.text,
        html=mail.html,
    )


# --- Automatisch planen und senden -----------------------------------------------------------

WIEDERHOLEN_NACH = timedelta(minutes=30)


def anfrage_termin(auftrag: Auftrag, stammdaten: Stammdaten, jetzt: datetime) -> datetime:
    """Werktag, 9 Uhr, sobald der Fall anfragbar ist – dieselbe Regel wie beim Rechnungsversand."""
    return versandtermin(
        auftrag.datum, stammdaten.anfrage_wartezeit_werktage, stammdaten.bundesland, jetzt
    )


def planen(db: Session, auftrag: Auftrag, stammdaten: Stammdaten | None, jetzt: datetime) -> None:
    """Plant die automatische Anfrage (neu) – oder entfernt sie, wenn nichts mehr anzufragen ist."""
    db.flush()
    db.execute(delete(AnfrageFaellig).where(AnfrageFaellig.auftrag_id == auftrag.id))
    if (
        stammdaten is not None
        and stammdaten.anfragen_automatisch
        and auftrag.beauftragung == Beauftragung.OFFEN
        and auftrag.bestattungsinstitut is not None
    ):
        db.add(
            AnfrageFaellig(
                auftrag_id=auftrag.id,
                mandant_id=auftrag.mandant_id,
                faellig_ab=anfrage_termin(auftrag, stammdaten, jetzt),
            )
        )


def alle_planen(db: Session, stammdaten: Stammdaten, jetzt: datetime) -> None:
    """Nach Änderung der Einstellungen: alle offenen Anfragen der Praxis neu planen."""
    for a in db.scalars(select(Auftrag).where(Auftrag.beauftragung == Beauftragung.OFFEN)).unique():
        planen(db, a, stammdaten, jetzt)


def geplante(db: Session) -> dict[uuid.UUID, AnfrageFaellig]:
    """Geplante Anfragen der eigenen Praxis (die Tabelle hat keine RLS – deshalb über die
    sichtbaren Aufträge gefiltert)."""
    sichtbar = select(Auftrag.id)
    return {
        e.auftrag_id: e
        for e in db.scalars(select(AnfrageFaellig).where(AnfrageFaellig.auftrag_id.in_(sichtbar)))
    }


def naechste_anfragen(
    sitzungen: sessionmaker[Session],
    mailer_fuer: Callable[[Session, uuid.UUID], tuple[Mailer, str]],
    uhr: Callable[[], datetime],
) -> bool:
    """Sendet die fälligen Anfragen eines Instituts als eine Mail. Gibt zurück, ob es etwas zu tun
    gab. Ein Absturz mitten im Versand lässt die Fälle als „angefragt“ stehen, ohne dass die Mail
    sicher hinaus ist – vertretbar, die Wiedervorlage erinnert ohnehin (ADR 0010)."""
    jetzt = uhr()
    with sitzungen() as db:
        erster = db.scalars(
            select(AnfrageFaellig)
            .where(AnfrageFaellig.faellig_ab <= jetzt)
            .order_by(AnfrageFaellig.faellig_ab)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if erster is None:
            return False
        mandant_id = erster.mandant_id
        bind_mandant(db, mandant_id)
        stammdaten = db.get(Stammdaten, mandant_id)
        eintraege = list(
            db.scalars(
                select(AnfrageFaellig).where(
                    AnfrageFaellig.mandant_id == mandant_id, AnfrageFaellig.faellig_ab <= jetzt
                )
            )
        )
        auftrag = db.get(Auftrag, erster.auftrag_id)
        if (
            auftrag is None
            or stammdaten is None
            or auftrag.beauftragung != Beauftragung.OFFEN
            or auftrag.bestattungsinstitut is None
        ):
            db.delete(erster)  # nichts (mehr) anzufragen
            db.commit()
            return True
        institut = auftrag.bestattungsinstitut
        gruppe: list[tuple[AnfrageFaellig, Auftrag]] = []
        for e in eintraege:
            a = db.get(Auftrag, e.auftrag_id)
            if (
                a is not None
                and a.bestattungsinstitut_id == institut.id
                and a.beauftragung == Beauftragung.OFFEN
            ):
                gruppe.append((e, a))
        auftraege = [a for _, a in gruppe]
        try:
            mail = _mail(institut, auftraege, stammdaten)
            mailer, absender = mailer_fuer(db, mandant_id)
        except FachlicherFehler as fehler:
            _verschieben([e for e, _ in gruppe], str(fehler), jetzt + timedelta(days=1))
            db.commit()
            return True
        # Vor dem Versand festhalten (höchstens einmal); scheitert er, wird zurückgesetzt
        for e, _ in gruppe:
            db.delete(e)
        _als_angefragt(institut, auftraege, None, stammdaten, jetzt.astimezone(ZEITZONE).date())
        db.commit()
        ids = [a.id for a in auftraege]
        nachricht = _nachricht(absender, institut, mail)

    try:
        mailer.senden(nachricht)
        logger.info("Anfrage zu %d Fall/Fällen automatisch gesendet", len(ids))
    except Exception as fehler:
        logger.warning("Anfrage zur Beauftragung fehlgeschlagen: %s", fehler)
        with sitzungen() as db:
            bind_mandant(db, mandant_id)
            for aid in ids:
                a = db.get(Auftrag, aid)
                if a is None:
                    continue
                a.beauftragung = Beauftragung.OFFEN
                protokolliere(a, None, f"Anfrage an {institut.name} fehlgeschlagen: {fehler}")
                db.add(
                    AnfrageFaellig(
                        auftrag_id=aid,
                        mandant_id=mandant_id,
                        faellig_ab=jetzt + WIEDERHOLEN_NACH,
                        fehler=f"{type(fehler).__name__}: {fehler}"[:500],
                    )
                )
            db.commit()
    return True


def _verschieben(eintraege: list[AnfrageFaellig], fehler: str, bis: datetime) -> None:
    for e in eintraege:
        e.fehler, e.faellig_ab = fehler, bis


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


def bestaetigungen_erfassen(
    institut: Organisation,
    auftraege: list[Auftrag],
    benutzer: Benutzer,
    notiz: str | None,
    heute: date,
) -> None:
    """Eine Antwort-Mail bestätigt oft mehrere Fälle auf einmal. Nur angefragte Fälle dieses
    Instituts – sonst wird nichts geändert. „Nicht beauftragt“ bleibt bewusst eine
    Einzelentscheidung am Auftrag (wohin geht die Rechnung stattdessen?)."""
    if not auftraege:
        raise FachlicherFehler("Bitte mindestens einen Fall auswählen.")
    for a in auftraege:
        if a.bestattungsinstitut_id != institut.id or a.beauftragung != Beauftragung.ANGEFRAGT:
            raise FachlicherFehler(
                f"Auftrag {a.nummer} ist bei {institut.name} nicht angefragt – nichts erfasst."
            )
    for a in auftraege:
        antwort_erfassen(
            a,
            benutzer,
            bestaetigt=True,
            neues_institut=None,
            dort_erfragen=False,
            notiz=notiz,
            heute=heute,
        )
