"""Zahlungseingänge erfassen. Committet nicht – das übernimmt die API-Schicht."""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.buchungen import vormerken
from thanato.anwendung.mahnwesen import offene_mahnschreiben_abbrechen
from thanato.anwendung.rechnungen import markiere_bezahlt
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.geld import formatiere_euro
from thanato.domain.zahlung import zuordnen
from thanato.models import (
    Benutzer,
    Rechnung,
    RechnungStatus,
    Zahlung,
    ZahlungQuelle,
    Zahlungsposten,
)


def zahlung_erfassen(
    db: Session,
    rechnungen: list[Rechnung],
    *,
    eingang_am: date,
    betrag: Decimal,
    benutzer: Benutzer | None,
    zahler: str | None = None,
    verwendungszweck: str | None = None,
    quelle: ZahlungQuelle = ZahlungQuelle.VON_HAND,
    bank_schluessel: str | None = None,
    abweichung_bestaetigt: bool = False,
) -> Zahlung:
    """Ein Zahlungseingang für eine oder mehrere Rechnungen (Sammelzahlung)."""
    if len({r.id for r in rechnungen}) != len(rechnungen):
        raise FachlicherFehler("Eine Rechnung ist doppelt ausgewählt.")
    for r in rechnungen:
        # Auch ausgebuchte: Zahlt doch noch jemand, wird das erfasst.
        if r.status not in (RechnungStatus.OFFEN, RechnungStatus.AUSGEBUCHT):
            raise FachlicherFehler(f"Rechnung {r.nummer} ist nicht offen.")
    zuordnung = zuordnen(betrag, [r.summe for r in rechnungen], abweichung_bestaetigt)

    if bank_schluessel and db.scalar(
        select(Zahlung.id).where(Zahlung.bank_schluessel == bank_schluessel)
    ):
        raise FachlicherFehler("Diese Zahlung aus dem Kontoauszug ist schon übernommen.")
    zahlung = Zahlung(
        bank_schluessel=bank_schluessel,
        eingang_am=eingang_am,
        betrag=betrag,
        zahler=zahler,
        verwendungszweck=verwendungszweck,
        quelle=quelle,
        benutzer_id=benutzer.id if benutzer else None,
        posten=[Zahlungsposten(rechnung_id=r.id, betrag=r.summe) for r in rechnungen],
    )
    db.add(zahlung)

    nummern = " + ".join(r.nummer for r in rechnungen)
    for r in rechnungen:
        markiere_bezahlt(r, benutzer, eingang_am)
        offene_mahnschreiben_abbrechen(db, r)
        if len(rechnungen) > 1:
            protokolliere(
                r.auftrag,
                benutzer,
                f"Sammelzahlung {formatiere_euro(betrag)} € vom {eingang_am:%d.%m.%Y} "
                f"für {nummern}",
            )
        if zuordnung.differenz:
            protokolliere(
                r.auftrag,
                benutzer,
                f"Zahlungseingang {formatiere_euro(betrag)} € weicht um "
                f"{formatiere_euro(zuordnung.differenz)} € von der Rechnungssumme ab (bestätigt)",
            )
    vormerken(db, zahlung, datetime.now(UTC))
    return zahlung
