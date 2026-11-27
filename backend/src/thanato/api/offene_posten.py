import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select

from thanato.anwendung import mahnwesen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Modell
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.mahnwesen import Mahnstufe
from thanato.domain.versandtermin import ZEITZONE
from thanato.domain.zahlungsziel import Zustellweg, zahlungsstand
from thanato.models import Rechnung, RechnungStatus, Stammdaten, Versandauftrag, Versandweg

router = APIRouter(prefix="/offene-posten", tags=["offene-posten"])

Stufe = Literal["zahlungserinnerung", "mahnung"]


def _stufe(wert: int) -> Stufe:
    return "zahlungserinnerung" if wert == Mahnstufe.ZAHLUNGSERINNERUNG else "mahnung"


class Mahnschreiben(Modell):
    versand_id: uuid.UUID
    stufe: Stufe
    weg: Versandweg
    am: date | None = Field(description="Versanddatum; leer, solange nicht versendet")
    geplant_fuer: datetime = Field(description="E-Mail: geplanter Versand; Brief: Freigabe")
    frist: date | None


class MahnungStand(Modell):
    stufe: int = Field(description="0: noch nicht gemahnt, 1: erinnert, 2: gemahnt")
    naechste: Stufe | None
    naechste_ab: date | None
    faellig: bool = Field(description="Nächste Stufe kann jetzt freigegeben werden")
    ausgeschoepft: bool = Field(description="Alle Stufen durch, Frist abgelaufen")
    automatisch: bool = Field(description="Nur Angehörige werden automatisch gemahnt")
    pausiert: bool
    laufend: Mahnschreiben | None = Field(description="Freigegeben, noch nicht versendet")
    zuletzt: Mahnschreiben | None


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
    mahnung: MahnungStand


class OffenePosten(Modell):
    anzahl: int
    summe: Decimal
    anzahl_ueberfaellig: int
    summe_ueberfaellig: Decimal
    anzahl_mahnung_faellig: int
    posten: list[Posten]


class MahnFreigabe(Modell):
    rechnung_ids: list[uuid.UUID] = Field(min_length=1)


class MahnErgebnis(Modell):
    rechnung_id: uuid.UUID
    ok: bool
    meldung: str


def _empfaenger(zeilen: list[str]) -> str:
    if zeilen and zeilen[0] == "Zur Weiterleitung an die Angehörigen" and len(zeilen) > 1:
        return zeilen[1]
    return zeilen[0] if zeilen else "–"


def mahnschreiben(va: Versandauftrag | None) -> Mahnschreiben | None:
    if va is None or va.mahnstufe is None:
        return None
    return Mahnschreiben(
        versand_id=va.id,
        stufe=_stufe(va.mahnstufe),
        weg=va.weg,
        am=va.gesendet_am.astimezone(ZEITZONE).date() if va.gesendet_am else None,
        geplant_fuer=va.geplant_fuer,
        frist=va.frist,
    )


def mahnung_stand(rechnung: Rechnung, stammdaten: Stammdaten | None, heute: date) -> MahnungStand:
    info = mahnwesen.mahn_info(rechnung, stammdaten, heute)
    s = info.stand
    return MahnungStand(
        stufe=s.stufe,
        naechste=_stufe(s.naechste) if s.naechste else None,
        naechste_ab=s.naechste_ab,
        faellig=info.freigabe_moeglich,
        ausgeschoepft=s.ausgeschoepft,
        automatisch=info.automatisch,
        pausiert=rechnung.mahnpause,
        laufend=mahnschreiben(info.laufend),
        zuletzt=mahnschreiben(info.letzte),
    )


def tage_ueberfaellig(rechnung: Rechnung, heute: date) -> int:
    if rechnung.versendet_am is None or rechnung.versandweg is None:
        raise ValueError("Nur versendete Rechnungen sind offene Posten")
    versendet = rechnung.versendet_am.astimezone(ZEITZONE).date()
    return zahlungsstand(versendet, Zustellweg(rechnung.versandweg.value), heute).tage_ueberfaellig


def posten(rechnung: Rechnung, stammdaten: Stammdaten | None, heute: date) -> Posten:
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
        mahnung=mahnung_stand(rechnung, stammdaten, heute),
    )


@router.get("")
def offene_posten(benutzer: AktuellerBenutzer, db: DbSession) -> OffenePosten:
    """Versendete, noch nicht bezahlte Rechnungen – älteste zuerst."""
    heute = zeit.heute()
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    rechnungen = db.scalars(
        select(Rechnung)
        .where(Rechnung.status == RechnungStatus.OFFEN, Rechnung.versendet_am.is_not(None))
        .order_by(Rechnung.versendet_am)
    ).unique()
    alle = [posten(r, stammdaten, heute) for r in rechnungen]
    ueberfaellig = [p for p in alle if p.tage_ueberfaellig > 0]
    return OffenePosten(
        anzahl=len(alle),
        summe=sum((p.summe for p in alle), Decimal("0")),
        anzahl_ueberfaellig=len(ueberfaellig),
        summe_ueberfaellig=sum((p.summe for p in ueberfaellig), Decimal("0")),
        anzahl_mahnung_faellig=sum(1 for p in alle if p.mahnung.faellig),
        posten=alle,
    )


@router.post("/mahnungen")
def mahnungen_freigeben(
    eingabe: MahnFreigabe, benutzer: AktuellerBenutzer, db: DbSession
) -> list[MahnErgebnis]:
    """Gibt die jeweils fällige Mahnstufe frei – E-Mails gehen sofort hinaus, Briefe in die
    Druckliste. Jede Rechnung für sich: Ein Fehler hält die anderen nicht auf."""
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    jetzt = datetime.now(UTC)
    ergebnisse: list[MahnErgebnis] = []
    for rid in eingabe.rechnung_ids:
        rechnung = db.get(Rechnung, rid)
        if rechnung is None:
            ergebnisse.append(MahnErgebnis(rechnung_id=rid, ok=False, meldung="nicht gefunden"))
            continue
        try:
            with db.begin_nested():
                va = mahnwesen.mahnung_freigeben(db, rechnung, stammdaten, benutzer, jetzt)
            art = Mahnstufe(va.mahnstufe or 1).bezeichnung
            termin = va.geplant_fuer.astimezone(ZEITZONE)
            ziel = (
                f"geht am {termin:%d.%m.%Y} um 9 Uhr per E-Mail hinaus"
                if va.weg == Versandweg.EMAIL
                else "liegt in der Druckliste"
            )
            meldung = f"{rechnung.nummer}: {art} {ziel}"
            ergebnisse.append(MahnErgebnis(rechnung_id=rid, ok=True, meldung=meldung))
        except FachlicherFehler as e:
            db.expire(rechnung)
            ergebnisse.append(MahnErgebnis(rechnung_id=rid, ok=False, meldung=str(e)))
    db.commit()
    return ergebnisse
