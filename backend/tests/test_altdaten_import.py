"""Übernahme aus der Altanwendung gegen ein nachgebautes Altschema mit erfundenen Daten.

Das Altschema liegt im Schema `alt` der Testdatenbank; der Import liest es über `search_path`.
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_versand import _mandant
from thanato.altdaten.importieren import ImportFehler, importieren
from thanato.db import get_engine

ALTSCHEMA = """
CREATE SCHEMA alt;
SET LOCAL search_path = alt;
CREATE TABLE adresse (id int PRIMARY KEY, strasse text, hausnummer text, plz text, ort text,
    distanz int);
CREATE TABLE bestattungsinstitut (id int PRIMARY KEY, kurzbezeichnung text, firmenname text,
    adresse_id int, email text, anschreibbar bool, bemerkung text, aktiv bool,
    rechnungadress_modus text, created_at timestamptz DEFAULT now());
CREATE TABLE behoerde (id int PRIMARY KEY, name text, email text, bemerkung text,
    adresse_id int, created_at timestamptz DEFAULT now());
CREATE TABLE patient (id int PRIMARY KEY, name text, vorname text, geburtsdatum date,
    geschlecht text, meldeadresse_id int);
CREATE TABLE angehoeriger (id int PRIMARY KEY, name text, vorname text, geschlecht text,
    verwandtschaftsgrad text, telefonnummer text, email text, adresse_id int, patient_id int);
CREATE TABLE auftrag (id int PRIMARY KEY, auftragsnummer int, auftragsdatum date,
    auftragsuhrzeit time, kostenstelle text, mehraufwand bool, status text, bemerkung text,
    wait_due_date date, patient_id int, auftragsadresse_id int, bestattungsinstitut_id int,
    rechnungsempfaenger_id int, behoerden_empfaenger_id int, created_at timestamptz DEFAULT now());
CREATE TABLE auftrag_behoerde (auftrag_id int, behoerde_id int);
CREATE TABLE rechnung (id int PRIMARY KEY, version int, art text, rechnungsdatum date,
    bemerkung text, betrag numeric(12,2), status text, pdf_path text, gesendet_datum timestamp,
    auftrag_id int, created_at timestamptz DEFAULT now(), updated_at timestamptz);
CREATE TABLE verlauf (id serial PRIMARY KEY, datum date, ereignis text, auftrag_id int);
CREATE TABLE anlage (id int PRIMARY KEY, dateiname text, patient_id int);

INSERT INTO adresse VALUES
  (1, 'Hauptstraße', '1', '80331', 'Musterstadt', 12),
  (2, 'Lindenweg', '5', '80333', 'Musterstadt', NULL),
  (3, 'Rathausplatz', '1', '80331', 'Musterstadt', NULL),
  (4, 'Ahornweg', '3', '80335', 'Musterstadt', NULL);
INSERT INTO bestattungsinstitut VALUES
  (1, 'Mustermann', 'Bestattungen  Mustermann GmbH', 3, 'info@mustermann.example', true, NULL,
   true, 'INSTITUT'),
  (2, 'Exempel', 'Pietät Exempel', 3, 'info@exempel.example', false, NULL, true, 'INSTITUT'),
  (3, 'Vorlage', 'Bestattungshaus Vorlage', 3, 'info@vorlage.example', true, NULL, true,
   'ANGEHOERIGE');
INSERT INTO behoerde VALUES
  (1, 'Polizeiinspektion Musterstadt', 'pi@musterstadt.example', NULL, 3),
  (2, 'Vorbild, Petra', 'vorbild@betreuung.example', NULL, 4),
  (3, 'Bezirk Musterland, z.Hd. Frau Beispiel', NULL, NULL, 3);
INSERT INTO patient VALUES
  (1, 'Beispiel', 'Hans', '1940-01-01', 'MAENNLICH', 1),
  (2, 'Muster', 'Erna', '1935-05-05', 'WEIBLICH', 2),
  (3, 'Probst', 'Karl', '1950-02-02', 'MAENNLICH', 1),
  (4, 'Exner', 'Maria', '1945-03-03', 'WEIBLICH', 1),
  (5, 'Demmer', 'Otto', '1938-04-04', 'MAENNLICH', 1),
  (6, 'Vorlage', 'Ida', '1930-06-06', 'WEIBLICH', 1);
INSERT INTO angehoeriger VALUES
  (1, 'Beispiel', 'Anna', 'WEIBLICH', 'Tochter', NULL, 'anna@example.org', 4, 1),
  (2, NULL, NULL, NULL, NULL, '089 123', NULL, 1, 2),
  (3, 'Probst', 'Paul', 'MAENNLICH', 'Sohn', NULL, NULL, 4, 3),
  (4, 'Exner', 'Eva', 'UNBEKANNT', NULL, NULL, 'eva@example.org', 4, 4);
INSERT INTO auftrag VALUES
  -- bezahlt, Vorversion versendet und storniert, Institut
  (1, 869, '2026-01-10', '14:30', 'BESTATTUNGSINSTITUT', false, 'DONE', NULL, NULL, 1, 1, 1,
   NULL, NULL),
  -- wartet mit versendeter Rechnung, namenlose Angehörige, abweichende Meldeadresse
  (2, 612, '2026-01-20', '03:00', 'ANGEHOERIGE', true, 'WAIT', 'Amt zahlt spät', '2026-02-28',
   2, 1, NULL, NULL, NULL),
  -- versendet an eine Betreuerin (Kostenstelle Behörde), Polizei beteiligt
  (3, 1182, '2026-09-01', '10:00', 'BEHOERDE', false, 'SENT', NULL, NULL, 3, 1, NULL, 3, 2),
  -- wartet ohne gültige Rechnung (Version 2 nie versendet)
  (4, 836, '2026-03-01', '09:00', 'ANGEHOERIGE', false, 'WAIT', NULL, '2026-10-29', 4, 1, 2,
   NULL, NULL),
  -- bezahlte Mahnung der Altanwendung
  (5, 1194, '2026-05-01', '11:00', 'ANGEHOERIGE', false, 'DONE', NULL, NULL, 5, 1, NULL, NULL,
   NULL),
  -- offen, noch keine Rechnung, Institut mit Anschrift Angehörige
  (6, 1345, '2026-10-01', '12:00', 'BESTATTUNGSINSTITUT', false, 'TODO', NULL, NULL, 6, 1, 3,
   NULL, NULL);
INSERT INTO auftrag_behoerde VALUES (3, 1), (3, 2);
INSERT INTO rechnung VALUES
  (1, 1, 'ERSTRECHNUNG', '2026-01-11', NULL, 179.50, 'PAID',
   '/srv/lsb/instance/invoices/2026/01/Rechnung_959_v1.pdf', '2026-01-11 09:00', 1),
  (2, 2, 'ERSTRECHNUNG', '2026-01-12', NULL, 179.50, 'CANCELED',
   '/srv/lsb/instance/invoices/2026/01/Rechnung_959_v2.pdf', '2026-01-12 09:00', 1),
  (3, 1, 'ERSTRECHNUNG', '2026-01-21', NULL, 230.00, 'SENT',
   '/srv/lsb/instance/invoices/2026/01/Rechnung_702_v1.pdf', '2026-01-21 09:00', 2),
  (4, 1, 'ERSTRECHNUNG', '2026-09-02', 'falsche Anschrift', 199.32, 'CANCELED',
   '/srv/lsb/instance/invoices/2026/09/Rechnung_1282_v1.pdf', '2026-09-02 09:00', 3),
  (5, 2, 'ERSTRECHNUNG', '2026-09-22', NULL, 199.32, 'SENT',
   '/srv/lsb/instance/invoices/2026/09/Rechnung_1282_v2.pdf', '2026-09-22 09:00', 3),
  (6, 1, 'ERSTRECHNUNG', '2026-03-02', NULL, 180.00, 'CANCELED',
   '/srv/lsb/instance/invoices/2026/03/Rechnung_926_v1.pdf', NULL, 4),
  (7, 2, 'ERSTRECHNUNG', '2026-10-01', NULL, 180.00, 'CREATED',
   '/srv/lsb/instance/invoices/2026/10/Rechnung_926_v2.pdf', NULL, 4),
  (8, 1, 'ERSTRECHNUNG', '2026-05-02', NULL, 186.43, 'CANCELED',
   '/srv/lsb/instance/invoices/2026/05/Rechnung_1294_v1.pdf', '2026-05-02 09:00', 5),
  (9, 2, 'MAHNUNG', '2026-07-01', NULL, 186.43, 'PAID',
   '/srv/lsb/instance/invoices/2026/07/Rechnung_1294_v2.pdf', '2026-07-01 09:00', 5);
UPDATE rechnung SET updated_at = '2026-08-01 10:00+02';
INSERT INTO verlauf (datum, ereignis, auftrag_id) VALUES
  ('2026-01-10', 'TB-Auftrag angelegt', 1),
  ('2026-01-11', 'Rechnung Version 1 verschickt an Bestattungsinstitut (info@exempel.example)', 1),
  ('2026-02-03', 'Zahlungseingang quittiert: 179.50 € am 03.02.2026 von Mustermann.', 1),
  ('2026-01-20', 'TB-Auftrag angelegt', 2),
  ('2026-01-21', 'Rechnung v1 für Postversand erstellt', 2),
  ('2026-09-22', 'Rechnung Version 2 verschickt an Behörde', 3),
  ('2026-07-01', 'Postalischer Versand der Mahnung', 5);
INSERT INTO anlage VALUES (1, 'scan.pdf', 4);
"""

PDFS = [
    "2026/01/Rechnung_959_v1.pdf",
    "2026/01/Rechnung_959_v2.pdf",
    "2026/01/Rechnung_702_v1.pdf",
    "2026/09/Rechnung_1282_v1.pdf",
    "2026/09/Rechnung_1282_v2.pdf",
    "2026/05/Rechnung_1294_v1.pdf",
    "2026/07/Rechnung_1294_v2.pdf",
]


@pytest.fixture
def altdb(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS alt CASCADE"))
        conn.execute(text(ALTSCHEMA))
    for name in PDFS:
        datei = tmp_path / "instance" / "invoices" / name
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_bytes(b"%PDF-1.4 Original " + name.encode())
    url = os.environ["THANATO_DATABASE_URL"] + "?options=-csearch_path%3Dalt"
    yield url, tmp_path / "instance"
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA alt CASCADE"))


def _auftrag(client: TestClient, nummer: int) -> dict[str, Any]:
    [zeile] = client.get("/api/auftraege", params={"suche": str(nummer)}).json()
    return client.get(f"/api/auftraege/{zeile['id']}").json()  # type: ignore[no-any-return]


def test_probelauf_speichert_nichts(
    client: TestClient, db: Session, altdb: tuple[str, Path]
) -> None:
    angemeldet_mit_praxis(client, db)
    url, pdfs = altdb
    bericht = importieren(url, _mandant(db), pdfs, ausfuehren=False)
    assert bericht.fehler == []
    assert bericht.zaehler["Aufträge gesamt"] == 6
    assert client.get("/api/auftraege").json() == []
    assert client.get("/api/organisationen").json() == []


def test_import(client: TestClient, db: Session, altdb: tuple[str, Path]) -> None:
    angemeldet_mit_praxis(client, db)
    url, pdfs = altdb
    bericht = importieren(url, _mandant(db), pdfs, ausfuehren=True)
    assert bericht.fehler == [], bericht.zeilen()
    text_bericht = "\n".join(bericht.zeilen())
    assert "Vorbild" not in text_bericht  # keine Personennamen im Bericht
    assert sorted(bericht.behoerden) == [
        "Bezirk Musterland, z.Hd. Frau Beispiel",
        "Polizeiinspektion Musterstadt",
    ]

    # Organisationen
    orgs = {o["name"]: o for o in client.get("/api/organisationen").json()}
    assert (
        orgs["Bestattungen Mustermann GmbH"]["rechnungsmodus"] == "direkt"
    )  # Leerzeichen bereinigt
    assert orgs["Pietät Exempel"]["rechnungsmodus"] == "an_angehoerige"
    assert orgs["Bestattungshaus Vorlage"]["rechnungsmodus"] == "weiterleitung"
    assert (orgs["Petra Vorbild"]["typ"], orgs["Petra Vorbild"]["nachname"]) == (
        "betreuung",
        "Vorbild",
    )
    assert orgs["Polizeiinspektion Musterstadt"]["typ"] == "behoerde"

    # 869: bezahlt, Vorversion storniert, Original-PDF, Zahlungsdatum aus dem Verlauf
    a = _auftrag(client, 869)
    assert a["status"] == "bezahlt"
    assert [(r["nummer"], r["status"]) for r in a["rechnungen"]] == [
        ("LS-0869", "bezahlt"),
        ("LS-0869-2", "storniert"),
    ]
    gueltig = a["rechnungen"][0]
    assert gueltig["bezahlt_am"] == "2026-02-03"
    assert client.get(f"/api/rechnungen/{gueltig['id']}/pdf").content == (
        b"%PDF-1.4 Original 2026/01/Rechnung_959_v1.pdf"
    )
    assert a["empfaenger"]["bezeichnung"] == "Bestattungen Mustermann GmbH"
    assert a["fahrstrecke_km"] == 12
    texte = [e["text"] for e in a["verlauf"]]
    assert texte[-1] == "TB-Auftrag angelegt"  # älteste zuletzt, Reihenfolge erhalten
    assert "Aus der Altanwendung übernommen (dort: DONE)" in texte

    # 612: wartet → versendet per Post, Mahnpause, Wiedervorlage; „Familie …“
    a = _auftrag(client, 612)
    assert a["status"] == "versendet"
    assert a["wiedervorlage"]["am"] == "2026-02-28"
    assert a["besondere_umstaende"] is True
    assert a["meldeadresse_art"] == "abweichend"
    [angeh] = a["angehoerige"]
    assert (angeh["nachname"], angeh["ist_rechnungsempfaenger"]) == ("Familie Muster", True)
    [r] = a["rechnungen"]
    assert (r["nummer"], r["status"], r["mahnpause"]) == ("LS-0612", "offen", True)
    posten = {p["rechnungsnummer"]: p for p in client.get("/api/offene-posten").json()["posten"]}
    assert posten["LS-0612"]["mahnung"]["pausiert"] is True

    # 1182: Betreuerin als Empfängerin, Polizei beteiligt, Mahnpause
    a = _auftrag(client, 1182)
    assert [b["name"] for b in a["beteiligte"]] == [
        "Polizeiinspektion Musterstadt",
        "Petra Vorbild",
    ]
    assert (a["empfaenger_wahl"], a["empfaenger"]["bezeichnung"]) == ("behoerde", "Petra Vorbild")
    assert [(r["nummer"], r["status"]) for r in a["rechnungen"]] == [
        ("LS-1182-1", "storniert"),
        ("LS-1182", "offen"),
    ]
    assert a["rechnungen"][0]["storno_grund"] == "falsche Anschrift"
    assert posten["LS-1182"]["mahnung"]["pausiert"] is True

    # 836: nie versendete Version 2 verworfen, nie versendete Version 1 ebenso → erfasst
    a = _auftrag(client, 836)
    assert (a["status"], a["rechnungen"], a["wiedervorlage"]["am"]) == ("erfasst", [], "2026-10-29")
    assert "Anlage in der Altanwendung: scan.pdf" in [e["text"] for e in a["verlauf"]]
    assert a["angehoerige"][0]["anrede"] is None  # Geschlecht „unbekannt“

    # 1194: bezahlte „Mahnung“ → Rechnung bezahlt + Mahnschreiben
    a = _auftrag(client, 1194)
    assert a["status"] == "bezahlt"
    assert [(r["nummer"], r["status"]) for r in a["rechnungen"]] == [("LS-1194", "bezahlt")]
    assert (
        a["rechnungen"][0]["bezahlt_am"] == "2026-08-01"
    )  # kein Verlaufseintrag → letzte Änderung
    assert bericht.sonderfaelle["Mahnung übernommen"] == [1194]

    # 1345: offen ohne Rechnung, Institut mit Vermerk
    a = _auftrag(client, 1345)
    assert (a["status"], a["empfaenger_wahl"]) == ("erfasst", "bestattungsinstitut")
    assert a["angehoerige"] == []

    # Neue Aufträge bekommen die nächste freie Nummer
    assert client.get("/api/auftraege/naechste-nummer").json() == {"nummer": 1346}

    # Ein zweiter Lauf wird abgewiesen
    with pytest.raises(ImportFehler, match="nicht leer"):
        importieren(url, _mandant(db), pdfs, ausfuehren=True)


def test_fehlende_pdfs_verhindern_das_speichern(
    client: TestClient, db: Session, altdb: tuple[str, Path]
) -> None:
    angemeldet_mit_praxis(client, db)
    url, pdfs = altdb
    (pdfs / "invoices" / "2026" / "01" / "Rechnung_702_v1.pdf").unlink()
    bericht = importieren(url, _mandant(db), pdfs, ausfuehren=True)
    assert any("612" in f and "PDF fehlt" in f for f in bericht.fehler)
    assert client.get("/api/auftraege").json() == []
