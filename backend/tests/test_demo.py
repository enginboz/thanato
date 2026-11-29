from collections import Counter
from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.api.offene_posten import tage_ueberfaellig
from thanato.db import bind_mandant, get_engine
from thanato.demo import demo_anlegen
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.status import AuftragStatus
from thanato.models import Auftrag, MeldeadresseArt, RechnungStatus


def test_demodaten_decken_alle_faelle_ab(db: Session) -> None:
    mandant = demo_anlegen(db, "demo-passwort-123", heute=date(2026, 11, 26))
    assert mandant is not None
    bind_mandant(db, mandant.id)
    auftraege = db.scalars(select(Auftrag)).unique().all()

    assert len(auftraege) == 26
    assert set(Counter(a.status for a in auftraege)) == set(AuftragStatus)
    rechnungen = [r for a in auftraege for r in a.rechnungen]
    assert {r.status for r in rechnungen} == set(RechnungStatus)
    positionen = {p.kurz for r in rechnungen for p in r.positionen}
    assert {
        "Zuschlag F",
        "Zuschlag G",
        "Zuschlag H",
        "Reiseentschädigung",
        "GOÄ-Nr. 102",
    } <= positionen
    assert any(r.positionen[-1].beschreibung.endswith("(anteilig berechnet)") for r in rechnungen)
    assert any(r.empfaenger_zeilen[0] == "Zur Weiterleitung an die Angehörigen" for r in rechnungen)
    assert any(wirksamer_empfaenger(a) is None for a in auftraege)  # „noch offen“
    assert {w.art for a in auftraege if (w := wirksamer_empfaenger(a))} == {
        EmpfaengerArt.BESTATTUNGSINSTITUT,
        EmpfaengerArt.ANGEHOERIGER,
        EmpfaengerArt.BEHOERDE,
    }
    assert all(r.rechnungsdatum <= date(2026, 11, 26) for r in rechnungen)
    assert {a.meldeadresse_art for a in auftraege} == set(MeldeadresseArt)
    # Für die Übersicht: pausiert mit Wiedervorlage, Institut im Verzug und zum Nachfassen
    assert any(r.mahnpause and r.auftrag.wiedervorlage_am for r in rechnungen)
    institut_offen = [
        tage_ueberfaellig(r, date(2026, 11, 26))
        for r in rechnungen
        if r.status == RechnungStatus.OFFEN
        and (w := wirksamer_empfaenger(r.auftrag))
        and w.art == EmpfaengerArt.BESTATTUNGSINSTITUT
        and r.versendet_am
    ]
    assert any(0 < t < 14 for t in institut_offen) and any(t >= 14 for t in institut_offen)


def test_demodaten_reproduzierbar_und_nur_einmal(db: Session) -> None:
    mandant = demo_anlegen(db, "x" * 12, heute=date(2026, 11, 26))
    assert mandant is not None
    bind_mandant(db, mandant.id)
    namen = [a.verstorbene_nachname for a in db.scalars(select(Auftrag).order_by(Auftrag.nummer))]
    summen = [
        r.summe for a in db.scalars(select(Auftrag).order_by(Auftrag.nummer)) for r in a.rechnungen
    ]
    assert demo_anlegen(db, "x" * 12) is None

    # Alles leeren und neu erzeugen: Ergebnis muss identisch sein
    db.rollback()
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE mandant, benutzer, sitzung CASCADE"))
    zweiter = demo_anlegen(db, "x" * 12, heute=date(2026, 11, 26))
    assert zweiter is not None
    bind_mandant(db, zweiter.id)
    assert [
        a.verstorbene_nachname for a in db.scalars(select(Auftrag).order_by(Auftrag.nummer))
    ] == namen
    assert [
        r.summe for a in db.scalars(select(Auftrag).order_by(Auftrag.nummer)) for r in a.rechnungen
    ] == summen
