"""Zahlungseingänge in der Buchhaltung (Actual) buchen – über eine Warteschlange und den Worker,
damit das Erfassen einer Zahlung nie auf die Buchhaltung warten muss (ADR 0009).

Ablauf wie beim Versand (ADR 0006): Die Zahlung wird mit „ausstehend“ vorgemerkt, der Worker bucht.
Höchstens einmal: Jede Buchung trägt die Kennung der Zahlung; gibt es sie in Actual schon, wird
nicht erneut gebucht. Scheitert die Buchung (etwa weil die Kategorie fürs neue Jahr fehlt), bleibt
die Zahlung bestehen und lässt sich nach der Korrektur erneut buchen.
"""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from thanato.db import bind_mandant
from thanato.domain.buchung import Anteil, aufteilen, pruefe_anteile, vermerk
from thanato.integrationen.buchhaltung import ActualBuchhaltung, Buchhaltung, Buchung, BuchungFehler
from thanato.models import ActualEinstellungen, BuchungFaellig, BuchungStatus, Zahlung
from thanato.security import entschluesseln

logger = logging.getLogger(__name__)

BuchhaltungFuer = Callable[[ActualEinstellungen], Buchhaltung]


def anteile(e: ActualEinstellungen) -> list[Anteil]:
    return [Anteil(a["kategorie"], Decimal(str(a["prozent"]))) for a in e.aufteilung]


def kategorien(e: ActualEinstellungen, datum: date) -> list[str]:
    """Alle Kategorien, die eine Buchung an diesem Tag braucht (aufgelöste Namen)."""
    return [t.kategorie for t in aufteilen(Decimal("100"), anteile(e), e.rest_kategorie, datum)]


def buchhaltung_fuer(e: ActualEinstellungen) -> Buchhaltung:
    return ActualBuchhaltung(
        server_url=e.server_url,
        passwort=entschluesseln(e.passwort_verschluesselt),
        datei=e.datei,
        datei_passwort=(
            entschluesseln(e.datei_passwort_verschluesselt)
            if e.datei_passwort_verschluesselt
            else None
        ),
    )


def buchung_fuer(zahlung: Zahlung, e: ActualEinstellungen) -> Buchung:
    pruefe_anteile(anteile(e))
    return Buchung(
        kennung=f"thanato-{zahlung.id}",
        datum=zahlung.eingang_am,
        konto=e.konto,
        empfaenger=e.empfaenger,
        vermerk=vermerk(zahlung.rechnungsnummern),
        teile=aufteilen(zahlung.betrag, anteile(e), e.rest_kategorie, zahlung.eingang_am),
    )


def vormerken(db: Session, zahlung: Zahlung, jetzt: datetime) -> None:
    """Merkt die Zahlung zum Buchen vor – nur, wenn die Buchhaltung eingerichtet und aktiv ist."""
    db.flush()  # Zahlung braucht ID und Mandant
    e = db.get(ActualEinstellungen, zahlung.mandant_id)
    if e is None or not e.aktiv:
        zahlung.buchung = BuchungStatus.KEINE
        return
    zahlung.buchung = BuchungStatus.AUSSTEHEND
    zahlung.buchung_fehler = None
    db.execute(delete(BuchungFaellig).where(BuchungFaellig.zahlung_id == zahlung.id))
    db.add(BuchungFaellig(zahlung_id=zahlung.id, mandant_id=zahlung.mandant_id, faellig_ab=jetzt))


def naechste_buchung(
    sitzungen: sessionmaker[Session],
    fuer: BuchhaltungFuer = buchhaltung_fuer,
    uhr: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> bool:
    """Bucht höchstens eine fällige Zahlung. Gibt zurück, ob es etwas zu tun gab."""
    with sitzungen() as db:
        eintrag = db.scalars(
            select(BuchungFaellig)
            .where(BuchungFaellig.faellig_ab <= uhr())
            .order_by(BuchungFaellig.faellig_ab)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if eintrag is None:
            return False
        zahlung_id, mandant_id = eintrag.zahlung_id, eintrag.mandant_id
        db.delete(eintrag)  # Ein Absturz danach lässt „ausstehend“ stehen – erneut buchen hilft
        bind_mandant(db, mandant_id)
        zahlung = db.get(Zahlung, zahlung_id)
        e = db.get(ActualEinstellungen, mandant_id)
        if zahlung is None or zahlung.buchung != BuchungStatus.AUSSTEHEND or e is None:
            db.commit()
            return True
        try:
            buchung = buchung_fuer(zahlung, e)
            buchhaltung = fuer(e)
        except Exception as vorbereitung:
            _ergebnis(zahlung, vorbereitung, uhr())
            db.commit()
            return True
        db.commit()

    fehler: Exception | None = None
    try:
        buchhaltung.buchen(buchung)
    except Exception as e2:
        fehler = e2

    with sitzungen() as db:
        bind_mandant(db, mandant_id)
        zahlung = db.get(Zahlung, zahlung_id)
        if zahlung is not None:
            _ergebnis(zahlung, fehler, uhr())
            db.commit()
    return True


def _ergebnis(zahlung: Zahlung, fehler: Exception | None, jetzt: datetime) -> None:
    if fehler is None:
        zahlung.buchung, zahlung.buchung_fehler, zahlung.gebucht_am = (
            BuchungStatus.GEBUCHT, None, jetzt,
        )  # fmt: skip
        return
    meldung = (
        str(fehler) if isinstance(fehler, BuchungFehler) else f"{type(fehler).__name__}: {fehler}"
    )
    logger.warning("Buchung der Zahlung %s fehlgeschlagen: %s", zahlung.id, meldung)
    zahlung.buchung, zahlung.buchung_fehler = BuchungStatus.FEHLGESCHLAGEN, meldung[:1000]


def erneut_buchen(db: Session, zahlungen: list[Zahlung], jetzt: datetime) -> int:
    """Fehlgeschlagene (oder hängengebliebene) Buchungen erneut vormerken."""
    anzahl = 0
    for z in zahlungen:
        if z.buchung in (BuchungStatus.FEHLGESCHLAGEN, BuchungStatus.AUSSTEHEND):
            vormerken(db, z, jetzt)
            anzahl += z.buchung == BuchungStatus.AUSSTEHEND
    return anzahl
