"""Buchung von Zahlungseingängen in Actual – gegen einen Fake."""

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_offene_posten import _versenden
from tests.test_versand import MIT_EMAIL
from thanato.anwendung.buchungen import naechste_buchung
from thanato.api.deps import get_buchhaltung_fuer
from thanato.db import get_sessionmaker
from thanato.domain import zeit
from thanato.integrationen.buchhaltung import FakeBuchhaltung

HEUTE = zeit.heute()
JJ = f"{HEUTE.year % 100:02d}"

EINSTELLUNGEN = {
    "server_url": "http://actual:5006",
    "passwort": "geheim",
    "datei": "Praxis",
    "konto": "Praxiskonto",
    "rest_kategorie": "Income",
    "aufteilung": [
        {"kategorie": "Steuer '{jj}", "prozent": "40"},
        {"kategorie": "Ärzteversorgung '{jj}", "prozent": "18.6"},
        {"kategorie": "Bayr. Ärztekammer '{jj}", "prozent": "0.61"},
    ],
}


def _einrichten(client: TestClient) -> dict[str, Any]:
    antwort = client.put("/api/einstellungen/actual", json=EINSTELLUNGEN)
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _zahlen(client: TestClient, *auftraege: dict[str, Any]) -> dict[str, Any]:
    rechnungen = [a["rechnungen"][-1] for a in auftraege]
    summe = sum(Decimal(r["summe"]) for r in rechnungen)
    antwort = client.post(
        "/api/zahlungen",
        json={
            "rechnung_ids": [r["id"] for r in rechnungen],
            "eingang_am": HEUTE.isoformat(),
            "betrag": str(summe),
        },
    )
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_einstellungen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    assert client.get("/api/einstellungen/actual").json()["eingerichtet"] is False
    ohne_passwort = {**EINSTELLUNGEN, "passwort": None}
    assert client.put("/api/einstellungen/actual", json=ohne_passwort).status_code == 409

    daten = _einrichten(client)
    assert (daten["passwort_gesetzt"], daten["datei_passwort_gesetzt"]) == (True, False)
    assert "passwort" not in daten
    assert daten["aufteilung"][0]["kategorie"] == "Steuer '{jj}"
    # Später ohne Passwort speichern behält es
    assert client.put("/api/einstellungen/actual", json=ohne_passwort).json()["passwort_gesetzt"]

    zu_viel = {
        **EINSTELLUNGEN,
        "aufteilung": [{"kategorie": "A", "prozent": "99"}, {"kategorie": "B", "prozent": "2"}],
    }
    assert client.put("/api/einstellungen/actual", json=zu_viel).status_code == 409


def test_verbindungstest(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _einrichten(client)
    fake = FakeBuchhaltung(
        vorhandene_kategorien={"Income", f"Steuer '{JJ}", f"Ärzteversorgung '{JJ}"}
    )
    client.app.dependency_overrides[get_buchhaltung_fuer] = lambda: lambda e: fake  # type: ignore[attr-defined]
    antwort = client.post("/api/einstellungen/actual/test")
    assert antwort.status_code == 409
    assert f"Kategorie „Bayr. Ärztekammer '{JJ}“ fehlt" in antwort.json()["detail"]

    fake.vorhandene_kategorien = None
    assert client.post("/api/einstellungen/actual/test").status_code == 200


def test_ohne_einrichtung_wird_nicht_gebucht(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    assert _zahlen(client, _versenden(client, MIT_EMAIL))["buchung"] == "keine"
    fake = FakeBuchhaltung()
    assert naechste_buchung(get_sessionmaker(), lambda e: fake) is False


def test_sammelzahlung_wird_einmal_gebucht(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _einrichten(client)
    a, b = _versenden(client, MIT_EMAIL), _versenden(client, MIT_EMAIL)
    zahlung = _zahlen(client, a, b)
    assert zahlung["buchung"] == "ausstehend"

    fake = FakeBuchhaltung()
    assert naechste_buchung(get_sessionmaker(), lambda e: fake) is True
    assert naechste_buchung(get_sessionmaker(), lambda e: fake) is False  # nichts mehr fällig
    [buchung] = fake.gebucht
    nummern = sorted([a["rechnungen"][-1]["nummer"], b["rechnungen"][-1]["nummer"]])
    assert buchung.vermerk == f"Leichenschau {nummern[0]} + {nummern[1]}"
    assert (buchung.konto, buchung.empfaenger, buchung.datum) == (
        "Praxiskonto",
        "Leichenschau",
        HEUTE,
    )
    assert [t.kategorie for t in buchung.teile] == [
        "Income", f"Steuer '{JJ}", f"Ärzteversorgung '{JJ}", f"Bayr. Ärztekammer '{JJ}",
    ]  # fmt: skip
    assert sum(t.betrag for t in buchung.teile) == Decimal(zahlung["betrag"])

    detail = client.get(f"/api/auftraege/{a['id']}").json()
    assert detail["rechnungen"][-1]["zahlungen"][0]["buchung"] == "gebucht"


def test_fehlende_kategorie_und_erneut_buchen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _einrichten(client)
    zahlung = _zahlen(client, _versenden(client, MIT_EMAIL))
    fake = FakeBuchhaltung(vorhandene_kategorien={"Income"})
    naechste_buchung(get_sessionmaker(), lambda e: fake)

    [fehlgeschlagen] = client.get("/api/zahlungen", params={"buchung": "fehlgeschlagen"}).json()
    assert fehlgeschlagen["id"] == zahlung["id"]
    assert (
        fehlgeschlagen["buchung_fehler"]
        == f"Kategorie „Steuer '{JJ}“ gibt es in Actual noch nicht."
    )
    assert fake.gebucht == []

    # Kategorie angelegt → erneut buchen
    fake.vorhandene_kategorien = None
    assert "1 Buchung" in client.post("/api/zahlungen/erneut-buchen", json={}).json()["detail"]
    naechste_buchung(get_sessionmaker(), lambda e: fake)
    assert len(fake.gebucht) == 1
    assert client.get("/api/zahlungen", params={"buchung": "fehlgeschlagen"}).json() == []

    # Ein weiterer Versuch derselben Zahlung bucht nicht doppelt
    client.post("/api/zahlungen/erneut-buchen", json={"zahlung_ids": []})
    assert len(fake.gebucht) == 1


def test_ausgeschaltet(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    client.put("/api/einstellungen/actual", json={**EINSTELLUNGEN, "aktiv": False})
    assert _zahlen(client, _versenden(client, MIT_EMAIL))["buchung"] == "keine"
