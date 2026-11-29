"""Erfundene Demodaten für Entwicklung, öffentliche Demo und Screenshots.

Die Daten entstehen über dieselbe Anwendungslogik wie in der App (Gebührenberechnung,
Statusmaschine, Rechnungserstellung) und sind damit fachlich korrekt. Ein fester Zufallswert sorgt
dafür, dass jeder Lauf denselben Bestand erzeugt; Datumsangaben sind relativ zu heute, damit die
Demo immer aktuell wirkt.

Alle Personen, Firmen und Behörden sind erfunden.
"""

import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import holidays
from sqlalchemy import select
from sqlalchemy.orm import Session

from thanato.anwendung import mahnwesen
from thanato.anwendung import versand as versandlogik
from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.rechnungen import (
    erstelle_rechnung,
    gueltige_rechnung,
    markiere_bezahlt,
    storniere,
)
from thanato.db import bind_mandant
from thanato.domain import zeit
from thanato.domain.anschrift import Geschlecht
from thanato.domain.empfaenger import EmpfaengerArt, InstitutRechnungen
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.models import (
    Angehoeriger,
    Anrede,
    Auftrag,
    Benutzer,
    Beteiligung,
    FahrstreckeQuelle,
    Mandant,
    MeldeadresseArt,
    Organisation,
    OrganisationTyp,
    Rechnung,
    Stammdaten,
)
from thanato.security import hash_passwort

DEMO_EMAIL = "demo@thanato.example"
ORT = ("Musterstadt", "80331")

VORNAMEN_W = ["Anna", "Maria", "Elisabeth", "Gertrud", "Helga", "Ingrid", "Renate", "Ursula"]
VORNAMEN_M = ["Hans", "Josef", "Karl", "Walter", "Günter", "Heinrich", "Manfred", "Werner"]
NACHNAMEN = [
    "Beispiel", "Muster", "Probst", "Exner", "Vorlage", "Demmer", "Testfeld", "Platzhalter",
    "Fiktiv", "Ersatz", "Modell", "Schablone",
]  # fmt: skip
STRASSEN = ["Ahornweg", "Birkenstraße", "Lindenallee", "Am Mühlbach", "Kastanienring", "Uferweg"]
VERWANDTSCHAFT = ["Tochter", "Sohn", "Ehefrau", "Ehemann", "Nichte", "Bruder"]


@dataclass(frozen=True)
class Fall:
    """Ein Demofall. `vor_tagen` ist der Abstand des Leistungstags zu heute."""

    vor_tagen: int
    uhrzeit: time
    km: int
    empfaenger: (
        str  # "angehoeriger", "angehoeriger_email", "institut", "weiterleitung", "behoerde", ""
    )
    # erfasst | abgerechnet | freigegeben | versendet | bezahlt | storno_neu | erinnert | pausiert
    # | ausgebucht
    ziel: str
    besondere_umstaende: bool = False
    manuell: bool = False
    fahrtkosten_anteilig: Decimal | None = None
    haushalt: int | None = None  # gleiche Nummer = gleicher Einsatzort
    melde: str = "wie"  # "wie" Einsatzort, "abweichend" (Angehörige wohnen dort), "unbekannt"


def _letzter_feiertag(heute: date) -> date:
    tage = holidays.country_holidays("DE", subdiv="BY", years=[heute.year - 1, heute.year])
    return max(d for d in tage if d < heute - timedelta(days=3))


def _letzter_samstag(heute: date, mindestens_vor: int) -> date:
    d = heute - timedelta(days=mindestens_vor)
    return d - timedelta(days=(d.weekday() - 5) % 7)


def _faelle(heute: date) -> list[tuple[date, Fall]]:
    feste = [
        (2, Fall(2, time(14, 10), 4, "angehoeriger", "freigegeben")),
        (1, Fall(1, time(3, 40), 9, "", "erfasst")),
        (3, Fall(3, time(16, 45), 14, "angehoeriger", "erfasst", manuell=True)),
        (5, Fall(5, time(21, 15), 12, "institut", "versendet", melde="abweichend")),
        (12, Fall(12, time(23, 50), 31, "angehoeriger", "versendet", melde="abweichend")),
        (20, Fall(20, time(7, 20), 1, "behoerde", "bezahlt", besondere_umstaende=True,
                  melde="unbekannt")),
        (25, Fall(25, time(16, 0), 18, "angehoeriger_email", "bezahlt")),
        (30, Fall(30, time(5, 30), 8, "angehoeriger", "storno_neu")),
        (33, Fall(33, time(10, 5), 6, "angehoeriger", "versendet",
                  fahrtkosten_anteilig=Decimal("5.12"), haushalt=1)),
        (33, Fall(33, time(10, 5), 6, "angehoeriger", "abgerechnet",
                  fahrtkosten_anteilig=Decimal("5.11"), haushalt=1)),
        # Mahnwesen und Übersicht: Institut im Verzug (Schonfrist läuft), Erinnerung fällig,
        # erinnert (Frist läuft), Institut zum Nachfassen, erinnert und pausiert, ausgebucht
        (42, Fall(42, time(17, 40), 13, "institut", "versendet")),
        (50, Fall(50, time(13, 20), 7, "angehoeriger_email", "versendet")),
        (60, Fall(60, time(8, 50), 10, "angehoeriger_email", "erinnert")),
        (70, Fall(70, time(19, 5), 5, "institut", "versendet")),
        (80, Fall(80, time(6, 15), 15, "angehoeriger_email", "pausiert")),
        (120, Fall(120, time(1, 30), 3, "angehoeriger_email", "ausgebucht")),
    ]  # fmt: skip
    ergebnis = [(heute - timedelta(days=t), f) for t, f in feste]
    samstag = _letzter_samstag(heute, 8)
    ergebnis.append(
        (samstag, Fall((heute - samstag).days, time(10, 30), 2, "angehoeriger", "versendet"))
    )
    feiertag = _letzter_feiertag(heute)
    ergebnis.append(
        (feiertag, Fall((heute - feiertag).days, time(11, 0), 6, "weiterleitung", "bezahlt"))
    )

    # Ältere, bereits bezahlte Fälle mit gemischten Eigenschaften
    rng = random.Random(42)
    for i in range(8):
        tage = 45 + i * 9 + rng.randint(0, 5)
        stunde = rng.choice([2, 6, 9, 11, 13, 15, 18, 20, 22])
        ergebnis.append((
            heute - timedelta(days=tage),
            Fall(
                tage,
                time(stunde, rng.choice([0, 15, 30, 45])),
                rng.choice([1, 3, 4, 7, 9, 11, 16, 22, 27]),
                rng.choice(["angehoeriger", "angehoeriger", "institut", "weiterleitung"]),
                "bezahlt",
                besondere_umstaende=rng.random() < 0.15,
            ),
        ))  # fmt: skip
    return sorted(ergebnis, key=lambda x: (x[0], x[1].uhrzeit))


def _zeitpunkt(tag: date, uhr: time = time(9)) -> datetime:
    return datetime.combine(tag, uhr, tzinfo=UTC)


def _datiere_letztes_ereignis(auftrag: Auftrag, wann: datetime) -> None:
    auftrag.ereignisse[-1].zeitpunkt = wann


def _gueltige(auftrag: Auftrag) -> Rechnung:
    rechnung = gueltige_rechnung(auftrag)
    if rechnung is None:
        raise RuntimeError(f"Demo: Auftrag {auftrag.nummer} hat keine gültige Rechnung")
    return rechnung


def _versenden(
    db: Session, auftrag: Auftrag, stammdaten: Stammdaten, benutzer: Benutzer, an: date
) -> None:
    """Sofort freigeben und als versendet erfassen – datiert auf den Versandtag."""
    jetzt = _zeitpunkt(an)
    va = versandlogik.freigeben(db, auftrag, stammdaten, benutzer, jetzt, sofort=True)
    _datiere_letztes_ereignis(auftrag, jetzt)
    db.flush()
    versandlogik.als_versendet_erfassen(db, va, None, jetzt)
    _datiere_letztes_ereignis(auftrag, jetzt + timedelta(minutes=1))
    db.flush()


def _mahnen(
    db: Session, rechnung: Rechnung, stammdaten: Stammdaten, benutzer: Benutzer, an: date
) -> date:
    """Fällige Mahnstufe per E-Mail freigeben und versenden. Gibt die neue Frist zurück."""
    jetzt = _zeitpunkt(an)
    va = mahnwesen.mahnung_freigeben(db, rechnung, stammdaten, benutzer, jetzt)
    _datiere_letztes_ereignis(rechnung.auftrag, jetzt)
    db.flush()
    versandlogik.als_versendet_erfassen(db, va, None, jetzt)
    _datiere_letztes_ereignis(rechnung.auftrag, jetzt + timedelta(minutes=1))
    db.flush()
    if va.frist is None:  # pragma: no cover
        raise RuntimeError("Mahnschreiben ohne Frist")
    return va.frist


def demo_anlegen(db: Session, passwort: str, heute: date | None = None) -> Mandant | None:
    """Legt die Demo-Praxis mit Beispieldaten an. Gibt None zurück, wenn es sie schon gibt."""
    if db.scalar(select(Benutzer).where(Benutzer.email == DEMO_EMAIL)):
        return None
    heute = heute or zeit.heute()
    rng = random.Random(7)
    rng_melde = random.Random(11)  # eigener Generator: ändert die übrigen Demodaten nicht

    mandant = Mandant(name="Demo-Praxis")
    db.add(mandant)
    db.flush()
    benutzer = Benutzer(
        mandant_id=mandant.id,
        email=DEMO_EMAIL,
        name="Dr. Erika Musterfrau",
        passwort_hash=hash_passwort(passwort),
    )
    db.add(benutzer)
    bind_mandant(db, mandant.id)

    stammdaten = Stammdaten(
        mandant_id=mandant.id,
        praxisname="Dr. med. Erika Musterfrau",
        berufsbezeichnung="Ärztin für Allgemeinmedizin",
        strasse="Praxisweg",
        hausnummer="1",
        plz=ORT[1],
        ort=ORT[0],
        telefon="0123 456789",
        email="praxis@thanato.example",
        iban="DE89370400440532013000",
        bic="COBADEFFXXX",
        steuernummer="000/000/00000",
        bundesland="BY",
    )
    db.add(stammdaten)

    def org(
        typ: OrganisationTyp,
        name: str,
        strasse: str,
        email: str,
        modus: InstitutRechnungen = InstitutRechnungen.DIREKT,
    ) -> Organisation:
        o = Organisation(
            typ=typ, name=name, strasse=strasse, hausnummer=str(rng.randint(1, 40)), plz=ORT[1],
            ort=ORT[0], email=email, rechnungsmodus=modus,
        )  # fmt: skip
        db.add(o)
        return o

    institut = org(
        OrganisationTyp.BESTATTUNGSINSTITUT,
        "Bestattungen Mustermann",
        "Friedhofstraße",
        "info@bestattungen-mustermann.example",
    )
    weiterleitung = org(
        OrganisationTyp.BESTATTUNGSINSTITUT,
        "Bestattungshaus Beispiel",
        "Am Kirchplatz",
        "kontakt@bestattungshaus-beispiel.example",
        InstitutRechnungen.WEITERLEITUNG,
    )
    # Nimmt keine Rechnungen an: Die Regel wählt dann automatisch die Angehörigen.
    an_angehoerige = org(
        OrganisationTyp.BESTATTUNGSINSTITUT,
        "Pietät Exempel",
        "Talweg",
        "pietaet@exempel.example",
        InstitutRechnungen.AN_ANGEHOERIGE,
    )
    behoerde = org(
        OrganisationTyp.BEHOERDE,
        "Gesundheitsamt Musterstadt",
        "Rathausplatz",
        "gesundheitsamt@musterstadt.example",
    )
    polizei = org(
        OrganisationTyp.BEHOERDE,
        "Polizeiinspektion Musterstadt",
        "Wachstraße",
        "pi@musterstadt.example",
    )
    betreuerin = org(
        OrganisationTyp.BETREUUNG, "Sabine Vorbild", "Lindenallee", "vorbild@betreuung.example"
    )
    betreuerin.anrede, betreuerin.vorname, betreuerin.nachname = Anrede.FRAU, "Sabine", "Vorbild"
    db.flush()

    haushalte: dict[int, tuple[str, str]] = {}
    for nummer, (tag, fall) in enumerate(_faelle(heute), start=1001):
        weiblich = rng.random() < 0.5
        nachname = rng.choice(NACHNAMEN)
        if fall.haushalt is not None:
            strasse, hausnummer = haushalte.setdefault(
                fall.haushalt, (rng.choice(STRASSEN), str(rng.randint(1, 60)))
            )
        else:
            strasse, hausnummer = rng.choice(STRASSEN), str(rng.randint(1, 60))

        auftrag = Auftrag(
            nummer=nummer,
            datum=tag,
            uhrzeit=fall.uhrzeit,
            besondere_umstaende=fall.besondere_umstaende,
            verstorbene_nachname=nachname,
            verstorbene_vorname=rng.choice(VORNAMEN_W if weiblich else VORNAMEN_M),
            verstorbene_geburtsdatum=date(
                rng.randint(1928, 1960), rng.randint(1, 12), rng.randint(1, 28)
            ),
            verstorbene_geschlecht=Geschlecht.WEIBLICH if weiblich else Geschlecht.MAENNLICH,
            einsatzort_strasse=strasse,
            einsatzort_hausnummer=hausnummer,
            einsatzort_plz=ORT[1],
            einsatzort_ort=ORT[0],
            fahrstrecke_km=fall.km,
            fahrstrecke_quelle=FahrstreckeQuelle.MANUELL
            if fall.manuell
            else FahrstreckeQuelle.BERECHNET,
            angehoerige=[],
        )
        # Empfänger ergibt sich bei allen Fällen außer der Behörde automatisch aus der Regel.
        auftrag.bestattungsinstitut = {
            "institut": institut, "weiterleitung": weiterleitung,
            "angehoeriger": an_angehoerige, "angehoeriger_email": an_angehoerige,
        }.get(fall.empfaenger)  # fmt: skip
        angehoerige = Angehoeriger(
            vorname=rng.choice(VORNAMEN_W + VORNAMEN_M),
            nachname=nachname,
            verwandtschaft=rng.choice(VERWANDTSCHAFT),
            telefon=f"0123 {rng.randint(100000, 999999)}",
            email=f"{nachname.lower()}.{nummer}@mail.example",
        )
        if fall.empfaenger != "angehoeriger_email":
            angehoerige.strasse, angehoerige.hausnummer = (
                rng.choice(STRASSEN),
                str(rng.randint(1, 60)),
            )
            angehoerige.plz, angehoerige.ort = ORT[1], ORT[0]
        if fall.melde == "abweichend":
            auftrag.meldeadresse_art = MeldeadresseArt.ABWEICHEND
            auftrag.melde_strasse = rng_melde.choice(STRASSEN)
            auftrag.melde_hausnummer = str(rng_melde.randint(1, 60))
            auftrag.melde_plz, auftrag.melde_ort = ORT[1], ORT[0]
            if angehoerige.strasse:  # Angehörige wohnen in der Meldeadresse
                angehoerige.strasse, angehoerige.hausnummer = (
                    auftrag.melde_strasse,
                    auftrag.melde_hausnummer,
                )
        elif fall.melde == "unbekannt":
            auftrag.meldeadresse_art = MeldeadresseArt.UNBEKANNT
        if fall.empfaenger:  # „noch offen“: weder Institut noch Angehörige
            auftrag.angehoerige.append(angehoerige)
        if fall.empfaenger == "behoerde":
            # Beteiligt waren Polizei und Betreuerin; die Rechnung bekommt das Gesundheitsamt.
            auftrag.beteiligungen = [
                Beteiligung(organisation=o, organisation_id=o.id, reihenfolge=i)
                for i, o in enumerate([polizei, betreuerin, behoerde])
            ]
            auftrag.empfaenger_art = EmpfaengerArt.BEHOERDE
            auftrag.empfaenger_behoerde = behoerde

        db.add(auftrag)
        protokolliere(auftrag, benutzer, f"Auftrag {nummer} angelegt")
        _datiere_letztes_ereignis(auftrag, _zeitpunkt(tag, time(min(fall.uhrzeit.hour + 1, 23))))
        db.flush()

        if fall.ziel == "erfasst":
            continue
        if fall.ziel == "freigegeben":  # Versand nach der Regel geplant
            # Uhrzeit fest (vormittags), damit die Demo nicht von der Tageszeit abhängt
            versandlogik.freigeben(db, auftrag, stammdaten, benutzer, _zeitpunkt(heute, time(8)))
            db.flush()
            continue

        versandtag = min(tag + timedelta(days=2), heute)

        # Anteilige Fahrtkosten gibt es nur über die von Hand erstellte Rechnung
        if fall.fahrtkosten_anteilig is not None or fall.ziel == "abgerechnet":
            erstelle_rechnung(auftrag, stammdaten, benutzer, versandtag, fall.fahrtkosten_anteilig)
            _datiere_letztes_ereignis(auftrag, _zeitpunkt(versandtag))
            db.flush()
            if fall.ziel == "abgerechnet":
                continue

        if fall.ziel == "storno_neu":
            _versenden(db, auftrag, stammdaten, benutzer, versandtag)
            storniere(
                _gueltige(auftrag),
                benutzer,
                "Falscher Rechnungsempfänger",
                versandtag + timedelta(days=3),
            )
            _datiere_letztes_ereignis(auftrag, _zeitpunkt(versandtag + timedelta(days=3)))
            versandtag += timedelta(days=3)
            db.flush()
        _versenden(db, auftrag, stammdaten, benutzer, versandtag)

        if fall.ziel in ("erinnert", "pausiert", "ausgebucht"):
            rechnung = _gueltige(auftrag)
            erinnerung_am = versandtag + timedelta(days=30 + stammdaten.erinnerung_nach_tagen + 4)
            frist = _mahnen(db, rechnung, stammdaten, benutzer, erinnerung_am)
            if fall.ziel == "pausiert":  # Tochter ruft an: zahlt nach dem Erbschein
                am = erinnerung_am + timedelta(days=8)
                wv = Wiedervorlage(
                    heute + timedelta(days=21), "Erbschein beantragt – Tochter zahlt danach"
                )
                mahnwesen.mahnpause_setzen(db, rechnung, benutzer, True, wv, heute)
                for ereignis in auftrag.ereignisse[-2:]:
                    ereignis.zeitpunkt = _zeitpunkt(am, time(10))
                db.flush()
            if fall.ziel == "ausgebucht":
                frist = _mahnen(db, rechnung, stammdaten, benutzer, frist + timedelta(days=1))
                am = frist + timedelta(days=9)
                mahnwesen.ausbuchen(db, rechnung, benutzer, "Nachlass überschuldet", am)
                _datiere_letztes_ereignis(auftrag, _zeitpunkt(am, time(10)))
                db.flush()

        if fall.ziel in ("bezahlt", "storno_neu"):
            bezahlt_am = min(versandtag + timedelta(days=rng.randint(6, 20)), heute)
            markiere_bezahlt(_gueltige(auftrag), benutzer, bezahlt_am)
            _datiere_letztes_ereignis(auftrag, _zeitpunkt(bezahlt_am, time(11)))
            db.flush()

    db.commit()
    return mandant
