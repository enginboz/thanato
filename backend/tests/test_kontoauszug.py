"""Kontoauszug einlesen und zuordnen – mit erfundenen Daten im Format der Bank."""

import base64
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_offene_posten import _versenden
from tests.test_versand import MIT_EMAIL
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.kontoauszug import Offen, Treffer, lese_csv, rechnungsnummern, zuordnen

# Aufbau wie der Export der Bank: Windows-1252, Semikolon, Zeilenumbrüche in Anführungszeichen
AUSZUG = """Datum;Name;Verwendungszweck;Auftragsart;Betrag (EUR);Saldo (EUR)
25.11.2026;Fluggesellschaft Beispiel AG Köln;ERSTATTUNG 4711;Gutschrift;"400,00";"2.144,58"
25.11.2026;Autobank Beispiel;"RATE PER 25.11.
Muster Max";Lastschrift;"-647,00";"1.744,18"
20.11.2026;Trauerhilfe Beispiel GmbH;26.10.26 NR. LS-1369;Gutschrift;"285,53";"2.404,58"
18.11.2026;BEZIRK MUSTERLAND;RE-NR.: LS-1337--BEISPIEL 12112026-12112026;Gutschrift;"195,74";"2.151,05"
13.11.2026;Bestattungen Muster GbR;LS-1377- 21.10.26;Gutschrift;"267,26";"2.010,39"
06.11.2026;Trauerhilfe Beispiel GmbH;"11.10.26 NR. LS-1352 21.10.26 NR. LS-1370 Muster, Max";Gutschrift;"400,17";"5.306,89"
05.11.2026;Pietät Beispiel GmbH;"Kto. 1 RNR LS-1344 Datum 07. 10.2026 Betrag 179,50, RNR LS-1372 Datum 20.10.2026 Betrag 229,80";Gutschrift;"409,30";"4.906,72"
03.11.2026;Musterfrau Anna;Leichenschau Vater;Gutschrift;"179,50";"4.496,42"
""".encode("cp1252")


def test_liest_nur_gutschriften() -> None:
    zeilen = lese_csv(AUSZUG)
    assert [z.betrag for z in zeilen] == [
        Decimal("400.00"), Decimal("285.53"), Decimal("195.74"), Decimal("267.26"),
        Decimal("400.17"), Decimal("409.30"), Decimal("179.50"),
    ]  # fmt: skip
    assert zeilen[0].name == "Fluggesellschaft Beispiel AG Köln"  # Windows-1252 erkannt
    assert zeilen[0].saldo == Decimal("2144.58")
    assert zeilen[0].datum == date(2026, 11, 25)
    assert len({z.schluessel for z in zeilen}) == len(zeilen)


def test_utf8_und_falsches_format() -> None:
    assert len(lese_csv(AUSZUG.decode("cp1252").encode("utf-8-sig"))) == 7
    with pytest.raises(FachlicherFehler, match="Unbekanntes Format"):
        lese_csv(b"Buchungstag,Betrag\n01.01.2026,5")


@pytest.mark.parametrize(
    ("zweck", "nummern"),
    [
        ("26.10.26 NR. LS-1369", ["LS-1369"]),
        ("RE-NR.: LS-1337--BEISPIEL 12112026-12112026", ["LS-1337"]),
        ("LS-1377- 21.10.26", ["LS-1377"]),
        ("LS-1362-14.10.26", ["LS-1362"]),
        ("11.10.26 NR. LS-1352 21.10.26 NR. LS-1370", ["LS-1352", "LS-1370"]),
        ("Rechnung LS 869 und ls1337", ["LS-0869", "LS-1337"]),
        ("Neuausstellung LS-0612-2", ["LS-0612-2"]),
        ("Versand GLS 12345", []),
        ("ERSTATTUNG 4711", []),
    ],
)
def test_rechnungsnummern(zweck: str, nummern: list[str]) -> None:
    assert rechnungsnummern(zweck) == nummern


OFFENE = [
    Offen("a", "LS-1369", 1369, Decimal("285.53")),
    Offen("b", "LS-1352", 1352, Decimal("204.43")),
    Offen("c", "LS-1370", 1370, Decimal("195.74")),
    Offen("d", "LS-1344", 1344, Decimal("179.50")),
    Offen("e", "LS-1372", 1372, Decimal("229.80")),
    Offen("f", "LS-0612-2", 612, Decimal("230.00")),
    Offen("g", "LS-1377", 1377, Decimal("260.00")),
]


def _vorschlag(zweck: str, betrag: str, offene: list[Offen] = OFFENE) -> tuple[Treffer, list[str]]:
    zeile = lese_csv(
        f"{';'.join(['Datum', 'Name', 'Verwendungszweck', 'Auftragsart', 'Betrag (EUR)', 'Saldo (EUR)'])}\n"
        f'01.11.2026;X;"{zweck}";Gutschrift;"{betrag}";"1,00"\n'.encode()
    )[0]
    v = zuordnen(zeile, offene)
    return v.treffer, [o.rechnung_id for o in v.rechnungen]


def test_zuordnung() -> None:
    assert _vorschlag("NR. LS-1369", "285,53") == (Treffer.SICHER, ["a"])
    # Sammelzahlung
    assert _vorschlag("NR. LS-1352 NR. LS-1370", "400,17") == (Treffer.SICHER, ["b", "c"])
    # Betrag weicht ab
    assert _vorschlag("LS-1377- 21.10.26", "267,26") == (Treffer.VERMUTLICH, ["g"])
    # Alte Nummer nach Storno und Neuausstellung → offene Rechnung desselben Auftrags
    assert _vorschlag("Rechnung LS-0612", "230,00") == (Treffer.SICHER, ["f"])
    # Schon bezahlt (nicht mehr offen)
    assert _vorschlag("LS-1337", "195,74") == (Treffer.KEINE, [])
    # Keine Nummer, aber genau eine Rechnung über den Betrag
    assert _vorschlag("Leichenschau Vater", "229,80") == (Treffer.VERMUTLICH, ["e"])
    # Keine Nummer, mehrdeutiger Betrag
    doppelt = [*OFFENE, Offen("h", "LS-1500", 1500, Decimal("229.80"))]
    assert _vorschlag("Leichenschau", "229,80", doppelt) == (Treffer.KEINE, [])
    # Andere Einnahme
    assert _vorschlag("ERSTATTUNG 4711", "400,00") == (Treffer.KEINE, [])


# --- API -----------------------------------------------------------------------------------


def _betrag(d: Decimal) -> str:
    return f'"{str(d).replace(".", ",")}"'


def _auszug(*zeilen: str) -> str:
    kopf = "Datum;Name;Verwendungszweck;Auftragsart;Betrag (EUR);Saldo (EUR)\n"
    return base64.b64encode((kopf + "\n".join(zeilen) + "\n").encode("cp1252")).decode()


def test_abgleich_ueber_die_api(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a, b = _versenden(client, MIT_EMAIL), _versenden(client, MIT_EMAIL)
    ra, rb = a["rechnungen"][-1], b["rechnungen"][-1]
    summe = Decimal(ra["summe"]) + Decimal(rb["summe"])
    inhalt = _auszug(
        f'20.11.2026;Bestattungen Müller;NR. {ra["nummer"]} NR. {rb["nummer"]};Gutschrift;{_betrag(summe)};"1.000,00"',
        '19.11.2026;Fluggesellschaft;ERSTATTUNG;Gutschrift;"400,00";"600,00"',
        '18.11.2026;Strom;Abschlag;Lastschrift;"-50,00";"200,00"',
    )
    zeilen = client.post("/api/zahlungen/kontoauszug/pruefen", json={"inhalt": inhalt}).json()
    assert [(z["treffer"], len(z["rechnungen"])) for z in zeilen] == [("sicher", 2), ("keine", 0)]
    sammel = zeilen[0]
    assert {r["nummer"] for r in sammel["rechnungen"]} == {ra["nummer"], rb["nummer"]}
    assert client.get("/api/zahlungen").json() == []  # Prüfen speichert nichts

    uebernahme = {
        "zeilen": [
            {
                "datum": sammel["datum"],
                "name": sammel["name"],
                "zweck": sammel["zweck"],
                "betrag": sammel["betrag"],
                "saldo": sammel["saldo"],
                "rechnung_ids": [r["rechnung_id"] for r in sammel["rechnungen"]],
            }
        ]
    }
    [ergebnis] = client.post("/api/zahlungen/kontoauszug/uebernehmen", json=uebernahme).json()
    assert ergebnis["ok"] is True, ergebnis
    [zahlung] = client.get("/api/zahlungen").json()
    assert (zahlung["quelle"], zahlung["zahler"], zahlung["eingang_am"]) == (
        "kontoauszug",
        "Bestattungen Müller",
        "2026-11-20",
    )
    assert client.get(f"/api/auftraege/{a['id']}").json()["status"] == "bezahlt"

    # Derselbe Auszug erneut: als übernommen erkannt, doppelte Übernahme abgelehnt
    erneut = client.post("/api/zahlungen/kontoauszug/pruefen", json={"inhalt": inhalt}).json()
    assert erneut[0]["treffer"] == "uebernommen"
    [doppelt] = client.post("/api/zahlungen/kontoauszug/uebernehmen", json=uebernahme).json()
    assert doppelt["ok"] is False


def test_unlesbare_dateien(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    url = "/api/zahlungen/kontoauszug/pruefen"
    assert client.post(url, json={"inhalt": "kein base64!"}).status_code == 422
    falsch = base64.b64encode(b"Buchungstag,Betrag\n").decode()
    assert client.post(url, json={"inhalt": falsch}).status_code == 409


def test_hinweis_mit_deutschem_betrag() -> None:
    zeile = lese_csv(AUSZUG)[3]  # LS-1377- 21.10.26 über 267,26 €
    v = zuordnen(zeile, OFFENE)
    assert v.hinweis == "Betrag weicht von der Rechnungssumme (260,00 €) ab"
