"""Zahlungseingänge: einzeln, als Sammelzahlung, mit abweichendem Betrag."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_offene_posten import _versenden
from tests.test_versand import MIT_EMAIL
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.zahlung import zuordnen

HEUTE = zeit.heute().isoformat()


def test_zuordnen() -> None:
    z = zuordnen(Decimal("409.30"), [Decimal("179.50"), Decimal("229.80")], False)
    assert (z.summe, z.differenz) == (Decimal("409.30"), Decimal("0"))
    with pytest.raises(FachlicherFehler, match=r"9,30 € weniger als die Summe"):
        zuordnen(Decimal("400.00"), [Decimal("179.50"), Decimal("229.80")], False)
    assert zuordnen(Decimal("400.00"), [Decimal("409.30")], True).differenz == Decimal("-9.30")
    with pytest.raises(FachlicherFehler, match="mindestens eine"):
        zuordnen(Decimal("1"), [], False)


def _rechnung(auftrag: dict[str, Any]) -> dict[str, Any]:
    return auftrag["rechnungen"][-1]  # type: ignore[no-any-return]


def _zahlen(client: TestClient, **eingabe: Any) -> Any:
    return client.post("/api/zahlungen", json={"eingang_am": HEUTE, **eingabe})


def test_einzelzahlung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, MIT_EMAIL)
    r = _rechnung(auftrag)
    antwort = _zahlen(client, rechnung_ids=[r["id"]], betrag=r["summe"])
    assert antwort.status_code == 201, antwort.text
    zahlung = antwort.json()
    assert (zahlung["quelle"], zahlung["zahler"], zahlung["rechnungsnummern"]) == (
        "von_hand",
        None,
        [r["nummer"]],
    )

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "bezahlt"
    [zk] = detail["rechnungen"][-1]["zahlungen"]
    assert (zk["betrag"], zk["eingang_am"]) == (r["summe"], HEUTE)
    assert client.get("/api/offene-posten").json()["anzahl"] == 0

    # Schon bezahlt: keine zweite Zahlung
    assert _zahlen(client, rechnung_ids=[r["id"]], betrag=r["summe"]).status_code == 409


def test_sammelzahlung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a, b = _versenden(client, MIT_EMAIL), _versenden(client, MIT_EMAIL)
    ra, rb = _rechnung(a), _rechnung(b)
    summe = str(Decimal(ra["summe"]) + Decimal(rb["summe"]))
    antwort = _zahlen(
        client, rechnung_ids=[ra["id"], rb["id"]], betrag=summe, zahler="Bestattungen X"
    )
    assert antwort.status_code == 201, antwort.text
    assert antwort.json()["rechnungsnummern"] == sorted([ra["nummer"], rb["nummer"]])

    for auftrag in (a, b):
        detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
        assert detail["status"] == "bezahlt"
        assert any(e["text"].startswith("Sammelzahlung ") for e in detail["verlauf"])
        [zk] = detail["rechnungen"][-1]["zahlungen"]
        assert (zk["zahler"], len(zk["rechnungsnummern"])) == ("Bestattungen X", 2)


def test_abweichender_betrag_braucht_bestaetigung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, MIT_EMAIL)
    r = _rechnung(auftrag)
    weniger = str(Decimal(r["summe"]) - Decimal("10"))
    antwort = _zahlen(client, rechnung_ids=[r["id"]], betrag=weniger)
    assert antwort.status_code == 409
    assert "10,00 € weniger" in antwort.json()["detail"]
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["status"] == "versendet"

    antwort = _zahlen(client, rechnung_ids=[r["id"]], betrag=weniger, abweichung_bestaetigt=True)
    assert antwort.status_code == 201, antwort.text
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "bezahlt"
    assert any("weicht um -10,00 €" in e["text"] for e in detail["verlauf"])


def test_ungueltige_zahlungen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    r = _rechnung(_versenden(client, MIT_EMAIL))
    doppelt = _zahlen(client, rechnung_ids=[r["id"], r["id"]], betrag=r["summe"])
    assert doppelt.status_code == 409
    morgen = (zeit.heute() + timedelta(days=1)).isoformat()
    zukunft = client.post(
        "/api/zahlungen",
        json={"rechnung_ids": [r["id"]], "betrag": r["summe"], "eingang_am": morgen},
    )
    assert zukunft.status_code == 409
    assert _zahlen(client, rechnung_ids=[], betrag="1").status_code == 422
    assert _zahlen(client, rechnung_ids=[r["id"]], betrag="0").status_code == 422


def test_kurzform_und_ausgebuchte(client: TestClient, db: Session) -> None:
    """Die Kurzform erfasst ebenfalls eine Zahlung; auch Ausgebuchte lassen sich bezahlen."""
    angemeldet_mit_praxis(client, db)
    r = _rechnung(_versenden(client, MIT_EMAIL))
    bezahlt = client.post(f"/api/rechnungen/{r['id']}/bezahlt", json={"am": HEUTE}).json()
    assert [z["betrag"] for z in bezahlt["zahlungen"]] == [r["summe"]]

    r2 = _rechnung(_versenden(client, MIT_EMAIL))
    client.post(f"/api/rechnungen/{r2['id']}/ausbuchen", json={"grund": "Nachlass leer"})
    assert _zahlen(client, rechnung_ids=[r2["id"]], betrag=r2["summe"]).status_code == 201
