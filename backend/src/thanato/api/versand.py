import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import object_session

from thanato.anwendung import rechnungen as rechnungslogik
from thanato.anwendung import versand as versandlogik
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell
from thanato.domain import zeit
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.gebuehren import summe
from thanato.domain.status import AuftragStatus
from thanato.models import (
    Auftrag,
    FahrstreckeQuelle,
    Stammdaten,
    Versandauftrag,
    VersandStatus,
    Versandweg,
)

router = APIRouter(prefix="/versand", tags=["versand"])


def jetzt() -> datetime:
    return datetime.now(UTC)


# --- Schemas -------------------------------------------------------------------------------


class Bereit(Modell):
    """Ein Auftrag, der freigegeben werden kann – oder der Grund, warum (noch) nicht."""

    auftrag_id: uuid.UUID
    auftragsnummer: int
    datum: date
    verstorbene: str
    empfaenger: str | None
    weg: Versandweg | None
    summe: Decimal | None
    termin: datetime | None = Field(
        description="Nur E-Mail; Briefe kommen sofort in die Druckliste"
    )
    warnungen: list[str]
    hindernis: str | None


class Versand(Modell):
    id: uuid.UUID
    auftrag_id: uuid.UUID
    auftragsnummer: int
    verstorbene: str
    rechnungsnummer: str
    mahnstufe: int | None = Field(description="Leer: Rechnung. 1: Zahlungserinnerung, 2: Mahnung")
    frist: date | None = Field(description="Mahnschreiben: neue Zahlungsfrist")
    summe: Decimal
    weg: Versandweg
    empfaenger: list[str]
    empfaenger_email: str | None
    geplant_fuer: datetime
    faellig: bool
    leichenschau: date
    gedruckt_am: datetime | None = Field(description="Brief: Zeitpunkt des ersten Drucks")
    status: VersandStatus
    versuche: int
    letzter_fehler: str | None
    gesendet_am: datetime | None
    betreff: str
    text: str


class Uebersicht(Modell):
    bereit: list[Bereit]
    geplant: list[Versand]
    zu_drucken: list[Versand]
    probleme: list[Versand]
    versendet: list[Versand]


class Freigabe(Modell):
    auftrag_ids: list[uuid.UUID] = Field(min_length=1)
    sofort: bool = False


class FreigabeErgebnis(Modell):
    auftrag_id: uuid.UUID
    ok: bool
    meldung: str


class Auswahl(Modell):
    versand_ids: list[uuid.UUID] = Field(min_length=1)


# --- Abbildung -----------------------------------------------------------------------------


def _aktueller_stand(va: Versandauftrag) -> tuple[Decimal, list[str]]:
    """Betrag und Anschrift: aus der Rechnung – bei noch nicht gedruckten Briefen der aktuelle
    Stand des Auftrags (so würde heute gedruckt)."""
    if va.rechnung is not None:
        return va.rechnung.summe, va.empfaenger_zeilen or va.rechnung.empfaenger_zeilen
    a = va.auftrag
    db = object_session(a)
    stammdaten = db.get(Stammdaten, a.mandant_id) if db else None
    try:
        if stammdaten is None:
            raise FachlicherFehler("Praxisdaten fehlen")
        _, positionen = rechnungslogik.berechne(a, stammdaten)
        zeilen, _ = rechnungslogik.empfaenger(a)
    except FachlicherFehler:
        return Decimal("0"), ["(derzeit nicht druckbar – Auftrag prüfen)"]
    return summe(positionen), zeilen


def versand_daten(va: Versandauftrag, zeitpunkt: datetime) -> Versand:
    a = va.auftrag
    betrag, zeilen = _aktueller_stand(va)
    return Versand(
        id=va.id,
        auftrag_id=a.id,
        auftragsnummer=a.nummer,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        rechnungsnummer=va.rechnungsnummer,
        mahnstufe=va.mahnstufe,
        frist=va.frist,
        summe=betrag,
        weg=va.weg,
        empfaenger=zeilen,
        empfaenger_email=va.empfaenger_email,
        geplant_fuer=va.geplant_fuer,
        faellig=va.geplant_fuer <= zeitpunkt,
        leichenschau=a.datum,
        gedruckt_am=va.gedruckt_am,
        status=va.status,
        versuche=va.versuche,
        letzter_fehler=va.letzter_fehler,
        gesendet_am=va.gesendet_am,
        betreff=va.betreff,
        text=va.text,
    )


def _warnungen(a: Auftrag) -> list[str]:
    warnungen: list[str] = []
    if a.status == AuftragStatus.ABGERECHNET and (r := rechnungslogik.gueltige_rechnung(a)):
        warnungen.append(f"Rechnung {r.nummer} wurde bereits von Hand erstellt")
    if a.fahrstrecke_km is not None and a.fahrstrecke_km > 25:
        warnungen.append(f"Reiseentschädigung ({a.fahrstrecke_km} km)")
    if a.fahrstrecke_quelle == FahrstreckeQuelle.MANUELL:
        warnungen.append("Fahrstrecke von Hand eingetragen")
    if a.besondere_umstaende:
        warnungen.append("Besondere Todesumstände (GOÄ-Nr. 102)")
    w = wirksamer_empfaenger(a)
    if (
        w
        and w.automatisch
        and w.art == EmpfaengerArt.ANGEHOERIGER
        and a.bestattungsinstitut is None
    ):
        warnungen.append("Kein Bestattungsinstitut zugeordnet")
    return warnungen


def bereit_zeile(a: Auftrag, stammdaten: Stammdaten | None, zeitpunkt: datetime) -> Bereit:
    w = wirksamer_empfaenger(a)
    zeile = Bereit(
        auftrag_id=a.id,
        auftragsnummer=a.nummer,
        datum=a.datum,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        empfaenger=w.bezeichnung if w else None,
        weg=None,
        summe=None,
        termin=None,
        warnungen=[],
        hindernis=None,
    )
    try:
        if stammdaten is None:
            raise FachlicherFehler("Praxisdaten fehlen")
        _, zeile.weg = versandlogik.empfaenger_und_weg(a)
        if a.status == AuftragStatus.ABGERECHNET and (r := rechnungslogik.gueltige_rechnung(a)):
            zeile.summe = r.summe
        else:
            _, positionen = rechnungslogik.berechne(a, stammdaten)
            zeile.summe = summe(positionen)
        if zeile.weg == Versandweg.EMAIL:
            zeile.termin = versandlogik.geplanter_termin(a, stammdaten, zeitpunkt)
        zeile.warnungen = _warnungen(a)
    except FachlicherFehler as e:
        zeile.hindernis = str(e)
    return zeile


def lade_versand(db: DbSession, vid: uuid.UUID) -> Versandauftrag:
    va = db.get(Versandauftrag, vid)
    if va is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Versand nicht gefunden")
    return va


def _fachlich(e: FachlicherFehler) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(e))


# --- Endpunkte -----------------------------------------------------------------------------


@router.get("")
def uebersicht(benutzer: AktuellerBenutzer, db: DbSession) -> Uebersicht:
    t = jetzt()
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    kandidaten = db.scalars(
        select(Auftrag)
        .where(Auftrag.status.in_([AuftragStatus.ERFASST, AuftragStatus.ABGERECHNET]))
        .order_by(Auftrag.datum, Auftrag.nummer)
    ).unique()
    vas = db.scalars(
        select(Versandauftrag)
        .where(
            (Versandauftrag.status != VersandStatus.ABGEBROCHEN)
            & (
                (Versandauftrag.status != VersandStatus.GESENDET)
                | (Versandauftrag.gesendet_am >= t - timedelta(days=30))
            )
        )
        .order_by(Versandauftrag.geplant_fuer)
    ).unique()
    ergebnis = Uebersicht(
        bereit=[bereit_zeile(a, stammdaten, t) for a in kandidaten],
        geplant=[],
        zu_drucken=[],
        probleme=[],
        versendet=[],
    )
    for va in vas:
        d = versand_daten(va, t)
        if va.status == VersandStatus.GESENDET:
            ergebnis.versendet.append(d)
        elif va.status in (VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR):
            ergebnis.probleme.append(d)
        elif va.weg == Versandweg.POST:
            ergebnis.zu_drucken.append(d)
        else:
            ergebnis.geplant.append(d)
    ergebnis.versendet.reverse()  # neueste zuerst
    return ergebnis


@router.post("/freigeben")
def freigeben(
    eingabe: Freigabe, benutzer: AktuellerBenutzer, db: DbSession
) -> list[FreigabeErgebnis]:
    """Gibt mehrere Aufträge frei. Jeder für sich: Ein Fehler hält die anderen nicht auf."""
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    ergebnisse: list[FreigabeErgebnis] = []
    for aid in eingabe.auftrag_ids:
        auftrag = db.get(Auftrag, aid)
        if auftrag is None:
            ergebnisse.append(
                FreigabeErgebnis(auftrag_id=aid, ok=False, meldung="Auftrag nicht gefunden")
            )
            continue
        try:
            with db.begin_nested():
                va = versandlogik.freigeben(
                    db, auftrag, stammdaten, benutzer, jetzt(), sofort=eingabe.sofort
                )
            meldung = (
                f"{va.rechnungsnummer}: Versand per E-Mail geplant"
                if va.weg == Versandweg.EMAIL
                else f"{va.rechnungsnummer}: Brief liegt in der Druckliste"
            )
            ergebnisse.append(FreigabeErgebnis(auftrag_id=aid, ok=True, meldung=meldung))
        except FachlicherFehler as e:
            db.expire(auftrag)
            ergebnisse.append(FreigabeErgebnis(auftrag_id=aid, ok=False, meldung=str(e)))
    db.commit()
    return ergebnisse


@router.post("/{vid}/abbrechen", responses={409: {"model": Meldung}})
def abbrechen(vid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession) -> Versand:
    va = lade_versand(db, vid)
    try:
        versandlogik.abbrechen(db, va, benutzer, zeit.heute())
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return versand_daten(va, jetzt())


@router.post("/{vid}/erneut", responses={409: {"model": Meldung}})
def erneut(vid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession) -> Versand:
    va = lade_versand(db, vid)
    try:
        versandlogik.erneut_versuchen(db, va, benutzer, jetzt())
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return versand_daten(va, jetzt())


@router.post("/{vid}/als-versendet", responses={409: {"model": Meldung}})
def als_versendet(vid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession) -> Versand:
    """Von Hand abschließen – für gedruckte Briefe oder geklärte unklare Fälle."""
    va = lade_versand(db, vid)
    try:
        versandlogik.als_versendet_erfassen(db, va, benutzer, jetzt())
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return versand_daten(va, jetzt())


@router.post(
    "/druck", response_class=Response, responses={200: {"content": {"application/pdf": {}}}}
)
def druck(eingabe: Auswahl, benutzer: AktuellerBenutzer, db: DbSession) -> Response:
    """Sammel-PDF der ausgewählten Briefe (Begleitschreiben + Rechnung je Fall). Beim ersten Druck
    entstehen die Rechnungen mit dem heutigen Datum. Als versendet erfasst wird separat."""
    vas = [lade_versand(db, vid) for vid in eingabe.versand_ids]
    try:
        pdf = versandlogik.briefe_drucken(db, vas, benutzer, datetime.now(UTC))
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    db.commit()
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="Briefe.pdf"'},
    )


@router.get(
    "/{vid}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}}
)
def versand_pdf(vid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession) -> Response:
    """Das versendete PDF aus dem Archiv – vor dem Versand so, wie es hinausgehen wird, und bei
    noch nicht gedruckten Briefen als Entwurf mit heutigem Datum."""
    va = lade_versand(db, vid)
    r = va.rechnung
    try:
        if va.mahnstufe is not None:
            gesendet = va.status == VersandStatus.GESENDET
            inhalt = va.pdf_archiv if gesendet and va.pdf_archiv else versandlogik.versendet_pdf(va)
        elif r is None:
            inhalt = versandlogik.entwurf_pdf(
                va, db.get(Stammdaten, benutzer.mandant_id), zeit.heute()
            )
        elif va.status == VersandStatus.GESENDET and r.pdf_archiv:
            inhalt = r.pdf_archiv
        else:
            inhalt = versandlogik.versendet_pdf(va)
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    return Response(
        inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{va.rechnungsnummer}.pdf"'},
    )
