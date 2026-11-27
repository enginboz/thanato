"""Einmalige Übernahme aus der Altanwendung (docs/umstieg.md).

Liest die alte Datenbank nur lesend und schreibt alles in einer einzigen Transaktion in einen
leeren Mandanten. Ohne `ausfuehren` wird am Ende zurückgerollt – ein Probelauf mit Bericht.
Der Bericht enthält Anzahlen, Summen und Auftragsnummern, aber keine Namen von Personen.

Statuswerte werden hier direkt gesetzt statt über domain/status.py: Es gibt keinen Übergang, sondern
einen Anfangszustand, der dem Stand der Altanwendung entspricht.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, create_engine, func, select, text
from sqlalchemy.orm import Session

from thanato.altdaten import regeln
from thanato.altdaten.regeln import AlteRechnung, Ziel
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.anwendung.rechnungen import leistung_schnappschuss, praxis_schnappschuss
from thanato.db import bind_mandant, get_sessionmaker
from thanato.domain.anschrift import Geschlecht, voller_name
from thanato.domain.empfaenger import EmpfaengerArt, InstitutRechnungen
from thanato.domain.status import AuftragStatus
from thanato.domain.zahlungsziel import POSTLAUFZEIT_TAGE
from thanato.models import (
    GEBUEHRENORDNUNG_UEBERNOMMEN,
    Angehoeriger,
    Anrede,
    Auftrag,
    Beteiligung,
    Ereignis,
    FahrstreckeQuelle,
    MeldeadresseArt,
    Organisation,
    OrganisationTyp,
    Rechnung,
    RechnungStatus,
    Stammdaten,
    Versandauftrag,
    VersandStatus,
    Versandweg,
)

ZEITZONE = ZoneInfo("Europe/Berlin")
MAHNFRIST_TAGE = 14  # nur für übernommene Mahnungen, deren Frist die Altanwendung nicht kannte


class ImportFehler(Exception):
    pass


@dataclass
class Bericht:
    zaehler: Counter[str] = field(default_factory=Counter)
    summen_alt: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    summen_neu: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    hinweise: list[str] = field(default_factory=list)
    fehler: list[str] = field(default_factory=list)
    behoerden: list[str] = field(default_factory=list)
    """Als Behörde übernommene Einträge (Namen von Stellen, keine Personen)."""
    sonderfaelle: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    """Auftragsnummern je besonderer Regel."""

    def zeilen(self) -> list[str]:
        z = ["Übernahme aus der Altanwendung", ""]
        z += [f"  {k}: {v}" for k, v in sorted(self.zaehler.items())]
        z += ["", "Rechnungssummen (Altanwendung → Thanato):"]
        for status in sorted(set(self.summen_alt) | set(self.summen_neu)):
            z.append(
                f"  {status}: {self.summen_alt.get(status, Decimal(0))} € → "
                f"{self.summen_neu.get(status, Decimal(0))} €"
            )
        if self.sonderfaelle:
            z += ["", "Sonderfälle (Auftragsnummern):"]
            z += [f"  {k}: {sorted(v)}" for k, v in sorted(self.sonderfaelle.items())]
        if self.behoerden:
            z += ["", "Als Behörde übernommen:"] + [f"  {b}" for b in sorted(self.behoerden)]
        if self.hinweise:
            z += ["", "Hinweise:"] + [f"  {h}" for h in self.hinweise]
        if self.fehler:
            z += ["", "FEHLER:"] + [f"  {f}" for f in self.fehler]
        return z


# --- Lesen ---------------------------------------------------------------------------------


def _alle(conn: Connection, sql: str) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in conn.execute(text(sql))]


@dataclass
class Altdaten:
    adressen: dict[int, dict[str, Any]]
    institute: list[dict[str, Any]]
    behoerden: list[dict[str, Any]]
    patienten: dict[int, dict[str, Any]]
    angehoerige: dict[int, list[dict[str, Any]]]  # je Patient
    auftraege: list[dict[str, Any]]
    beteiligt: dict[int, list[int]]  # Auftrag → Behörden
    rechnungen: dict[int, list[dict[str, Any]]]  # je Auftrag
    verlauf: dict[int, list[dict[str, Any]]]  # je Auftrag
    anlagen: dict[int, list[dict[str, Any]]]  # je Patient


def lesen(conn: Connection) -> Altdaten:
    def gruppiert(zeilen: list[dict[str, Any]], schluessel: str) -> dict[int, list[dict[str, Any]]]:
        ergebnis: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for z in zeilen:
            ergebnis[z[schluessel]].append(z)
        return ergebnis

    beteiligt: dict[int, list[int]] = defaultdict(list)
    for z in _alle(conn, "SELECT * FROM auftrag_behoerde ORDER BY auftrag_id, behoerde_id"):
        beteiligt[z["auftrag_id"]].append(z["behoerde_id"])
    return Altdaten(
        adressen={a["id"]: a for a in _alle(conn, "SELECT * FROM adresse")},
        institute=_alle(conn, "SELECT * FROM bestattungsinstitut ORDER BY id"),
        behoerden=_alle(conn, "SELECT * FROM behoerde ORDER BY id"),
        patienten={p["id"]: p for p in _alle(conn, "SELECT * FROM patient")},
        angehoerige=gruppiert(_alle(conn, "SELECT * FROM angehoeriger ORDER BY id"), "patient_id"),
        auftraege=_alle(conn, "SELECT * FROM auftrag ORDER BY auftragsnummer"),
        beteiligt=beteiligt,
        rechnungen=gruppiert(_alle(conn, "SELECT * FROM rechnung ORDER BY version"), "auftrag_id"),
        verlauf=gruppiert(_alle(conn, "SELECT * FROM verlauf ORDER BY datum, id"), "auftrag_id"),
        anlagen=gruppiert(_alle(conn, "SELECT * FROM anlage ORDER BY id"), "patient_id"),
    )


# --- Schreiben -----------------------------------------------------------------------------


def _adresse(alt: Altdaten, adresse_id: int | None) -> dict[str, str | None]:
    a = alt.adressen.get(adresse_id) if adresse_id else None
    if a is None:
        return {"strasse": None, "hausnummer": None, "plz": None, "ort": None}
    return {k: regeln.bereinigt(a[k]) for k in ("strasse", "hausnummer", "plz", "ort")}


def _zeitpunkt(wert: datetime | None) -> datetime | None:
    """Die Altanwendung speicherte teils Zeitstempel ohne Zeitzone (Ortszeit)."""
    if wert is None:
        return None
    return wert if wert.tzinfo else wert.replace(tzinfo=ZEITZONE)


class _Import:
    def __init__(self, db: Session, alt: Altdaten, pdf_basis: Path, bericht: Bericht) -> None:
        self.db, self.alt, self.pdf_basis, self.bericht = db, alt, pdf_basis, bericht
        self.institute: dict[int, Organisation] = {}
        self.behoerden: dict[int, Organisation] = {}
        stammdaten = db.scalars(select(Stammdaten)).first()
        if stammdaten is None:
            raise ImportFehler("Bitte zuerst die Praxisdaten im neuen Mandanten eintragen.")
        self.praxis = praxis_schnappschuss(stammdaten)

    # Organisationen ----------------------------------------------------------------------

    def organisationen(self) -> None:
        for i in self.alt.institute:
            modus = regeln.institut_modus(i["anschreibbar"], i["rechnungadress_modus"])
            if i["rechnungadress_modus"] == "ANGEHOERIGE" and i["anschreibbar"] is not False:
                self.bericht.hinweise.append(
                    f"Institut „{regeln.bereinigt(i['firmenname'])}“: Anschrift Angehörige, "
                    "Zustellung Institut → als „mit Vermerk“ übernommen, bitte prüfen"
                )
            org = Organisation(
                typ=OrganisationTyp.BESTATTUNGSINSTITUT,
                name=regeln.bereinigt(i["firmenname"]) or regeln.bereinigt(i["kurzbezeichnung"]),
                email=regeln.bereinigt(i["email"]),
                rechnungsmodus=InstitutRechnungen(modus.value),
                bemerkung=regeln.bereinigt(i["bemerkung"]),
                aktiv=bool(i["aktiv"]),
                erstellt_am=i["created_at"],
                **_adresse(self.alt, i["adresse_id"]),
            )
            self.db.add(org)
            self.institute[i["id"]] = org
            self.bericht.zaehler[f"Institute ({modus.value})"] += 1
        for b in self.alt.behoerden:
            name = regeln.bereinigt(b["name"]) or "?"
            betreuung = regeln.als_betreuung(name)
            org = Organisation(
                typ=OrganisationTyp.BETREUUNG if betreuung else OrganisationTyp.BEHOERDE,
                name=voller_name(betreuung.vorname, betreuung.nachname) if betreuung else name,
                vorname=betreuung.vorname if betreuung else None,
                nachname=betreuung.nachname if betreuung else None,
                email=regeln.bereinigt(b["email"]),
                bemerkung=regeln.bereinigt(b["bemerkung"]),
                erstellt_am=b["created_at"],
                **_adresse(self.alt, b["adresse_id"]),
            )
            self.db.add(org)
            self.behoerden[b["id"]] = org
            if betreuung:
                self.bericht.zaehler["Betreuungen"] += 1
            else:
                self.bericht.zaehler["Behörden"] += 1
                self.bericht.behoerden.append(name)
        self.db.flush()

    # Aufträge ----------------------------------------------------------------------------

    def auftrag(self, a: dict[str, Any]) -> None:
        nummer: int = a["auftragsnummer"]
        p = self.alt.patienten[a["patient_id"]]
        einsatzort = _adresse(self.alt, a["auftragsadresse_id"])
        melde = _adresse(self.alt, p["meldeadresse_id"])
        gleich = p["meldeadresse_id"] == a["auftragsadresse_id"] or melde == einsatzort
        distanz = self.alt.adressen[a["auftragsadresse_id"]].get("distanz")
        verlauf = self.alt.verlauf.get(a["id"], [])
        texte = [v["ereignis"] for v in verlauf]

        auftrag = Auftrag(
            nummer=nummer,
            datum=a["auftragsdatum"],
            uhrzeit=a["auftragsuhrzeit"],
            besondere_umstaende=bool(a["mehraufwand"]),
            bemerkung=a["bemerkung"].strip() if a["bemerkung"] and a["bemerkung"].strip() else None,
            verstorbene_nachname=regeln.bereinigt(p["name"]) or "?",
            verstorbene_vorname=regeln.bereinigt(p["vorname"]) or "?",
            verstorbene_geburtsdatum=p["geburtsdatum"],
            verstorbene_geschlecht=Geschlecht(regeln.geschlecht(p["geschlecht"])),
            einsatzort_strasse=einsatzort["strasse"] or "?",
            einsatzort_hausnummer=einsatzort["hausnummer"] or "?",
            einsatzort_plz=einsatzort["plz"] or "?",
            einsatzort_ort=einsatzort["ort"] or "?",
            meldeadresse_art=(
                MeldeadresseArt.WIE_EINSATZORT if gleich else MeldeadresseArt.ABWEICHEND
            ),
            melde_strasse=None if gleich else melde["strasse"],
            melde_hausnummer=None if gleich else melde["hausnummer"],
            melde_plz=None if gleich else melde["plz"],
            melde_ort=None if gleich else melde["ort"],
            fahrstrecke_km=distanz,
            fahrstrecke_quelle=FahrstreckeQuelle.BERECHNET if distanz is not None else None,
            bestattungsinstitut=self.institute.get(a["bestattungsinstitut_id"]),
            status=AuftragStatus.ERFASST,
            erstellt_am=a["created_at"],
            angehoerige=[],
            beteiligungen=[],
            ereignisse=[],
        )
        if distanz is None:
            self.bericht.sonderfaelle["ohne Fahrstrecke"].append(nummer)

        # Angehörige
        familienname = regeln.bereinigt(p["name"]) or "?"
        nach_alter_id: dict[int, Angehoeriger] = {}
        for i, g in enumerate(self.alt.angehoerige.get(p["id"], [])):
            nachname = regeln.bereinigt(g["name"])
            if nachname is None:
                self.bericht.zaehler["Angehörige ohne Namen → „Familie …“"] += 1
            auftrag.angehoerige.append(
                Angehoeriger(
                    reihenfolge=i,
                    vorname=regeln.bereinigt(g["vorname"]),
                    nachname=nachname or f"Familie {familienname}",
                    anrede=Anrede(x) if (x := regeln.anrede(g["geschlecht"])) else None,
                    verwandtschaft=regeln.bereinigt(g["verwandtschaftsgrad"]),
                    telefon=regeln.bereinigt(g["telefonnummer"]),
                    email=regeln.bereinigt(g["email"]),
                    ist_rechnungsempfaenger=False,
                    **_adresse(self.alt, g["adresse_id"]),
                )
            )
            nach_alter_id[g["id"]] = auftrag.angehoerige[-1]
            self.bericht.zaehler["Angehörige"] += 1

        # Beteiligte Stellen
        stellen = list(self.alt.beteiligt.get(a["id"], []))
        empf_behoerde = a["behoerden_empfaenger_id"] or (stellen[0] if stellen else None)
        if a["kostenstelle"] == "BEHOERDE" and empf_behoerde and empf_behoerde not in stellen:
            stellen.append(empf_behoerde)
        for i, bid in enumerate(stellen):
            org = self.behoerden[bid]
            auftrag.beteiligungen.append(
                Beteiligung(organisation=org, organisation_id=org.id, reihenfolge=i)
            )
            self.bericht.zaehler["Beteiligungen"] += 1

        # Rechnungsempfänger nach alter Kostenstelle
        stelle = False
        match a["kostenstelle"]:
            case "ANGEHOERIGE" if auftrag.angehoerige:
                markiert = nach_alter_id.get(a["rechnungsempfaenger_id"], auftrag.angehoerige[0])
                markiert.ist_rechnungsempfaenger = True
                auftrag.empfaenger_art = EmpfaengerArt.ANGEHOERIGER
            case "BESTATTUNGSINSTITUT" if (
                auftrag.bestattungsinstitut and auftrag.bestattungsinstitut.rechnungsmodus.nimmt_an
            ):
                auftrag.empfaenger_art = EmpfaengerArt.BESTATTUNGSINSTITUT
            case "BEHOERDE" if empf_behoerde:
                auftrag.empfaenger_art = EmpfaengerArt.BEHOERDE
                auftrag.empfaenger_behoerde = self.behoerden[empf_behoerde]
                stelle = True
            case _:
                auftrag.empfaenger_art = EmpfaengerArt.AUTOMATISCH
                self.bericht.sonderfaelle[f"Empfänger automatisch ({a['kostenstelle']})"].append(
                    nummer
                )
        self.db.add(auftrag)
        self.db.flush()

        # Verlauf: altes Datum ohne Uhrzeit → 12 Uhr, Reihenfolge über Sekunden
        for i, v in enumerate(verlauf):
            mittag = datetime.combine(v["datum"], time(12), ZEITZONE) + timedelta(seconds=i)
            auftrag.ereignisse.append(Ereignis(zeitpunkt=mittag, text=v["ereignis"]))
            self.bericht.zaehler["Verlaufseinträge"] += 1
        for anlage in self.alt.anlagen.get(p["id"], []):
            auftrag.ereignisse.append(
                Ereignis(text=f"Anlage in der Altanwendung: {anlage['dateiname']}")
            )
            self.bericht.zaehler["Anlagen (Hinweis im Verlauf)"] += 1

        gueltig = self.rechnungen(auftrag, a, texte)
        ziel = regeln.auftragsziel(
            a["status"], Ziel(gueltig.status.value) if gueltig else None, a["wait_due_date"], stelle
        )
        auftrag.status = AuftragStatus(ziel.status)
        auftrag.wiedervorlage_am = ziel.wiedervorlage
        if gueltig is not None and ziel.mahnpause:
            gueltig.mahnpause = True
            self.bericht.sonderfaelle["Mahnpause"].append(nummer)
        if ziel.wiedervorlage:
            self.bericht.sonderfaelle["Wiedervorlage"].append(nummer)
        if a["status"] == "DONE" and auftrag.status != AuftragStatus.BEZAHLT:
            self.bericht.fehler.append(f"Auftrag {nummer}: erledigt, aber keine bezahlte Rechnung")
        if a["status"] not in ("DONE", "SENT", "WAIT", "TODO"):
            self.bericht.sonderfaelle[f"Status {a['status']} → erfasst"].append(nummer)
        self.bericht.zaehler[f"Aufträge → {auftrag.status.value}"] += 1
        auftrag.ereignisse.append(
            Ereignis(text=f"Aus der Altanwendung übernommen (dort: {a['status']})")
        )

    # Rechnungen --------------------------------------------------------------------------

    def _pdf(self, nummer: int, pfad: str | None) -> bytes | None:
        if not pfad or "/instance/" not in pfad:
            self.bericht.fehler.append(f"Auftrag {nummer}: Rechnung ohne PDF-Pfad")
            return None
        datei = self.pdf_basis / pfad.split("/instance/", 1)[1]
        if not datei.is_file():
            self.bericht.fehler.append(f"Auftrag {nummer}: PDF fehlt ({datei.name})")
            return None
        return datei.read_bytes()

    def rechnungen(self, auftrag: Auftrag, a: dict[str, Any], texte: list[str]) -> Rechnung | None:
        nummer: int = a["auftragsnummer"]
        alte = {r["id"]: r for r in self.alt.rechnungen.get(a["id"], [])}
        for r in alte.values():
            self.bericht.summen_alt[f"{r['art']}/{r['status']}"] += regeln.betrag(r["betrag"])
        plan = regeln.rechnungsplan(
            nummer,
            [
                AlteRechnung(r["id"], r["version"], r["art"], r["status"],
                             r["gesendet_datum"] is not None)
                for r in alte.values()
            ],
        )  # fmt: skip
        self.bericht.zaehler["Rechnungen verworfen (nie versendet)"] += len(plan.verworfen)
        wirksam = wirksamer_empfaenger(auftrag)
        zeilen = wirksam.anschrift() if wirksam else ["(siehe Original-PDF)"]
        email = wirksam.email if wirksam else None

        def anlegen(uebernahme: regeln.Uebernahme) -> Rechnung:
            r = alte[uebernahme.rechnung_id]
            versendet = _zeitpunkt(r["gesendet_datum"])
            rechnung = Rechnung(
                version=r["version"],
                nummer=uebernahme.nummer,
                rechnungsdatum=r["rechnungsdatum"],
                gebuehrenordnung=GEBUEHRENORDNUNG_UEBERNOMMEN,
                summe=regeln.betrag(r["betrag"]),
                status=RechnungStatus(uebernahme.ziel.value),
                empfaenger_zeilen=zeilen,
                empfaenger_email=email,
                praxis=self.praxis,
                leistung=leistung_schnappschuss(auftrag),
                versendet_am=versendet,
                versandweg=(
                    Versandweg(regeln.versandweg(texte, r["version"]).value) if versendet else None
                ),
                pdf_archiv=self._pdf(nummer, r["pdf_path"]),
                erstellt_am=r["created_at"],
            )
            if uebernahme.ziel == Ziel.STORNIERT:
                rechnung.storniert_am = (
                    _zeitpunkt(r["updated_at"]) or versendet or r["created_at"]
                ).date()
                rechnung.storno_grund = regeln.bereinigt(r["bemerkung"]) or (
                    "In der Altanwendung storniert"
                    if r["status"] == "CANCELED"
                    else "Durch eine neuere Version ersetzt (Altanwendung)"
                )
            auftrag.rechnungen.append(rechnung)
            self.bericht.summen_neu[rechnung.status.value] += rechnung.summe
            self.bericht.zaehler[f"Rechnungen → {rechnung.status.value}"] += 1
            return rechnung

        # stornierte zuerst: höchstens eine nicht stornierte Rechnung je Auftrag
        for s in plan.storniert:
            anlegen(s)
        if plan.gueltig is None:
            if plan.mahnungen:
                self.bericht.fehler.append(f"Auftrag {nummer}: Mahnung ohne gültige Rechnung")
            return None
        gueltig = anlegen(plan.gueltig)
        if gueltig.status == RechnungStatus.BEZAHLT:
            alt_gueltig = alte[plan.gueltig.rechnung_id]
            gueltig.bezahlt_am = (
                regeln.zahlungsdatum(texte)
                or (_zeitpunkt(alt_gueltig["updated_at"]) or alt_gueltig["created_at"]).date()
            )
            if regeln.zahlungsdatum(texte) is None:
                self.bericht.sonderfaelle["Zahlungsdatum aus letzter Änderung"].append(nummer)
        for mid in plan.mahnungen:
            self.mahnung(auftrag, gueltig, alte[mid], texte)
        return gueltig

    def mahnung(
        self, auftrag: Auftrag, rechnung: Rechnung, r: dict[str, Any], texte: list[str]
    ) -> None:
        gesendet = _zeitpunkt(r["gesendet_datum"]) or _zeitpunkt(r["created_at"])
        if gesendet is None:  # pragma: no cover – created_at ist in der Altanwendung Pflicht
            raise ImportFehler(f"Auftrag {auftrag.nummer}: Mahnung ohne Datum")
        weg = Versandweg(regeln.versandweg(texte, r["version"]).value)
        zugang = gesendet.date() + timedelta(
            days=POSTLAUFZEIT_TAGE if weg == Versandweg.POST else 0
        )
        self.db.add(
            Versandauftrag(
                auftrag=auftrag,
                rechnung=rechnung,
                rechnungsnummer=rechnung.nummer,
                mahnstufe=2,
                frist=zugang + timedelta(days=MAHNFRIST_TAGE),
                empfaenger_zeilen=rechnung.empfaenger_zeilen,
                weg=weg,
                empfaenger_email=rechnung.empfaenger_email if weg == Versandweg.EMAIL else None,
                geplant_fuer=gesendet,
                status=VersandStatus.GESENDET,
                rechnung_bei_freigabe_erstellt=False,
                betreff=f"Mahnung zur Rechnung {rechnung.nummer}",
                text="Aus der Altanwendung übernommen – maßgeblich ist das archivierte PDF.",
                gesendet_am=gesendet,
                gedruckt_am=gesendet if weg == Versandweg.POST else None,
                pdf_archiv=self._pdf(auftrag.nummer, r["pdf_path"]),
            )
        )
        self.bericht.zaehler["Mahnungen → Mahnschreiben"] += 1
        self.bericht.sonderfaelle["Mahnung übernommen"].append(auftrag.nummer)


def importieren(
    quelle_url: str,
    mandant_id: uuid.UUID,
    pdf_basis: Path,
    *,
    ausfuehren: bool,
    sitzungen: Callable[[], Session] | None = None,
) -> Bericht:
    """Übernimmt alle Daten in den (leeren) Mandanten. Ohne `ausfuehren` nur Probelauf."""
    bericht = Bericht()
    quelle = create_engine(quelle_url.replace("postgresql://", "postgresql+psycopg://", 1))
    with quelle.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        alt = lesen(conn)
    quelle.dispose()

    with (sitzungen or get_sessionmaker())() as db:
        bind_mandant(db, mandant_id)
        if db.scalar(select(func.count()).select_from(Auftrag)) or db.scalar(
            select(func.count()).select_from(Organisation)
        ):
            raise ImportFehler("Der Mandant ist nicht leer – Import nur in einen neuen Mandanten.")
        lauf = _Import(db, alt, pdf_basis, bericht)
        lauf.organisationen()
        for a in alt.auftraege:
            lauf.auftrag(a)
            db.flush()
        bericht.zaehler["Aufträge gesamt"] = len(alt.auftraege)
        if ausfuehren and not bericht.fehler:
            db.commit()
            bericht.hinweise.append(f"Übernommen am {datetime.now(UTC):%Y-%m-%d %H:%M} UTC.")
        else:
            db.rollback()
            bericht.hinweise.append(
                "Probelauf – nichts gespeichert."
                if not ausfuehren
                else "Wegen Fehlern NICHTS gespeichert."
            )
    return bericht
