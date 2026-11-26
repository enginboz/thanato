import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import Field

from thanato.anwendung import rechnungen as rechnungslogik
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, Text
from thanato.domain.fehler import FachlicherFehler
from thanato.models import Rechnung, RechnungStatus
from thanato.pdf import rechnung_pdf

router = APIRouter(prefix="/rechnungen", tags=["rechnungen"])


class PositionDaten(Modell):
    kurz: str
    beschreibung: str
    betrag: Decimal


class RechnungDaten(Modell):
    id: uuid.UUID
    nummer: str
    version: int
    rechnungsdatum: date
    gebuehrenordnung: str
    summe: Decimal
    status: RechnungStatus
    empfaenger_zeilen: list[str]
    positionen: list[PositionDaten]
    bezahlt_am: date | None
    storniert_am: date | None
    storno_grund: str | None


class Bezahlt(Modell):
    am: date


class Storno(Modell):
    grund: Text = Field(max_length=500)
    am: date | None = None


def _lade(db: DbSession, rid: uuid.UUID) -> Rechnung:
    rechnung = db.get(Rechnung, rid)
    if rechnung is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
    return rechnung


@router.get("/{rid}")
def lesen(rid: uuid.UUID, _b: AktuellerBenutzer, db: DbSession) -> RechnungDaten:
    return RechnungDaten.model_validate(_lade(db, rid))


@router.get(
    "/{rid}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}}
)
def pdf(rid: uuid.UUID, _b: AktuellerBenutzer, db: DbSession) -> Response:
    rechnung = _lade(db, rid)
    return Response(
        rechnung_pdf(rechnung),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Rechnung_{rechnung.nummer}.pdf"'},
    )


@router.post("/{rid}/bezahlt", responses={409: {"model": Meldung}})
def bezahlt(
    rid: uuid.UUID, eingabe: Bezahlt, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    rechnung = _lade(db, rid)
    try:
        rechnungslogik.markiere_bezahlt(rechnung, benutzer, eingabe.am)
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RechnungDaten.model_validate(rechnung)


@router.post("/{rid}/storno", responses={409: {"model": Meldung}})
def storno(
    rid: uuid.UUID, eingabe: Storno, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    rechnung = _lade(db, rid)
    try:
        rechnungslogik.storniere(rechnung, benutzer, eingabe.grund, eingabe.am or date.today())
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RechnungDaten.model_validate(rechnung)
