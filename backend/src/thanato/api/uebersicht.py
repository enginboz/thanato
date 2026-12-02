"""Startseite: was zu tun ist – und was nur im Blick bleiben muss (domain/uebersicht.py)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from fastapi import APIRouter
from sqlalchemy import select

from thanato.anwendung.anfragen import geplante, offene_faelle
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.offene_posten import posten
from thanato.api.schemas import Modell
from thanato.api.versand import bereit_zeile, jetzt, versand_daten
from thanato.domain import zeit
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.status import AuftragStatus
from thanato.domain.uebersicht import NACHFASSEN_NACH_TAGEN, Fakten, Lage, einordnen
from thanato.models import (
    Auftrag,
    Beauftragung,
    Rechnung,
    RechnungStatus,
    Stammdaten,
    Versandauftrag,
    VersandStatus,
    Versandweg,
)

router = APIRouter(prefix="/uebersicht", tags=["uebersicht"])


class Aufgabe(StrEnum):
    FREIGABE = "freigabe"
    UNVOLLSTAENDIG = "unvollstaendig"
    DRUCKEN = "drucken"
    MAHNSCHREIBEN = "mahnschreiben"
    WIEDERVORLAGE = "wiedervorlage"
    ANFRAGEN = "anfragen"
    NACHFASSEN = "nachfassen"
    AUSGESCHOEPFT = "ausgeschoepft"
    PAUSE_OHNE_WIEDERVORLAGE = "pause_ohne_wiedervorlage"
    VERSAND_FEHLER = "versand_fehler"
    ANFRAGE_FEHLER = "anfrage_fehler"


_AUS_LAGE = {
    Lage.MAHNSCHREIBEN_FAELLIG: Aufgabe.MAHNSCHREIBEN,
    Lage.AUSGESCHOEPFT: Aufgabe.AUSGESCHOEPFT,
    Lage.NACHFASSEN: Aufgabe.NACHFASSEN,
    Lage.PAUSE_OHNE_WIEDERVORLAGE: Aufgabe.PAUSE_OHNE_WIEDERVORLAGE,
}


class StartFall(Modell):
    auftrag_id: uuid.UUID
    auftragsnummer: int
    verstorbene: str
    hinweis: str | None = None
    institut: str | None = None  # Nachfassen: Rechnung ging an dieses Institut (umstellbar)


class ZuTun(Modell):
    art: Aufgabe
    faelle: list[StartFall]


class ImBlick(Modell):
    offen_anzahl: int
    offen_summe: Decimal
    mahnverfahren: int
    zurueckgestellt: int
    naechste_wiedervorlage: date | None
    verzug: int
    geplant: int
    naechster_versand: datetime | None


class Startseite(Modell):
    praxisdaten_fehlen: bool
    nachfassen_nach_tagen: int
    zu_tun: list[ZuTun]
    im_blick: ImBlick


def _fall(a: Auftrag, hinweis: str | None = None, institut: str | None = None) -> StartFall:
    return StartFall(
        auftrag_id=a.id,
        auftragsnummer=a.nummer,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        hinweis=hinweis,
        institut=institut,
    )


def _tage(n: int) -> str:
    return f"{n} {'Tag' if n == 1 else 'Tage'}"


@router.get("")
def uebersicht(benutzer: AktuellerBenutzer, db: DbSession) -> Startseite:
    t, heute = jetzt(), zeit.heute()
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    schonfrist = stammdaten.nachfassen_nach_tagen if stammdaten else NACHFASSEN_NACH_TAGEN
    aufgaben: dict[Aufgabe, list[StartFall]] = {a: [] for a in Aufgabe}

    # Termine zurückgestellter Aufträge; fällige stehen schon unter „Wiedervorlagen“
    zurueckgestellt: list[date] = []

    def zurueckstellen(a: Auftrag) -> None:
        if a.wiedervorlage_am is not None and a.wiedervorlage_am > heute:
            zurueckgestellt.append(a.wiedervorlage_am)

    # Erfasste Aufträge: freigeben oder vervollständigen. Wartet die Rechnung ans Institut noch
    # auf dessen Bestätigung, läuft die Anfrage – kein Handlungsbedarf hier.
    for a in db.scalars(
        select(Auftrag)
        .where(Auftrag.status.in_([AuftragStatus.ERFASST, AuftragStatus.ABGERECHNET]))
        .order_by(Auftrag.datum, Auftrag.nummer)
    ).unique():
        zeile = bereit_zeile(a, stammdaten, t)
        if zeile.hindernis is None:
            aufgaben[Aufgabe.FREIGABE].append(_fall(a, zeile.empfaenger))
        elif a.beauftragung in (Beauftragung.OFFEN, Beauftragung.ANGEFRAGT):
            continue
        elif a.wiedervorlage_am is not None:
            zurueckstellen(a)
        else:
            aufgaben[Aufgabe.UNVOLLSTAENDIG].append(_fall(a, zeile.hindernis))

    # Versand: Druckliste, Probleme, Geplantes
    geplant: list[datetime] = []
    for va in db.scalars(
        select(Versandauftrag)
        .where(
            Versandauftrag.status.in_(
                [VersandStatus.GEPLANT, VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR]
            )
        )
        .order_by(Versandauftrag.geplant_fuer)
    ).unique():
        d = versand_daten(va, t)
        was = (
            f"Rechnung {d.rechnungsnummer}"
            if d.mahnstufe is None
            else (
                f"{'Zahlungserinnerung' if d.mahnstufe == 1 else 'Mahnung'} zu {d.rechnungsnummer}"
            )
        )
        if va.status != VersandStatus.GEPLANT:
            fehler = d.letzter_fehler or "Ausgang unklar – bitte prüfen"
            aufgaben[Aufgabe.VERSAND_FEHLER].append(_fall(va.auftrag, f"{was}: {fehler}"))
        elif va.weg == Versandweg.POST:
            aufgaben[Aufgabe.DRUCKEN].append(_fall(va.auftrag, was))
        else:
            geplant.append(va.geplant_fuer)

    # Offene Posten einordnen
    offen_anzahl, offen_summe = 0, Decimal("0")
    zaehler = {Lage.MAHNVERFAHREN: 0, Lage.VERZUG: 0}
    for r in db.scalars(
        select(Rechnung)
        .where(Rechnung.status == RechnungStatus.OFFEN, Rechnung.versendet_am.is_not(None))
        .order_by(Rechnung.versendet_am)
    ).unique():
        p = posten(r, stammdaten, heute)
        offen_anzahl, offen_summe = offen_anzahl + 1, offen_summe + p.summe
        m = p.mahnung
        lage = einordnen(
            Fakten(
                an_angehoerige=m.automatisch,
                pausiert=m.pausiert,
                hat_wiedervorlage=r.auftrag.wiedervorlage_am is not None,
                tage_ueberfaellig=p.tage_ueberfaellig,
                mahnschreiben_unterwegs=m.laufend is not None,
                gemahnt=m.stufe > 0,
                stufe_faellig=m.faellig,
                ausgeschoepft=m.ausgeschoepft,
            ),
            schonfrist,
        )
        if lage in zaehler:
            zaehler[lage] += 1
        if lage == Lage.ZURUECKGESTELLT:
            zurueckstellen(r.auftrag)
        if not lage.zu_tun:
            continue
        hinweis = {
            Lage.MAHNSCHREIBEN_FAELLIG: f"{p.rechnungsnummer}: "
            + ("Mahnung" if m.naechste == "mahnung" else "Zahlungserinnerung")
            + " fällig",
            Lage.AUSGESCHOEPFT: f"{p.rechnungsnummer}: Mahnstufen ausgeschöpft – nachfassen oder"
            " ausbuchen",
            Lage.PAUSE_OHNE_WIEDERVORLAGE: f"{p.rechnungsnummer}: Mahnen pausiert, ohne"
            " Wiedervorlage – Datum setzen",
        }.get(lage)
        an_institut = False
        if lage == Lage.NACHFASSEN:
            w = wirksamer_empfaenger(r.auftrag)
            an_institut = w is not None and w.art == EmpfaengerArt.BESTATTUNGSINSTITUT
            hinweis = f"{p.rechnungsnummer} an {p.empfaenger}: {_tage(p.tage_ueberfaellig)}" + (
                " überfällig – an Angehörige umstellen?" if an_institut else " überfällig"
            )
        institut = p.empfaenger if an_institut else None
        aufgaben[_AUS_LAGE[lage]].append(_fall(r.auftrag, hinweis, institut))

    # Wiedervorlagen
    for a in db.scalars(
        select(Auftrag)
        .where(Auftrag.wiedervorlage_am.is_not(None), Auftrag.wiedervorlage_am <= heute)
        .order_by(Auftrag.wiedervorlage_am, Auftrag.nummer)
    ).unique():
        seit = "heute" if a.wiedervorlage_am == heute else f"seit {a.wiedervorlage_am:%d.%m.%Y}"
        notiz = f": {a.wiedervorlage_notiz}" if a.wiedervorlage_notiz else ""
        aufgaben[Aufgabe.WIEDERVORLAGE].append(_fall(a, f"fällig {seit}{notiz}"))

    # Anfragen an Institute: von Hand senden (Automatik aus) oder Fehler der Automatik
    plan = geplante(db)
    automatisch = stammdaten.anfragen_automatisch if stammdaten else True
    for f in offene_faelle(db, stammdaten, heute):
        a = f.auftrag
        if a.id in plan and plan[a.id].fehler:
            aufgaben[Aufgabe.ANFRAGE_FEHLER].append(_fall(a, plan[a.id].fehler))
        elif (
            not automatisch
            and f.faellig
            and a.beauftragung == Beauftragung.OFFEN
            and a.bestattungsinstitut is not None
        ):
            aufgaben[Aufgabe.ANFRAGEN].append(_fall(a, a.bestattungsinstitut.name))

    return Startseite(
        praxisdaten_fehlen=stammdaten is None,
        nachfassen_nach_tagen=schonfrist,
        zu_tun=[ZuTun(art=art, faelle=f) for art, f in aufgaben.items() if f],
        im_blick=ImBlick(
            offen_anzahl=offen_anzahl,
            offen_summe=offen_summe,
            mahnverfahren=zaehler[Lage.MAHNVERFAHREN],
            zurueckgestellt=len(zurueckgestellt),
            naechste_wiedervorlage=min(zurueckgestellt) if zurueckgestellt else None,
            verzug=zaehler[Lage.VERZUG],
            geplant=len(geplant),
            naechster_versand=min(geplant) if geplant else None,
        ),
    )
