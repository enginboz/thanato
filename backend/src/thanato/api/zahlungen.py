import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import Field
from sqlalchemy import select

from thanato.anwendung.buchungen import erneut_buchen
from thanato.anwendung.zahlungen import zahlung_erfassen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, OptText
from thanato.domain.fehler import FachlicherFehler
from thanato.models import BuchungStatus, Rechnung, Zahlung, ZahlungQuelle

router = APIRouter(prefix="/zahlungen", tags=["zahlungen"])


class ZahlungEingabe(Modell):
    rechnung_ids: list[uuid.UUID] = Field(min_length=1, description="Mehrere = Sammelzahlung")
    eingang_am: date
    betrag: Decimal = Field(gt=0, decimal_places=2)
    zahler: OptText = Field(default=None, max_length=200)
    abweichung_bestaetigt: bool = Field(
        default=False, description="Betrag weicht von der Summe der Rechnungen ab – gewollt"
    )


class ZahlungDaten(Modell):
    id: uuid.UUID
    eingang_am: date
    betrag: Decimal
    zahler: str | None
    verwendungszweck: str | None
    quelle: ZahlungQuelle
    rechnungsnummern: list[str]
    buchung: BuchungStatus
    buchung_fehler: str | None


class ErneutBuchen(Modell):
    zahlung_ids: list[uuid.UUID] | None = Field(
        default=None, description="Leer = alle fehlgeschlagenen"
    )


@router.get("")
def liste(
    _b: AktuellerBenutzer,
    db: DbSession,
    buchung: BuchungStatus | None = None,
) -> list[ZahlungDaten]:
    """Zahlungen, neueste zuerst – etwa die, deren Buchung fehlgeschlagen ist."""
    abfrage = select(Zahlung).order_by(Zahlung.eingang_am.desc(), Zahlung.erstellt_am.desc())
    if buchung is not None:
        abfrage = abfrage.where(Zahlung.buchung == buchung)
    return [ZahlungDaten.model_validate(z) for z in db.scalars(abfrage).unique()]


@router.post("/erneut-buchen")
def erneut(eingabe: ErneutBuchen, _b: AktuellerBenutzer, db: DbSession) -> Meldung:
    """Fehlgeschlagene Buchungen erneut vormerken – etwa nachdem die Kategorie angelegt ist."""
    abfrage = select(Zahlung).where(Zahlung.buchung == BuchungStatus.FEHLGESCHLAGEN)
    if eingabe.zahlung_ids is not None:
        abfrage = select(Zahlung).where(Zahlung.id.in_(eingabe.zahlung_ids))
    anzahl = erneut_buchen(db, list(db.scalars(abfrage).unique()), datetime.now(UTC))
    db.commit()
    return Meldung(detail=f"{anzahl} Buchung(en) erneut vorgemerkt.")


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: {"model": Meldung}})
def erfassen(eingabe: ZahlungEingabe, benutzer: AktuellerBenutzer, db: DbSession) -> ZahlungDaten:
    """Zahlungseingang für eine oder mehrere Rechnungen."""
    if eingabe.eingang_am > date.today():
        raise HTTPException(status.HTTP_409_CONFLICT, "Der Zahlungseingang liegt in der Zukunft.")
    rechnungen = []
    for rid in eingabe.rechnung_ids:
        r = db.get(Rechnung, rid)  # RLS: fremde Rechnungen gibt es schlicht nicht
        if r is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
        rechnungen.append(r)
    try:
        zahlung = zahlung_erfassen(
            db,
            rechnungen,
            eingang_am=eingabe.eingang_am,
            betrag=eingabe.betrag,
            benutzer=benutzer,
            zahler=eingabe.zahler or None,
            abweichung_bestaetigt=eingabe.abweichung_bestaetigt,
        )
        db.flush()
    except FachlicherFehler as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return ZahlungDaten.model_validate(zahlung)
