import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import select

from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Modell
from thanato.domain.versandtermin import ZEITZONE
from thanato.domain.zahlungsziel import Zustellweg, zahlungsstand
from thanato.models import Rechnung, RechnungStatus, Versandweg

router = APIRouter(prefix="/offene-posten", tags=["offene-posten"])


class Posten(Modell):
    rechnung_id: uuid.UUID
    auftrag_id: uuid.UUID
    auftragsnummer: int
    rechnungsnummer: str
    verstorbene: str
    empfaenger: str
    empfaenger_email: str | None
    weg: Versandweg
    versendet_am: date
    faellig_am: date
    tage_seit_versand: int
    tage_ueberfaellig: int
    summe: Decimal


class OffenePosten(Modell):
    anzahl: int
    summe: Decimal
    anzahl_ueberfaellig: int
    summe_ueberfaellig: Decimal
    posten: list[Posten]


def _empfaenger(zeilen: list[str]) -> str:
    if zeilen and zeilen[0] == "Zur Weiterleitung an die Angehörigen" and len(zeilen) > 1:
        return zeilen[1]
    return zeilen[0] if zeilen else "–"


def posten(rechnung: Rechnung, heute: date) -> Posten:
    if rechnung.versendet_am is None or rechnung.versandweg is None:
        raise ValueError("Nur versendete Rechnungen sind offene Posten")
    versendet = rechnung.versendet_am.astimezone(ZEITZONE).date()
    stand = zahlungsstand(versendet, Zustellweg(rechnung.versandweg.value), heute)
    a = rechnung.auftrag
    return Posten(
        rechnung_id=rechnung.id,
        auftrag_id=a.id,
        auftragsnummer=a.nummer,
        rechnungsnummer=rechnung.nummer,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        empfaenger=_empfaenger(rechnung.empfaenger_zeilen),
        empfaenger_email=rechnung.empfaenger_email,
        weg=rechnung.versandweg,
        versendet_am=versendet,
        faellig_am=stand.faellig_am,
        tage_seit_versand=stand.tage_seit_versand,
        tage_ueberfaellig=stand.tage_ueberfaellig,
        summe=rechnung.summe,
    )


@router.get("")
def offene_posten(_b: AktuellerBenutzer, db: DbSession) -> OffenePosten:
    """Versendete, noch nicht bezahlte Rechnungen – älteste zuerst."""
    heute = date.today()
    rechnungen = db.scalars(
        select(Rechnung)
        .where(Rechnung.status == RechnungStatus.OFFEN, Rechnung.versendet_am.is_not(None))
        .order_by(Rechnung.versendet_am)
    ).unique()
    alle = [posten(r, heute) for r in rechnungen]
    ueberfaellig = [p for p in alle if p.tage_ueberfaellig > 0]
    return OffenePosten(
        anzahl=len(alle),
        summe=sum((p.summe for p in alle), Decimal("0")),
        anzahl_ueberfaellig=len(ueberfaellig),
        summe_ueberfaellig=sum((p.summe for p in ueberfaellig), Decimal("0")),
        posten=alle,
    )
