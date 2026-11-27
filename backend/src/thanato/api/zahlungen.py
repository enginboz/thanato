import base64
import binascii
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import Field
from sqlalchemy import select

from thanato.anwendung.buchungen import erneut_buchen
from thanato.anwendung.zahlungen import zahlung_erfassen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, OptText
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.kontoauszug import Bankzeile, Offen, lese_csv, zuordnen
from thanato.models import BuchungStatus, Rechnung, RechnungStatus, Zahlung, ZahlungQuelle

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
    if eingabe.eingang_am > zeit.heute():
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


# --- Kontoauszug ---------------------------------------------------------------------------

MAX_AUSZUG_BYTES = 5 * 1024 * 1024


class AuszugEingabe(Modell):
    inhalt: str = Field(description="CSV-Datei der Bank, Base64-kodiert", max_length=7_000_000)


class AuszugRechnung(Modell):
    rechnung_id: uuid.UUID
    nummer: str
    summe: Decimal
    auftrag_id: uuid.UUID
    verstorbene: str


class AuszugZeile(Modell):
    schluessel: str
    datum: date
    name: str
    zweck: str
    betrag: Decimal
    saldo: Decimal | None
    treffer: Literal["sicher", "vermutlich", "keine", "uebernommen"]
    hinweis: str | None
    rechnungen: list[AuszugRechnung]


class Uebernahme(Modell):
    datum: date
    name: str
    zweck: str
    art: str = "Gutschrift"
    betrag: Decimal = Field(gt=0)
    saldo: Decimal | None
    rechnung_ids: list[uuid.UUID] = Field(min_length=1)
    abweichung_bestaetigt: bool = False


class UebernahmeEingabe(Modell):
    zeilen: list[Uebernahme] = Field(min_length=1, max_length=500)


class UebernahmeErgebnis(Modell):
    schluessel: str
    ok: bool
    meldung: str


def _offene(db: DbSession) -> dict[uuid.UUID, Rechnung]:
    return {
        r.id: r
        for r in db.scalars(
            select(Rechnung).where(
                Rechnung.status.in_([RechnungStatus.OFFEN, RechnungStatus.AUSGEBUCHT])
            )
        ).unique()
    }


@router.post("/kontoauszug/pruefen", responses={409: {"model": Meldung}})
def kontoauszug_pruefen(
    eingabe: AuszugEingabe, _b: AktuellerBenutzer, db: DbSession
) -> list[AuszugZeile]:
    """Liest den Auszug und schlägt Zuordnungen vor – speichert nichts. Die Datei verlässt den
    Arbeitsspeicher nicht; nur später übernommene Zahlungen werden gespeichert."""
    try:
        roh = base64.b64decode(eingabe.inhalt, validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Datei nicht lesbar") from e
    if len(roh) > MAX_AUSZUG_BYTES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Der Kontoauszug ist zu groß (max. 5 MB).")
    try:
        zeilen = lese_csv(roh)
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e

    offene = _offene(db)
    kandidaten = [Offen(str(r.id), r.nummer, r.auftrag.nummer, r.summe) for r in offene.values()]
    schon = set(
        db.scalars(
            select(Zahlung.bank_schluessel).where(
                Zahlung.bank_schluessel.in_([z.schluessel for z in zeilen])
            )
        )
    )
    ergebnis: list[AuszugZeile] = []
    for z in zeilen:
        v = zuordnen(z, kandidaten)
        rechnungen = [offene[uuid.UUID(o.rechnung_id)] for o in v.rechnungen]
        ergebnis.append(
            AuszugZeile(
                schluessel=z.schluessel,
                datum=z.datum,
                name=z.name,
                zweck=z.zweck,
                betrag=z.betrag,
                saldo=z.saldo,
                treffer="uebernommen" if z.schluessel in schon else v.treffer.value,
                hinweis=v.hinweis,
                rechnungen=[
                    AuszugRechnung(
                        rechnung_id=r.id,
                        nummer=r.nummer,
                        summe=r.summe,
                        auftrag_id=r.auftrag.id,
                        verstorbene=f"{r.auftrag.verstorbene_nachname}, "
                        f"{r.auftrag.verstorbene_vorname}",
                    )
                    for r in rechnungen
                ],
            )
        )
    return ergebnis


@router.post("/kontoauszug/uebernehmen")
def kontoauszug_uebernehmen(
    eingabe: UebernahmeEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> list[UebernahmeErgebnis]:
    """Erfasst die bestätigten Zuordnungen als Zahlungen – jede für sich: Ein Fehler hält die
    anderen nicht auf. Der Fingerabdruck wird hier neu berechnet, nicht vom Browser übernommen."""
    ergebnisse: list[UebernahmeErgebnis] = []
    for u in eingabe.zeilen:
        zeile = Bankzeile(u.datum, u.name, u.zweck, u.art, u.betrag, u.saldo)
        try:
            with db.begin_nested():
                rechnungen = []
                for rid in u.rechnung_ids:
                    r = db.get(Rechnung, rid)
                    if r is None:
                        raise FachlicherFehler("Rechnung nicht gefunden")
                    rechnungen.append(r)
                zahlung_erfassen(
                    db,
                    rechnungen,
                    eingang_am=u.datum,
                    betrag=u.betrag,
                    benutzer=benutzer,
                    zahler=u.name[:200] or None,
                    verwendungszweck=u.zweck or None,
                    quelle=ZahlungQuelle.KONTOAUSZUG,
                    bank_schluessel=zeile.schluessel,
                    abweichung_bestaetigt=u.abweichung_bestaetigt,
                )
                db.flush()
            nummern = " + ".join(r.nummer for r in rechnungen)
            ergebnisse.append(
                UebernahmeErgebnis(
                    schluessel=zeile.schluessel, ok=True, meldung=f"{nummern} bezahlt"
                )
            )
        except FachlicherFehler as e:
            ergebnisse.append(
                UebernahmeErgebnis(schluessel=zeile.schluessel, ok=False, meldung=str(e))
            )
    db.commit()
    return ergebnisse
