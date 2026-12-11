import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Literal, Self

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import EmailStr, Field, model_validator
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import object_session

from thanato.anwendung import ermittlung
from thanato.anwendung import rechnungen as rechnungslogik
from thanato.anwendung import versand as versandlogik
from thanato.anwendung.anfragen import (
    antwort_erfassen,
    beauftragung_nach_eingabe,
    geplante,
    planen,
)
from thanato.anwendung.auftraege import (
    ermittle_fahrstrecke,
    naechste_auftragsnummer,
    protokolliere,
    wiedervorlage,
    wiedervorlage_setzen,
)
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.anwendung.texte import texte
from thanato.anwendung.umstellen import an_angehoerige_umstellen
from thanato.anwendung.worker import mailer_fuer
from thanato.api.anlagen import AnlageDaten
from thanato.api.deps import AktuellerBenutzer, DbSession, Entfernung
from thanato.api.offene_posten import (
    Mahnschreiben,
    Posten,
    mahnschreiben,
    posten,
    tage_ueberfaellig,
)
from thanato.api.organisationen import OrganisationDaten, OrganisationKurz, lade_organisation
from thanato.api.rechnungen import RechnungDaten
from thanato.api.schemas import Adresse, Meldung, Modell, OptionaleAdresse, OptText, Text
from thanato.domain import zeit
from thanato.domain.anfrage import anfragbar_ab
from thanato.domain.anschrift import Geschlecht
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.ermittlung import wartet
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.gebuehren import summe
from thanato.domain.status import Aktion, AuftragStatus, erlaubte_aktionen
from thanato.domain.versandtermin import ZEITZONE
from thanato.domain.wiedervorlage import Wiedervorlage, ist_faellig
from thanato.models import (
    Angehoeriger,
    Anrede,
    Auftrag,
    Beauftragung,
    Beteiligung,
    Ereignis,
    FahrstreckeQuelle,
    MeldeadresseArt,
    OrganisationTyp,
    RechnungStatus,
    Stammdaten,
    VersandStatus,
    Versandweg,
)
from thanato.pdf import rechnung_pdf

router = APIRouter(prefix="/auftraege", tags=["auftraege"])


# --- Schemas -------------------------------------------------------------------------------


class Verstorbene(Modell):
    nachname: Text = Field(max_length=120)
    vorname: Text = Field(max_length=120)
    geburtsdatum: date
    geschlecht: Geschlecht


class AngehoerigerEingabe(OptionaleAdresse):
    id: uuid.UUID | None = None
    anrede: Anrede | None = None
    vorname: OptText = Field(default=None, max_length=120)
    nachname: Text = Field(max_length=120)
    verwandtschaft: OptText = Field(default=None, max_length=80)
    telefon: OptText = Field(default=None, max_length=50)
    email: EmailStr | None = None


class AngehoerigerDaten(AngehoerigerEingabe):
    id: uuid.UUID
    ist_rechnungsempfaenger: bool


class EmpfaengerAngehoeriger(Modell):
    art: Literal["angehoeriger"]
    index: int = Field(ge=0, description="Position in der Liste `angehoerige`")


class EmpfaengerBehoerde(Modell):
    """Eine der beteiligten Stellen (Behörde oder Betreuung)."""

    art: Literal["behoerde"]
    organisation_id: uuid.UUID


class EmpfaengerNachlass(Modell):
    """Erben unbekannt: Rechnung an den Nachlass, zugestellt über das Nachlassgericht – eine der
    beteiligten Behörden."""

    art: Literal["nachlass"]
    organisation_id: uuid.UUID


class EmpfaengerAutomatisch(Modell):
    art: Literal["automatisch"] = "automatisch"


class EmpfaengerInstitut(Modell):
    """Immer das zugeordnete Bestattungsinstitut."""

    art: Literal["bestattungsinstitut"]


EmpfaengerWahl = Annotated[
    EmpfaengerAutomatisch
    | EmpfaengerInstitut
    | EmpfaengerAngehoeriger
    | EmpfaengerBehoerde
    | EmpfaengerNachlass,
    Field(discriminator="art"),
]


class AuftragEingabe(Modell):
    nummer: int | None = Field(default=None, ge=1, description="Leer = nächste freie Nummer")
    datum: date
    uhrzeit: time
    besondere_umstaende: bool = False
    bemerkung: OptText = None
    verstorbene: Verstorbene
    einsatzort: Adresse
    meldeadresse_art: MeldeadresseArt = MeldeadresseArt.WIE_EINSATZORT
    meldeadresse: Adresse | None = Field(
        default=None, description="Nur bei `abweichend`, dann Pflicht; sonst ignoriert"
    )
    fahrstrecke_km: int | None = Field(default=None, ge=0, le=1000)
    bestattungsinstitut_id: uuid.UUID | None = None
    beauftragung_erfragen: bool = Field(
        default=False, description="Vor der Rechnung beim Institut nachfragen, ob es beauftragt ist"
    )
    angehoerige: list[AngehoerigerEingabe] = Field(default_factory=list)
    beteiligte: list[uuid.UUID] = Field(
        default_factory=list, description="Beteiligte Behörden und Betreuungen (Organisation-IDs)"
    )
    empfaenger: EmpfaengerWahl = Field(default_factory=EmpfaengerAutomatisch)

    @model_validator(mode="after")
    def _meldeadresse_pruefen(self) -> Self:
        if self.meldeadresse_art != MeldeadresseArt.ABWEICHEND:
            self.meldeadresse = None
        elif self.meldeadresse is None:
            raise ValueError("Bitte die Meldeadresse angeben oder „unbekannt“ wählen")
        return self


class Empfaenger(Modell):
    """Der wirksame Empfänger – bei „automatisch“ der, den die Regel gerade ergibt."""

    art: EmpfaengerArt
    id: uuid.UUID
    bezeichnung: str
    email: str | None
    automatisch: bool


class EreignisDaten(Modell):
    id: uuid.UUID
    zeitpunkt: datetime
    text: str
    benutzer: str | None
    benutzer_id: uuid.UUID | None
    notiz: bool = Field(description="Von Hand eingetragen; die Verfasserin kann sie löschen")


class NotizEingabe(Modell):
    text: Text = Field(max_length=10000)
    zeitpunkt: datetime | None = Field(
        default=None, description="Wann es war, z. B. ein Telefonat gestern; leer = jetzt"
    )


class VersandKurz(Modell):
    id: uuid.UUID
    rechnungsnummer: str
    gedruckt_am: datetime | None = Field(description="Brief: Zeitpunkt des ersten Drucks")
    status: VersandStatus
    weg: Versandweg
    empfaenger_email: str | None
    geplant_fuer: datetime
    gesendet_am: datetime | None
    letzter_fehler: str | None


class WiedervorlageDaten(Modell):
    am: date
    notiz: str | None
    faellig: bool


class WiedervorlageEingabe(Modell):
    am: date | None = Field(description="Leer = keine Wiedervorlage mehr")
    notiz: OptText = Field(default=None, max_length=500)
    vermerk: OptText = Field(
        default=None,
        max_length=500,
        description="Ergebnis der bisherigen Wiedervorlage – schließt sie als erledigt ab",
    )


class AuftragDaten(Modell):
    id: uuid.UUID
    nummer: int
    status: AuftragStatus
    datum: date
    uhrzeit: time
    besondere_umstaende: bool
    bemerkung: str | None
    wiedervorlage: WiedervorlageDaten | None
    institut_erfragt: bool = Field(
        description="Bei einer Auskunftsstelle erfragt, Antwort steht aus"
    )
    verstorbene: Verstorbene
    einsatzort: Adresse
    meldeadresse_art: MeldeadresseArt
    meldeadresse: Adresse | None = Field(
        description="Wirksame Meldeadresse: bei `wie_einsatzort` der Einsatzort, "
        "bei `unbekannt` leer"
    )
    fahrstrecke_km: int | None
    fahrstrecke_quelle: FahrstreckeQuelle | None
    bestattungsinstitut: OrganisationKurz | None
    beauftragung: Beauftragung
    beauftragung_ab: date | None = Field(
        description="Ab wann die Anfrage beim Institut sinnvoll ist (nur solange offen)"
    )
    anfrage_geplant_fuer: datetime | None = Field(
        description="Automatische Anfrage zur Beauftragung geht um diese Zeit hinaus"
    )
    angehoerige: list[AngehoerigerDaten]
    beteiligte: list[OrganisationDaten]
    anlagen: list[AnlageDaten]
    empfaenger_wahl: EmpfaengerArt
    empfaenger_behoerde_id: uuid.UUID | None
    empfaenger: Empfaenger | None = Field(description="Wirksamer Empfänger; leer = noch offen")
    rechnungen: list[RechnungDaten]
    verlauf: list[EreignisDaten]
    erlaubte_aktionen: list[Aktion]
    versand: VersandKurz | None = Field(description="Laufender bzw. letzter Versand der Rechnung")
    versandtermin: datetime | None = Field(
        description="Wann eine Freigabe jetzt versenden würde (nur wenn freigebbar)"
    )
    offener_posten: Posten | None = Field(
        description="Versendete, unbezahlte Rechnung mit Fälligkeit und Mahnstand – wie in den "
        "offenen Posten"
    )
    mahnschreiben: list[Mahnschreiben] = Field(
        description="Zahlungserinnerungen und Mahnungen (ohne abgebrochene), älteste zuerst"
    )


class AuftragZeile(Modell):
    id: uuid.UUID
    nummer: int
    datum: date
    status: AuftragStatus
    verstorbene: str
    empfaenger: str | None
    rechnungsnummer: str | None
    summe: Decimal | None
    tage_ueberfaellig: int | None = Field(description="Nur bei versendeten, unbezahlten Rechnungen")
    mahnpause: bool = Field(description="Bewusst zurückgestellt – überfällig, aber kein Alarm")
    wiedervorlage_am: date | None
    wiedervorlage_notiz: str | None
    wiedervorlage_faellig: bool


class Nummer(Modell):
    nummer: int


class RechnungAnlegen(Modell):
    rechnungsdatum: date
    fahrtkosten_abweichend: Decimal | None = Field(default=None, ge=0, decimal_places=2)


class Vorschauposition(Modell):
    kurz: str
    beschreibung: str
    betrag: Decimal


class Rechnungsvorschau(Modell):
    gebuehrenordnung: str
    positionen: list[Vorschauposition]
    summe: Decimal
    empfaenger: list[str]


# --- Abbildung -----------------------------------------------------------------------------


def _empfaenger(a: Auftrag) -> Empfaenger | None:
    w = wirksamer_empfaenger(a)
    if w is None:
        return None
    return Empfaenger(
        art=w.art, id=w.id, bezeichnung=w.bezeichnung, email=w.email, automatisch=w.automatisch
    )


def _meldeadresse(a: Auftrag) -> Adresse | None:
    if a.meldeadresse_art == MeldeadresseArt.WIE_EINSATZORT:
        return Adresse(
            strasse=a.einsatzort_strasse,
            hausnummer=a.einsatzort_hausnummer,
            plz=a.einsatzort_plz,
            ort=a.einsatzort_ort,
        )
    if a.meldeadresse_art == MeldeadresseArt.ABWEICHEND:
        return Adresse(
            strasse=a.melde_strasse or "",
            hausnummer=a.melde_hausnummer or "",
            plz=a.melde_plz or "",
            ort=a.melde_ort or "",
        )
    return None


def _versand(a: Auftrag) -> VersandKurz | None:
    alle = [
        v
        for v in a.versandauftraege
        if v.status != VersandStatus.ABGEBROCHEN and v.mahnstufe is None
    ]
    if not alle:
        return None
    v = max(alle, key=lambda v: v.erstellt_am)
    return VersandKurz(
        id=v.id,
        rechnungsnummer=v.rechnungsnummer,
        gedruckt_am=v.gedruckt_am,
        status=v.status,
        weg=v.weg,
        empfaenger_email=v.empfaenger_email,
        geplant_fuer=v.geplant_fuer,
        gesendet_am=v.gesendet_am,
        letzter_fehler=v.letzter_fehler,
    )


def _versandtermin(a: Auftrag) -> datetime | None:
    if a.status not in (AuftragStatus.ERFASST, AuftragStatus.ABGERECHNET):
        return None
    db = object_session(a)
    stammdaten = db.get(Stammdaten, a.mandant_id) if db else None
    if stammdaten is None:
        return None
    return versandlogik.geplanter_termin(a, stammdaten, datetime.now(UTC))


def _wiedervorlage(a: Auftrag) -> WiedervorlageDaten | None:
    w = wiedervorlage(a)
    if w is None:
        return None
    return WiedervorlageDaten(am=w.am, notiz=w.notiz, faellig=ist_faellig(w, zeit.heute()))


def _beauftragung_ab(a: Auftrag) -> date | None:
    if a.beauftragung != Beauftragung.OFFEN:
        return None
    db = object_session(a)
    s = db.get(Stammdaten, a.mandant_id) if db else None
    return anfragbar_ab(
        a.datum, s.anfrage_wartezeit_werktage if s else 2, s.bundesland if s else "BY"
    )


def _anfrage_geplant(a: Auftrag) -> datetime | None:
    db = object_session(a)
    if db is None or a.beauftragung != Beauftragung.OFFEN:
        return None
    e = geplante(db).get(a.id)
    return e.faellig_ab if e else None


def _offener_posten(a: Auftrag) -> Posten | None:
    gueltig = next(
        (
            r
            for r in a.rechnungen
            if r.status == RechnungStatus.OFFEN and r.versendet_am is not None
        ),
        None,
    )
    if gueltig is None:
        return None
    db = object_session(a)
    stammdaten = db.get(Stammdaten, a.mandant_id) if db else None
    return posten(gueltig, stammdaten, zeit.heute())


def _mahnschreiben(a: Auftrag) -> list[Mahnschreiben]:
    return [
        m
        for v in a.versandauftraege
        if v.mahnstufe is not None and v.status != VersandStatus.ABGEBROCHEN
        if (m := mahnschreiben(v)) is not None
    ]


def _daten(a: Auftrag) -> AuftragDaten:
    return AuftragDaten(
        id=a.id,
        nummer=a.nummer,
        status=a.status,
        datum=a.datum,
        uhrzeit=a.uhrzeit,
        besondere_umstaende=a.besondere_umstaende,
        bemerkung=a.bemerkung,
        wiedervorlage=_wiedervorlage(a),
        institut_erfragt=wartet(a.wiedervorlage_notiz),
        verstorbene=Verstorbene(
            nachname=a.verstorbene_nachname,
            vorname=a.verstorbene_vorname,
            geburtsdatum=a.verstorbene_geburtsdatum,
            geschlecht=a.verstorbene_geschlecht,
        ),
        einsatzort=Adresse(
            strasse=a.einsatzort_strasse,
            hausnummer=a.einsatzort_hausnummer,
            plz=a.einsatzort_plz,
            ort=a.einsatzort_ort,
        ),
        meldeadresse_art=a.meldeadresse_art,
        meldeadresse=_meldeadresse(a),
        fahrstrecke_km=a.fahrstrecke_km,
        fahrstrecke_quelle=a.fahrstrecke_quelle,
        bestattungsinstitut=(
            OrganisationKurz.model_validate(a.bestattungsinstitut)
            if a.bestattungsinstitut
            else None
        ),
        beauftragung=a.beauftragung,
        beauftragung_ab=_beauftragung_ab(a),
        anfrage_geplant_fuer=_anfrage_geplant(a),
        angehoerige=[AngehoerigerDaten.model_validate(x) for x in a.angehoerige],
        beteiligte=[OrganisationDaten.model_validate(b.organisation) for b in a.beteiligungen],
        anlagen=[AnlageDaten.aus(x) for x in a.anlagen],
        empfaenger_wahl=a.empfaenger_art,
        empfaenger_behoerde_id=a.empfaenger_behoerde_id,
        empfaenger=_empfaenger(a),
        rechnungen=[RechnungDaten.model_validate(r) for r in a.rechnungen],
        verlauf=[
            EreignisDaten(
                id=e.id,
                zeitpunkt=e.zeitpunkt,
                text=e.text,
                benutzer=e.benutzer.name if e.benutzer else None,
                benutzer_id=e.benutzer_id,
                notiz=e.notiz,
            )
            # explizit sortiert: direkt nach dem Anlegen ist die Liste noch in Einfügereihenfolge
            for e in sorted(a.ereignisse, key=lambda e: e.zeitpunkt, reverse=True)
        ],
        erlaubte_aktionen=erlaubte_aktionen(a.status),
        versand=_versand(a),
        versandtermin=_versandtermin(a),
        offener_posten=_offener_posten(a),
        mahnschreiben=_mahnschreiben(a),
    )


def _zeile(a: Auftrag) -> AuftragZeile:
    gueltig = next(
        (r for r in reversed(a.rechnungen) if r.status != RechnungStatus.STORNIERT), None
    )
    empf = _empfaenger(a)
    return AuftragZeile(
        id=a.id,
        nummer=a.nummer,
        datum=a.datum,
        status=a.status,
        verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        empfaenger=empf.bezeichnung if empf else None,
        rechnungsnummer=gueltig.nummer if gueltig else None,
        summe=gueltig.summe if gueltig else None,
        tage_ueberfaellig=(
            tage_ueberfaellig(gueltig, zeit.heute())
            if gueltig and gueltig.versendet_am and gueltig.status == RechnungStatus.OFFEN
            else None
        ),
        mahnpause=bool(gueltig and gueltig.mahnpause),
        wiedervorlage_am=a.wiedervorlage_am,
        wiedervorlage_notiz=a.wiedervorlage_notiz,
        wiedervorlage_faellig=ist_faellig(wiedervorlage(a), zeit.heute()),
    )


# --- Hilfen --------------------------------------------------------------------------------


def lade_auftrag(db: DbSession, aid: uuid.UUID) -> Auftrag:
    auftrag = db.get(Auftrag, aid)
    if auftrag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Auftrag nicht gefunden")
    return auftrag


def _fachlich(e: FachlicherFehler) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(e))


def _uebernehmen(db: DbSession, auftrag: Auftrag, e: AuftragEingabe) -> None:
    """Überträgt die Eingabe auf den Auftrag inkl. Angehörige und Empfänger."""
    alter_ort = (auftrag.einsatzort_strasse, auftrag.einsatzort_hausnummer, auftrag.einsatzort_plz)
    institut_vorher = auftrag.bestattungsinstitut
    if e.nummer is not None:
        auftrag.nummer = e.nummer
    auftrag.datum, auftrag.uhrzeit = e.datum, e.uhrzeit
    auftrag.besondere_umstaende, auftrag.bemerkung = e.besondere_umstaende, e.bemerkung
    v = e.verstorbene
    auftrag.verstorbene_nachname, auftrag.verstorbene_vorname = v.nachname, v.vorname
    auftrag.verstorbene_geburtsdatum = v.geburtsdatum
    auftrag.verstorbene_geschlecht = v.geschlecht
    o = e.einsatzort
    auftrag.einsatzort_strasse, auftrag.einsatzort_hausnummer = o.strasse, o.hausnummer
    auftrag.einsatzort_plz, auftrag.einsatzort_ort = o.plz, o.ort
    auftrag.meldeadresse_art = e.meldeadresse_art
    m = e.meldeadresse
    auftrag.melde_strasse = m.strasse if m else None
    auftrag.melde_hausnummer = m.hausnummer if m else None
    auftrag.melde_plz = m.plz if m else None
    auftrag.melde_ort = m.ort if m else None

    ort_geaendert = alter_ort != (o.strasse, o.hausnummer, o.plz)
    if e.fahrstrecke_km is not None and e.fahrstrecke_km != auftrag.fahrstrecke_km:
        auftrag.fahrstrecke_km, auftrag.fahrstrecke_quelle = (
            e.fahrstrecke_km,
            FahrstreckeQuelle.MANUELL,
        )
    elif ort_geaendert and auftrag.fahrstrecke_quelle == FahrstreckeQuelle.BERECHNET:
        # Eine berechnete Strecke zum alten Einsatzort wäre falsch – lieber neu berechnen.
        auftrag.fahrstrecke_km = auftrag.fahrstrecke_quelle = None
    elif e.fahrstrecke_km is None and auftrag.fahrstrecke_quelle == FahrstreckeQuelle.MANUELL:
        auftrag.fahrstrecke_km = auftrag.fahrstrecke_quelle = None

    if e.bestattungsinstitut_id is not None:
        inst = lade_organisation(db, e.bestattungsinstitut_id)
        if inst.typ != OrganisationTyp.BESTATTUNGSINSTITUT:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Kein Bestattungsinstitut")
        auftrag.bestattungsinstitut = inst
    else:
        auftrag.bestattungsinstitut = None
    beauftragung_nach_eingabe(auftrag, e.beauftragung_erfragen, institut_vorher)

    # Angehörige abgleichen: mit id = ändern, ohne id = neu, fehlend = löschen
    vorhanden = {a.id: a for a in auftrag.angehoerige}
    neue_liste: list[Angehoeriger] = []
    for eingabe in e.angehoerige:
        werte = eingabe.model_dump(exclude={"id"})
        if eingabe.id is not None:
            if eingabe.id not in vorhanden:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "Unbekannter Angehöriger"
                )
            ang = vorhanden[eingabe.id]
            for feld, wert in werte.items():
                setattr(ang, feld, wert)
        else:
            ang = Angehoeriger(**werte)
        ang.reihenfolge = len(neue_liste)
        neue_liste.append(ang)
    for ang in auftrag.angehoerige:
        ang.ist_rechnungsempfaenger = False
    db.flush()  # Empfänger-Markierung erst lösen, dann neu setzen (eindeutiger Index)
    auftrag.angehoerige = neue_liste

    _beteiligte_uebernehmen(db, auftrag, e.beteiligte)
    _empfaenger_uebernehmen(db, auftrag, e.empfaenger, neue_liste)


_BETEILIGTE_TYPEN = (OrganisationTyp.BEHOERDE, OrganisationTyp.BETREUUNG)


def _beteiligte_uebernehmen(db: DbSession, auftrag: Auftrag, ids: list[uuid.UUID]) -> None:
    """Gleicht die beteiligten Stellen ab. Vorhandene Einträge werden wiederverwendet – sonst
    kollidierten Löschen und Neuanlegen derselben Stelle am eindeutigen Index."""
    vorhanden = {b.organisation_id: b for b in auftrag.beteiligungen}
    neu: list[Beteiligung] = []
    for i, oid in enumerate(dict.fromkeys(ids)):  # doppelte ignorieren, Reihenfolge behalten
        b = vorhanden.get(oid)
        if b is None:
            org = lade_organisation(db, oid)
            if org.typ not in _BETEILIGTE_TYPEN:
                raise _ungueltig("Beteiligt sein können nur Behörden und Betreuungen")
            b = Beteiligung(organisation=org, organisation_id=org.id)
        b.reihenfolge = i
        neu.append(b)
    auftrag.beteiligungen = neu


def _ungueltig(meldung: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, meldung)


def _empfaenger_uebernehmen(
    db: DbSession, auftrag: Auftrag, wahl: EmpfaengerWahl, angehoerige: list[Angehoeriger]
) -> None:
    # Erst prüfen und laden, dann Art und Behörde gemeinsam setzen: Das Laden kann ein
    # Zwischenspeichern auslösen, und dabei muss „Art = Behörde ⇔ Behörde gesetzt“ stimmen.
    behoerde = None
    match wahl:
        case EmpfaengerAngehoeriger(index=i):
            if i >= len(angehoerige):
                raise _ungueltig("Empfänger existiert nicht")
            angehoerige[i].ist_rechnungsempfaenger = True
        case EmpfaengerBehoerde(organisation_id=oid):
            behoerde = next(
                (b.organisation for b in auftrag.beteiligungen if b.organisation_id == oid), None
            )
            if behoerde is None:
                raise _ungueltig("Empfänger kann nur eine beteiligte Behörde oder Betreuung sein")
        case EmpfaengerNachlass(organisation_id=oid):
            behoerde = next(
                (b.organisation for b in auftrag.beteiligungen if b.organisation_id == oid), None
            )
            if behoerde is None or behoerde.typ != OrganisationTyp.BEHOERDE:
                raise _ungueltig("Das Nachlassgericht muss als beteiligte Behörde eingetragen sein")
        case EmpfaengerInstitut():
            inst = auftrag.bestattungsinstitut
            if inst is None:
                raise _ungueltig("Es ist kein Bestattungsinstitut zugeordnet")
            if not inst.rechnungsmodus.nimmt_an:
                raise _ungueltig(f"{inst.name} nimmt keine Rechnungen an")
    auftrag.empfaenger_art = EmpfaengerArt(wahl.art)
    auftrag.empfaenger_behoerde = behoerde


_NUMMER_VERGEBEN = "Diese Auftragsnummer ist schon vergeben."


def _pruefe_nummer_frei(db: DbSession, nummer: int, auftrag_id: uuid.UUID | None) -> None:
    vorhanden = db.scalar(select(Auftrag.id).where(Auftrag.nummer == nummer))
    if vorhanden is not None and vorhanden != auftrag_id:
        raise HTTPException(status.HTTP_409_CONFLICT, _NUMMER_VERGEBEN)


@contextmanager
def _nummernkonflikt_abfangen(db: DbSession) -> Iterator[None]:
    """Fängt den seltenen Fall ab, dass zwei Anfragen gleichzeitig dieselbe Nummer vergeben."""
    try:
        yield
    except IntegrityError as e:
        db.rollback()
        if "auftrag_mandant_id_nummer_key" in str(e.orig):
            raise HTTPException(status.HTTP_409_CONFLICT, _NUMMER_VERGEBEN) from e
        raise


# --- Endpunkte -----------------------------------------------------------------------------


@router.get("")
def liste(
    _b: AktuellerBenutzer,
    db: DbSession,
    status_filter: Annotated[AuftragStatus | None, Query(alias="status")] = None,
    suche: str | None = None,
    nur_wiedervorlage: Annotated[
        bool, Query(alias="wiedervorlage", description="Nur mit Wiedervorlage, früheste zuerst")
    ] = False,
) -> list[AuftragZeile]:
    abfrage = select(Auftrag)
    if nur_wiedervorlage:
        abfrage = abfrage.where(Auftrag.wiedervorlage_am.is_not(None)).order_by(
            Auftrag.wiedervorlage_am, Auftrag.nummer
        )
    else:
        abfrage = abfrage.order_by(Auftrag.nummer.desc())
    if status_filter:
        abfrage = abfrage.where(Auftrag.status == status_filter)
    if suche and (s := suche.strip()):
        bedingungen: list[ColumnElement[bool]] = [
            Auftrag.verstorbene_nachname.ilike(f"%{s}%"),
            Auftrag.verstorbene_vorname.ilike(f"%{s}%"),
        ]
        if s.isdigit():
            bedingungen.append(Auftrag.nummer == int(s))
        abfrage = abfrage.where(or_(*bedingungen))
    return [_zeile(a) for a in db.scalars(abfrage).unique()]


@router.get("/naechste-nummer")
def naechste_nummer(_b: AktuellerBenutzer, db: DbSession) -> Nummer:
    return Nummer(nummer=naechste_auftragsnummer(db))


@router.post("", status_code=status.HTTP_201_CREATED)
def anlegen(
    eingabe: AuftragEingabe, benutzer: AktuellerBenutzer, db: DbSession, dienst: Entfernung
) -> AuftragDaten:
    nummer = eingabe.nummer or naechste_auftragsnummer(db)
    _pruefe_nummer_frei(db, nummer, None)
    with _nummernkonflikt_abfangen(db):
        auftrag = Auftrag(nummer=nummer, angehoerige=[])
        db.add(auftrag)
        _uebernehmen(db, auftrag, eingabe)
        protokolliere(auftrag, benutzer, f"Auftrag {auftrag.nummer} angelegt")
        planen(db, auftrag, db.get(Stammdaten, benutzer.mandant_id), datetime.now(UTC))
        if auftrag.fahrstrecke_km is None and dienst is not None:
            try:
                stammdaten = db.get(Stammdaten, benutzer.mandant_id)
                ermittle_fahrstrecke(auftrag, stammdaten, dienst, benutzer)
            except FachlicherFehler as e:
                protokolliere(auftrag, None, f"Fahrstrecke nicht automatisch ermittelt: {e}")
        db.commit()
    return _daten(auftrag)


@router.get("/{aid}")
def lesen(aid: uuid.UUID, _b: AktuellerBenutzer, db: DbSession) -> AuftragDaten:
    return _daten(lade_auftrag(db, aid))


@router.put("/{aid}")
def aendern(
    aid: uuid.UUID, eingabe: AuftragEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    auftrag = lade_auftrag(db, aid)
    if eingabe.nummer is not None:
        _pruefe_nummer_frei(db, eingabe.nummer, auftrag.id)
    with _nummernkonflikt_abfangen(db):
        _uebernehmen(db, auftrag, eingabe)
        protokolliere(auftrag, benutzer, "Auftrag geändert")
        planen(db, auftrag, db.get(Stammdaten, benutzer.mandant_id), datetime.now(UTC))
        db.commit()
    return _daten(auftrag)


@router.post("/{aid}/fahrstrecke", responses={409: {"model": Meldung}})
def fahrstrecke_berechnen(
    aid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession, dienst: Entfernung
) -> AuftragDaten:
    auftrag = lade_auftrag(db, aid)
    try:
        ermittle_fahrstrecke(auftrag, db.get(Stammdaten, benutzer.mandant_id), dienst, benutzer)
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return _daten(auftrag)


@router.put("/{aid}/wiedervorlage", responses={409: {"model": Meldung}})
def wiedervorlage_aendern(
    aid: uuid.UUID, eingabe: WiedervorlageEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Wiedervorlage setzen, ändern oder als erledigt abschließen (mit Vermerk im Verlauf)."""
    auftrag = lade_auftrag(db, aid)
    neu = Wiedervorlage(eingabe.am, eingabe.notiz) if eingabe.am else None
    try:
        wiedervorlage_setzen(auftrag, benutzer, neu, eingabe.vermerk, zeit.heute())
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return _daten(auftrag)


@router.post(
    "/{aid}/notizen", status_code=status.HTTP_201_CREATED, responses={409: {"model": Meldung}}
)
def notiz_hinzufuegen(
    aid: uuid.UUID, eingabe: NotizEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Eigener Eintrag im Verlauf, etwa eine E-Mail-Unterhaltung oder ein Telefonat."""
    auftrag = lade_auftrag(db, aid)
    jetzt = datetime.now(UTC)
    if eingabe.zeitpunkt is not None and eingabe.zeitpunkt > jetzt + timedelta(minutes=5):
        raise _fachlich(FachlicherFehler("Eine Notiz kann nicht in der Zukunft liegen."))
    auftrag.ereignisse.append(
        Ereignis(
            benutzer_id=benutzer.id,
            text=eingabe.text,
            notiz=True,
            zeitpunkt=eingabe.zeitpunkt or jetzt,
        )
    )
    db.commit()
    return _daten(auftrag)


@router.delete("/{aid}/notizen/{eid}", responses={409: {"model": Meldung}})
def notiz_loeschen(
    aid: uuid.UUID, eid: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    auftrag = lade_auftrag(db, aid)
    ereignis = next((e for e in auftrag.ereignisse if e.id == eid), None)
    if ereignis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Eintrag nicht gefunden")
    if not ereignis.notiz:
        raise _fachlich(FachlicherFehler("Einträge des Protokolls lassen sich nicht löschen."))
    if ereignis.benutzer_id != benutzer.id:
        raise _fachlich(FachlicherFehler("Nur eigene Notizen lassen sich löschen."))
    auftrag.ereignisse.remove(ereignis)
    db.commit()
    return _daten(auftrag)


class AntwortEingabe(Modell):
    bestaetigt: bool
    neues_institut_id: uuid.UUID | None = Field(
        default=None, description="Nicht beauftragt, aber ein anderes Institut"
    )
    dort_erfragen: bool = Field(default=False, description="Beim neuen Institut ebenfalls anfragen")
    notiz: OptText = Field(default=None, max_length=2000)


class ErmittlungVorschau(Modell):
    stelle_id: uuid.UUID
    stelle: str
    email: str
    betreff: str
    text: str


class Ermittlung(Modell):
    stelle_id: uuid.UUID


class Ermittelt(Modell):
    institut_id: uuid.UUID | None = Field(
        default=None, description="Leer: Die Stelle konnte kein Institut nennen"
    )
    vermerk: OptText = Field(default=None, max_length=500)


@router.get("/{aid}/institut-erfragen", responses={409: {"model": Meldung}})
def institut_erfragen_vorschau(
    aid: uuid.UUID, stelle_id: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession
) -> ErmittlungVorschau:
    """Die Mail an die Auskunftsstelle, wie sie hinausgehen würde."""
    auftrag, stelle = lade_auftrag(db, aid), lade_organisation(db, stelle_id)
    try:
        m = ermittlung.mail(auftrag, stelle, db.get(Stammdaten, benutzer.mandant_id))
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    return ErmittlungVorschau(
        stelle_id=stelle.id, stelle=stelle.name, email=stelle.email or "", betreff=m.betreff,
        text=m.text,
    )  # fmt: skip


@router.post("/{aid}/institut-erfragen", responses={409: {"model": Meldung}})
def institut_erfragen(
    aid: uuid.UUID, eingabe: Ermittlung, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Bei der Auskunftsstelle erfragen, welches Institut beauftragt wurde – sofort."""
    auftrag, stelle = lade_auftrag(db, aid), lade_organisation(db, eingabe.stelle_id)
    try:
        mailer, absender = mailer_fuer(db, benutzer.mandant_id)
        ermittlung.erfragen(
            auftrag,
            stelle,
            db.get(Stammdaten, benutzer.mandant_id),
            mailer,
            absender,
            benutzer,
            zeit.heute(),
        )
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    except Exception as e:  # Versand gescheitert: nichts wurde geändert
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"Versand fehlgeschlagen: {e}") from e
    db.commit()
    return _daten(auftrag)


@router.post("/{aid}/institut-ermittelt", responses={409: {"model": Meldung}})
def institut_ermittelt(
    aid: uuid.UUID, eingabe: Ermittelt, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Antwort der Auskunftsstelle: genanntes Institut (gilt als beauftragt) oder keine Auskunft."""
    auftrag = lade_auftrag(db, aid)
    institut = lade_organisation(db, eingabe.institut_id) if eingabe.institut_id else None
    try:
        ermittlung.ermittelt(auftrag, institut, benutzer, eingabe.vermerk, zeit.heute())
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return _daten(auftrag)


class UmstellenEingabe(Modell):
    grund: Text = Field(default="Institut zahlt nicht", min_length=1, max_length=500)
    institut_sperren: bool = Field(
        default=False, description="Institut künftig als „nimmt keine Rechnungen an“ führen"
    )


@router.post("/{aid}/an-angehoerige", responses={409: {"model": Meldung}})
def an_angehoerige(
    aid: uuid.UUID, eingabe: UmstellenEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Institut zahlt nicht bzw. Erben des Nachlasses bekannt: Rechnung stornieren, Angehörige
    werden Empfänger. Danach liegt der Auftrag wieder zur Freigabe bereit."""
    auftrag = lade_auftrag(db, aid)
    try:
        an_angehoerige_umstellen(
            db, auftrag, benutzer, eingabe.grund, eingabe.institut_sperren, zeit.heute()
        )
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    db.commit()
    return _daten(auftrag)


@router.post("/{aid}/beauftragung", responses={409: {"model": Meldung}})
def beauftragung_antwort(
    aid: uuid.UUID, eingabe: AntwortEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Antwort des Instituts auf die Anfrage zur Beauftragung erfassen."""
    auftrag = lade_auftrag(db, aid)
    neu = (
        lade_organisation(db, eingabe.neues_institut_id)
        if eingabe.neues_institut_id and not eingabe.bestaetigt
        else None
    )
    try:
        antwort_erfassen(
            auftrag,
            benutzer,
            bestaetigt=eingabe.bestaetigt,
            neues_institut=neu,
            dort_erfragen=eingabe.dort_erfragen,
            notiz=eingabe.notiz or None,
            heute=zeit.heute(),
        )
        planen(db, auftrag, db.get(Stammdaten, benutzer.mandant_id), datetime.now(UTC))
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    db.commit()
    return _daten(auftrag)


class EinzelFreigabe(Modell):
    sofort: bool = False


@router.post("/{aid}/freigabe", responses={409: {"model": Meldung}})
def freigeben(
    aid: uuid.UUID, eingabe: EinzelFreigabe, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    auftrag = lade_auftrag(db, aid)
    try:
        versandlogik.freigeben(
            db,
            auftrag,
            db.get(Stammdaten, benutzer.mandant_id),
            benutzer,
            datetime.now(UTC),
            sofort=eingabe.sofort,
        )
        db.commit()
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    return _daten(auftrag)


class SelbstVerschickt(Modell):
    am: date
    weg: Versandweg
    notiz: OptText = Field(default=None, max_length=500)


@router.post("/{aid}/selbst-verschickt", responses={409: {"model": Meldung}})
def selbst_verschickt(
    aid: uuid.UUID, eingabe: SelbstVerschickt, benutzer: AktuellerBenutzer, db: DbSession
) -> AuftragDaten:
    """Schon erstellte Rechnung, die die Praxis selbst verschickt hat – Thanato sendet nichts."""
    auftrag = lade_auftrag(db, aid)
    try:
        versandlogik.selbst_verschickt_erfassen(
            auftrag, benutzer, eingabe.am, eingabe.weg, eingabe.notiz, zeit.heute()
        )
        db.commit()
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    return _daten(auftrag)


@router.get(
    "/{aid}/rechnungsvorschau.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}, 409: {"model": Meldung}},
)
def rechnungsvorschau_pdf(
    aid: uuid.UUID,
    benutzer: AktuellerBenutzer,
    db: DbSession,
    fahrtkosten_abweichend: Annotated[Decimal | None, Query(ge=0)] = None,
) -> Response:
    """PDF-Entwurf (Wasserzeichen, ohne GiroCode) – wird nicht gespeichert. Bei Briefen mit
    Begleitschreiben, so wie heute gedruckt würde; bei E-Mails mit dem geplanten Versandtag."""
    auftrag = lade_auftrag(db, aid)
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    jetzt = datetime.now(UTC)
    try:
        if stammdaten is None:
            raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
        wirksam, weg = versandlogik.empfaenger_und_weg(auftrag)
        tag = (
            (
                versandlogik.geplanter_termin(auftrag, stammdaten, jetzt)
                if weg == Versandweg.EMAIL
                else jetzt
            )
            .astimezone(ZEITZONE)
            .date()
        )
        entwurf = rechnungslogik.rechnung_entwurf(auftrag, stammdaten, tag, fahrtkosten_abweichend)
        if weg == Versandweg.POST:
            betreff, text = texte(wirksam, entwurf, weg)
            inhalt = versandlogik.begleitbrief_pdf(entwurf, betreff, text, entwurf=True)
        else:
            inhalt = rechnung_pdf(entwurf, entwurf=True)
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    return Response(
        inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Entwurf_{entwurf.nummer}.pdf"'},
    )


@router.get("/{aid}/rechnungsvorschau", responses={409: {"model": Meldung}})
def rechnungsvorschau(
    aid: uuid.UUID,
    benutzer: AktuellerBenutzer,
    db: DbSession,
    fahrtkosten_abweichend: Annotated[Decimal | None, Query(ge=0)] = None,
) -> Rechnungsvorschau:
    auftrag = lade_auftrag(db, aid)
    stammdaten = db.get(Stammdaten, benutzer.mandant_id)
    try:
        if stammdaten is None:
            raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
        ordnung, positionen = rechnungslogik.berechne(auftrag, stammdaten, fahrtkosten_abweichend)
        zeilen, _ = rechnungslogik.empfaenger(auftrag)
    except FachlicherFehler as e:
        raise _fachlich(e) from e
    return Rechnungsvorschau(
        gebuehrenordnung=ordnung.kennung,
        positionen=[Vorschauposition.model_validate(p) for p in positionen],
        summe=summe(positionen),
        empfaenger=zeilen,
    )


@router.post(
    "/{aid}/rechnungen", status_code=status.HTTP_201_CREATED, responses={409: {"model": Meldung}}
)
def rechnung_erstellen(
    aid: uuid.UUID, eingabe: RechnungAnlegen, benutzer: AktuellerBenutzer, db: DbSession
) -> RechnungDaten:
    auftrag = lade_auftrag(db, aid)
    try:
        rechnung = rechnungslogik.erstelle_rechnung(
            auftrag,
            db.get(Stammdaten, benutzer.mandant_id),
            benutzer,
            eingabe.rechnungsdatum,
            eingabe.fahrtkosten_abweichend,
        )
        db.commit()
    except FachlicherFehler as e:
        db.rollback()
        raise _fachlich(e) from e
    except IntegrityError as e:  # gleichzeitig erstellte zweite Rechnung
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Für diesen Auftrag gibt es bereits eine Rechnung."
        ) from e
    return RechnungDaten.model_validate(rechnung)
