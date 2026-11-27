import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import Field

from thanato.anwendung.zahlungen import zahlung_erfassen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, OptText
from thanato.domain.fehler import FachlicherFehler
from thanato.models import Rechnung, ZahlungQuelle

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
