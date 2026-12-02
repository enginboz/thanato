import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import Field

from thanato.anwendung import mahnwesen
from thanato.anwendung import rechnungen as rechnungslogik
from thanato.anwendung.zahlungen import zahlung_erfassen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, Text
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.models import (
    BuchungStatus,
    Rechnung,
    RechnungStatus,
    Versandweg,
    ZahlungQuelle,
)
from thanato.pdf import rechnung_dokument

router = APIRouter(prefix="/rechnungen", tags=["rechnungen"])


class PositionDaten(Modell):
    kurz: str
    beschreibung: str
    betrag: Decimal


class ZahlungKurz(Modell):
    id: uuid.UUID
    eingang_am: date
    betrag: Decimal
    zahler: str | None
    quelle: ZahlungQuelle
    rechnungsnummern: list[str] = Field(description="Bei Sammelzahlungen alle beglichenen")
    buchung: BuchungStatus
    buchung_fehler: str | None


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
    versendet_am: datetime | None
    versandweg: Versandweg | None
    bezahlt_am: date | None
    storniert_am: date | None
    storno_grund: str | None
    ausgebucht_am: date | None
    ausbuchungsgrund: str | None
    mahnpause: bool
    zahlungen: list[ZahlungKurz]


class Bezahlt(Modell):
    am: date


class Storno(Modell):
    grund: Text = Field(max_length=500)
    am: date | None = None


class Ausbuchen(Modell):
    grund: Text = Field(max_length=500)


class Mahnpause(Modell):
    pausiert: bool
    wiedervorlage_am: date | None = Field(
        default=None, description="Pflicht beim Pausieren: wann der Fall wieder vorgelegt wird"
    )
    notiz: Text | None = Field(default=None, max_length=500)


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
        rechnung_dokument(rechnung),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Rechnung_{rechnung.nummer}.pdf"'},
    )


@router.post("/{rid}/bezahlt", responses={409: {"model": Meldung}})
def bezahlt(
    rid: uuid.UUID, eingabe: Bezahlt, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    """Kurzform: Zahlung über genau die Rechnungssumme (sonst POST /zahlungen)."""
    rechnung = _lade(db, rid)
    try:
        zahlung_erfassen(
            db, [rechnung], eingang_am=eingabe.am, betrag=rechnung.summe, benutzer=benutzer
        )
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    db.refresh(rechnung)
    return RechnungDaten.model_validate(rechnung)


@router.post("/{rid}/storno", responses={409: {"model": Meldung}})
def storno(
    rid: uuid.UUID, eingabe: Storno, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    rechnung = _lade(db, rid)
    try:
        rechnungslogik.storniere(rechnung, benutzer, eingabe.grund, eingabe.am or zeit.heute())
        mahnwesen.offene_mahnschreiben_abbrechen(db, rechnung)
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RechnungDaten.model_validate(rechnung)


@router.post("/{rid}/ausbuchen", responses={409: {"model": Meldung}})
def ausbuchen(
    rid: uuid.UUID, eingabe: Ausbuchen, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    """Forderung als uneinbringlich ausbuchen. Eine spätere Zahlung lässt sich weiter erfassen."""
    rechnung = _lade(db, rid)
    try:
        mahnwesen.ausbuchen(db, rechnung, benutzer, eingabe.grund, zeit.heute())
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RechnungDaten.model_validate(rechnung)


@router.post("/{rid}/mahnpause", responses={409: {"model": Meldung}})
def mahnpause(
    rid: uuid.UUID, eingabe: Mahnpause, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    """Mahnen pausieren (z. B. Ratenzahlung vereinbart) – nur mit Wiedervorlage – oder wieder
    aufnehmen."""
    rechnung = _lade(db, rid)
    wv = (
        Wiedervorlage(eingabe.wiedervorlage_am, eingabe.notiz or None)
        if eingabe.wiedervorlage_am
        else None
    )
    try:
        mahnwesen.mahnpause_setzen(db, rechnung, benutzer, eingabe.pausiert, wv, zeit.heute())
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return RechnungDaten.model_validate(rechnung)
