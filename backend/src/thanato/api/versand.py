import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import Field
from sqlalchemy import select

from thanato.anwendung import rechnungen as rechnungslogik
from thanato.anwendung import versand as versandlogik
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.gebuehren import summe
from thanato.domain.status import AuftragStatus
from thanato.models import (
    Auftrag,
    FahrstreckeQuelle,
    Rechnung,
    Stammdaten,
    Versandauftrag,
    VersandStatus,
    Versandweg,
)
from thanato.pdf import zusammenfuegen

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
    termin: datetime | None
    warnungen: list[str]
    hindernis: str | None


class Versand(Modell):
    id: uuid.UUID
    auftrag_id: uuid.UUID
    auftragsnummer: int
    verstorbene: str
    rechnungsnummer: str
    summe: Decimal
    weg: Versandweg
    empfaenger: list[str]
    empfaenger_email: str | None
    geplant_fuer: datetime
    faellig: bool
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


def versand_daten(va: Versandauftrag, zeitpunkt: datetime) -> Versand:
    r = va.rechnung
    a = r.auftrag
    return Versand(
        id=va.id,
        auftrag_id=a.id,
        auftragsnummer=a.nummer,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        rechnungsnummer=r.nummer,
        summe=r.summe,
        weg=va.weg,
        empfaenger=r.empfaenger_zeilen,
        empfaenger_email=va.empfaenger_email,
        geplant_fuer=va.geplant_fuer,
        faellig=va.geplant_fuer <= zeitpunkt,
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
            weg = "per E-Mail" if va.weg == Versandweg.EMAIL else "per Post"
            meldung = f"{va.rechnung.nummer}: Versand {weg} geplant"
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
        versandlogik.abbrechen(db, va, benutzer, date.today())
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
def druck(eingabe: Auswahl, _b: AktuellerBenutzer, db: DbSession) -> Response:
    """Sammel-PDF der ausgewählten Briefe (Begleitschreiben + Rechnung je Fall). Markiert nichts –
    erst nach dem Drucken werden die Briefe als versendet erfasst."""
    briefe = []
    for vid in eingabe.versand_ids:
        va = lade_versand(db, vid)
        if va.weg != Versandweg.POST or va.status != VersandStatus.GEPLANT:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"{va.rechnung.nummer} ist kein offener Brief"
            )
        briefe.append(versandlogik.versendet_pdf(va))
    return Response(
        zusammenfuegen(briefe),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="Briefe.pdf"'},
    )


@router.get(
    "/{vid}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}}
)
def versand_pdf(vid: uuid.UUID, _b: AktuellerBenutzer, db: DbSession) -> Response:
    """Das versendete PDF aus dem Archiv – bzw. vor dem Versand so, wie es hinausgehen wird."""
    va = lade_versand(db, vid)
    r: Rechnung = va.rechnung
    inhalt = (
        r.pdf_archiv
        if va.status == VersandStatus.GESENDET and r.pdf_archiv
        else versandlogik.versendet_pdf(va)
    )
    return Response(
        inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{r.nummer}.pdf"'},
    )
