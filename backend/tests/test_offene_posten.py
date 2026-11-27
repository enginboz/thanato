from datetime import datetime, time, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_versand import MIT_EMAIL, NUR_POST, _auftrag, _freigeben, _mandant
from thanato.db import get_engine
from thanato.domain import zeit


def vor_tagen(tage: int) -> datetime:
    """Mittags vor so vielen Kalendertagen (deutsche Zeit) – unabhängig von Uhrzeit und
    Zeitumstellung dazwischen."""
    return datetime.combine(zeit.heute() - timedelta(days=tage), time(12), tzinfo=zeit.ZEITZONE)


def _versendet_vor(db: Session, rechnungsnummer: str, tage: int) -> None:
    """Versanddatum zurückdatieren (im Kontext des Mandanten, wegen RLS)."""
    with get_engine().begin() as conn:
        conn.execute(
            text("SELECT set_config('app.mandant_id', :m, true)"), {"m": str(_mandant(db))}
        )
        conn.execute(
            text("UPDATE rechnung SET versendet_am = :t WHERE nummer = :n"),
            {"t": vor_tagen(tage), "n": rechnungsnummer},
        )


def _versenden(client: TestClient, angehoerige: list[dict[str, Any]]) -> dict[str, Any]:
    auftrag = _freigeben(client, _auftrag(client, angehoerige=angehoerige)["id"])
    if auftrag["versand"]["weg"] == "post":  # Briefe: Rechnung entsteht beim Druck
        client.post("/api/versand/druck", json={"versand_ids": [auftrag["versand"]["id"]]})
    client.post(f"/api/versand/{auftrag['versand']['id']}/als-versendet")
    return client.get(f"/api/auftraege/{auftrag['id']}").json()  # type: ignore[no-any-return]


def test_offene_posten_mit_ueberfaelligen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    frisch = _versenden(client, MIT_EMAIL)
    alt_mail = _versenden(client, MIT_EMAIL)
    alt_post = _versenden(client, NUR_POST)
    _versendet_vor(db, alt_mail["rechnungen"][0]["nummer"], 40)  # 10 Tage überfällig
    _versendet_vor(db, alt_post["rechnungen"][0]["nummer"], 32)  # Post: +3 Tage → noch nicht

    op = client.get("/api/offene-posten").json()
    assert op["anzahl"] == 3
    assert op["summe"] == "538.50"
    assert (op["anzahl_ueberfaellig"], op["summe_ueberfaellig"]) == (1, "179.50")
    # Älteste zuerst
    assert [p["auftragsnummer"] for p in op["posten"]] == [
        alt_mail["nummer"], alt_post["nummer"], frisch["nummer"],
    ]  # fmt: skip
    erster = op["posten"][0]
    assert (erster["tage_seit_versand"], erster["tage_ueberfaellig"]) == (40, 10)
    assert erster["empfaenger"] == "Anna Beispiel"
    assert op["posten"][1]["weg"] == "post" and op["posten"][1]["tage_ueberfaellig"] == 0

    # Auch in der Auftragsliste sichtbar
    zeilen = {z["nummer"]: z for z in client.get("/api/auftraege").json()}
    assert zeilen[alt_mail["nummer"]]["tage_ueberfaellig"] == 10
    assert zeilen[frisch["nummer"]]["tage_ueberfaellig"] == 0

    # Bezahlt → kein offener Posten mehr
    client.post(
        f"/api/rechnungen/{alt_mail['rechnungen'][0]['id']}/bezahlt",
        json={"am": zeit.heute().isoformat()},
    )
    op = client.get("/api/offene-posten").json()
    assert (op["anzahl"], op["anzahl_ueberfaellig"]) == (2, 0)
    bezahlt = {z["nummer"]: z for z in client.get("/api/auftraege").json()}[alt_mail["nummer"]]
    assert (bezahlt["status"], bezahlt["tage_ueberfaellig"]) == ("bezahlt", None)


def test_nicht_versendete_rechnungen_sind_keine_offenen_posten(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": auftrag["datum"]}
    )
    _freigeben(client, _auftrag(client)["id"], sofort=False)  # nur geplant
    assert client.get("/api/offene-posten").json()["anzahl"] == 0


def test_offene_posten_nur_eigene(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db, "a@example.org")
    _versenden(client, MIT_EMAIL)
    angemeldet_mit_praxis(client, db, "b@example.org")
    assert client.get("/api/offene-posten").json()["anzahl"] == 0
