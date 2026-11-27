"""Versand-Worker: verschickt fällige E-Mails (ADR 0006).

Drei Phasen, damit nie eine E-Mail doppelt hinausgeht:
  1. Eintrag sperren (SKIP LOCKED), als „in Arbeit“ markieren, Frist setzen – commit.
  2. Senden – ohne offene Datenbanktransaktion.
  3. Ergebnis festhalten – commit.
Bricht der Prozess zwischen 1 und 3 ab, ist ungewiss, ob die E-Mail draußen ist. Nach Ablauf der
Frist wird der Versand deshalb als „unklar“ markiert und nicht automatisch wiederholt.

Der Worker nutzt dieselbe eingeschränkte Datenbankrolle wie die API: Die Warteschlange
(versand_faellig) enthält nur IDs, alle Inhalte lädt er im Kontext des jeweiligen Mandanten.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from thanato.anwendung.anfragen import naechste_anfragen
from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.buchungen import naechste_buchung
from thanato.anwendung.versand import als_versendet_erfassen, bezeichnung, versendet_pdf
from thanato.config import get_settings
from thanato.db import bind_mandant
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.mahnwesen import Mahnstufe
from thanato.integrationen.mail import FakeMailer, Mailer, Nachricht, SmtpMailer
from thanato.models import (
    MailEinstellungen,
    Stammdaten,
    Versandauftrag,
    VersandFaellig,
    VersandStatus,
)
from thanato.security import entschluesseln

logger = logging.getLogger(__name__)

WIEDERHOLUNGEN = (
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(hours=6),
)
FRIST_IN_ARBEIT = timedelta(minutes=15)

MailerFuer = Callable[[Session, uuid.UUID], tuple[Mailer, str]]
Uhr = Callable[[], datetime]

_fake_mailer = FakeMailer()


def jetzt_utc() -> datetime:
    return datetime.now(UTC)


def mailer_fuer(db: Session, mandant_id: uuid.UUID) -> tuple[Mailer, str]:
    """Mailer und Absenderadresse der Praxis. Im Fake-Modus wird nie wirklich versendet."""
    if get_settings().mailversand == "fake":
        stammdaten = db.get(Stammdaten, mandant_id)
        return _fake_mailer, (
            stammdaten.email if stammdaten and stammdaten.email else "praxis@thanato.example"
        )
    e = db.get(MailEinstellungen, mandant_id)
    if e is None:
        raise FachlicherFehler("Der E-Mail-Versand ist für diese Praxis nicht eingerichtet.")
    mailer = SmtpMailer(
        host=e.smtp_host,
        port=e.smtp_port,
        tls=e.tls,
        zertifikat_pruefen=e.zertifikat_pruefen,
        benutzer=e.benutzer,
        passwort=entschluesseln(e.passwort_verschluesselt),
    )
    return mailer, e.absender


def _fehlschlag(
    db: Session, va: Versandauftrag, eintrag: VersandFaellig, fehler: Exception, jetzt: datetime
) -> None:
    """Fehlschlag festhalten. Der Warteschlangen-Eintrag wird weiterverwendet, nicht gelöscht und
    neu angelegt: Bei gleichem Schlüssel würde SQLAlchemy daraus ein UPDATE nur der gesetzten
    Felder machen – „in Arbeit“ bliebe stehen und die Wiederholung ginge verloren."""
    va.letzter_fehler = f"{type(fehler).__name__}: {fehler}"[:1000]
    if va.versuche <= len(WIEDERHOLUNGEN):
        va.status = VersandStatus.GEPLANT
        naechster = jetzt + WIEDERHOLUNGEN[va.versuche - 1]
        eintrag.in_arbeit = False
        eintrag.faellig_ab = naechster
        logger.warning(
            "Versand %s fehlgeschlagen (Versuch %d), nächster Versuch %s",
            va.id,
            va.versuche,
            naechster,
        )
    else:
        db.delete(eintrag)
        va.status = VersandStatus.FEHLGESCHLAGEN
        protokolliere(
            va.auftrag,
            None,
            f"Versand fehlgeschlagen: {bezeichnung(va)} nach {va.versuche} Versuchen – "
            f"{va.letzter_fehler}",
        )
        logger.error("Versand %s endgültig fehlgeschlagen", va.id)


def naechsten_abarbeiten(
    sitzungen: sessionmaker[Session], mailer_fuer: MailerFuer = mailer_fuer, uhr: Uhr = jetzt_utc
) -> bool:
    """Arbeitet höchstens einen fälligen Eintrag ab. Gibt zurück, ob es etwas zu tun gab."""
    # Phase 1
    with sitzungen() as db:
        eintrag = db.scalar(
            select(VersandFaellig)
            .where(VersandFaellig.faellig_ab <= uhr())
            .order_by(VersandFaellig.faellig_ab)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if eintrag is None:
            return False
        mandant_id, va_id = eintrag.mandant_id, eintrag.versandauftrag_id
        bind_mandant(db, mandant_id)
        va = db.get(Versandauftrag, va_id)

        if eintrag.in_arbeit:  # Frist abgelaufen: Ausgang ungewiss
            db.delete(eintrag)
            if va is not None and va.status == VersandStatus.IN_ARBEIT:
                va.status = VersandStatus.UNKLAR
                va.letzter_fehler = (
                    "Versand wurde unterbrochen – bitte prüfen, ob die E-Mail angekommen ist."
                )
                protokolliere(va.auftrag, None, f"Versand unklar: {bezeichnung(va)}")
            db.commit()
            return True

        if va is None or va.status != VersandStatus.GEPLANT:
            db.delete(eintrag)
            db.commit()
            return True

        va.status = VersandStatus.IN_ARBEIT
        va.versuche += 1
        try:
            mailer, absender = mailer_fuer(db, mandant_id)
            if va.rechnung is None:
                raise FachlicherFehler("E-Mail-Versand ohne Rechnung")  # pragma: no cover
            pdf = versendet_pdf(va)
            dateiname = (
                f"{Mahnstufe(va.mahnstufe).bezeichnung}_{va.rechnungsnummer}.pdf"
                if va.mahnstufe is not None and va.rechnung.uebernommen
                else f"Rechnung_{va.rechnungsnummer}.pdf"
            )
            nachricht = Nachricht(
                absender=absender,
                empfaenger=va.empfaenger_email or "",
                betreff=va.betreff,
                text=va.text,
                anhaenge=[(dateiname, pdf)],
            )
        except Exception as e:  # Vorbereitung gescheitert: nichts wurde versendet
            _fehlschlag(db, va, eintrag, e, uhr())
            db.commit()
            return True
        eintrag.in_arbeit = True
        eintrag.faellig_ab = uhr() + FRIST_IN_ARBEIT
        db.commit()

    # Phase 2
    fehler: Exception | None = None
    message_id: str | None = None
    try:
        message_id = mailer.senden(nachricht)
    except Exception as e:
        fehler = e

    # Phase 3
    with sitzungen() as db:
        bind_mandant(db, mandant_id)
        va = db.get(Versandauftrag, va_id)
        if va is None:  # pragma: no cover – Versandaufträge werden nicht gelöscht
            return True
        if fehler is None:
            als_versendet_erfassen(db, va, None, uhr(), message_id=message_id, pdf=pdf)
        else:
            eintrag = db.get(VersandFaellig, va_id)
            if eintrag is None:  # pragma: no cover – wird nur vom Worker selbst gelöscht
                eintrag = VersandFaellig(versandauftrag_id=va_id, mandant_id=mandant_id)
                db.add(eintrag)
            _fehlschlag(db, va, eintrag, fehler, uhr())
        db.commit()
    return True


def laufen(
    sitzungen: sessionmaker[Session], stopp: threading.Event, intervall_s: float = 15.0
) -> None:
    """Endlosschleife des Worker-Prozesses; endet sauber, wenn `stopp` gesetzt wird."""
    logger.info("Versand-Worker gestartet (Modus: %s)", get_settings().mailversand)
    while not stopp.is_set():
        try:
            while naechsten_abarbeiten(sitzungen) and not stopp.is_set():
                pass
        except Exception:
            logger.exception("Fehler im Versand-Worker")
        try:
            while naechste_buchung(sitzungen) and not stopp.is_set():
                pass
        except Exception:
            logger.exception("Fehler beim Buchen")
        try:
            while naechste_anfragen(sitzungen, mailer_fuer, jetzt_utc) and not stopp.is_set():
                pass
        except Exception:
            logger.exception("Fehler bei Anfragen an Institute")
        stopp.wait(intervall_s)
    logger.info("Versand-Worker beendet")
