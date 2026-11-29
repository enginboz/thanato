"""Zahlungserinnerung, Mahnung, Ausbuchen (domain/mahnwesen.py, anwendung/mahnwesen.py)."""

from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis
from tests.test_offene_posten import _versenden, _versendet_vor, vor_tagen
from tests.test_versand import MIT_EMAIL, NUR_POST, Mailer, _auftrag, _mandant, _worker
from thanato.db import get_engine
from thanato.domain import zeit
from thanato.domain.mahnwesen import GesendeteMahnung, Mahnstufe, frist, mahnstand
from thanato.domain.versandtermin import mahnversandtermin
from thanato.domain.zahlungsziel import Zustellweg

# --- Regeln --------------------------------------------------------------------------------


def test_mahnstufen_der_reihe_nach() -> None:
    ziel = date(2026, 3, 1)  # letzter Tag vor Verzug
    stand = mahnstand(ziel, [], 10, date(2026, 3, 10))
    assert (stand.stufe, stand.naechste, stand.naechste_ab) == (
        0, Mahnstufe.ZAHLUNGSERINNERUNG, date(2026, 3, 11),
    )  # fmt: skip
    assert not stand.faellig
    assert mahnstand(ziel, [], 10, date(2026, 3, 11)).faellig

    erinnert = [GesendeteMahnung(Mahnstufe.ZAHLUNGSERINNERUNG, date(2026, 3, 25))]
    stand = mahnstand(ziel, erinnert, 10, date(2026, 3, 25))
    assert (stand.stufe, stand.naechste, stand.faellig) == (1, Mahnstufe.MAHNUNG, False)
    assert mahnstand(ziel, erinnert, 10, date(2026, 3, 26)).faellig  # Frist abgelaufen

    gemahnt = [*erinnert, GesendeteMahnung(Mahnstufe.MAHNUNG, date(2026, 4, 10))]
    stand = mahnstand(ziel, gemahnt, 10, date(2026, 4, 10))
    assert (stand.stufe, stand.naechste, stand.faellig, stand.ausgeschoepft) == (
        2, None, False, False,
    )  # fmt: skip
    assert mahnstand(ziel, gemahnt, 10, date(2026, 4, 11)).ausgeschoepft


def test_frist_ab_zugang() -> None:
    assert frist(date(2026, 3, 2), Zustellweg.EMAIL, 14) == date(2026, 3, 16)
    assert frist(date(2026, 3, 2), Zustellweg.POST, 14) == date(2026, 3, 19)  # + Postlaufzeit


# --- Ablauf --------------------------------------------------------------------------------


def _sql(db: Session, sql: str, **werte: Any) -> None:
    with get_engine().begin() as conn:
        conn.execute(
            text("SELECT set_config('app.mandant_id', :m, true)"), {"m": str(_mandant(db))}
        )
        conn.execute(text(sql), werte)


def _frist_abgelaufen(db: Session, stufe: int) -> None:
    """Mahnschreiben zurückdatieren, sodass seine Frist gestern ablief."""
    _sql(
        db,
        "UPDATE versandauftrag SET frist = :f, gesendet_am = :g WHERE mahnstufe = :s",
        f=zeit.heute() - timedelta(days=1),
        g=vor_tagen(15),
        s=stufe,
    )


def _termin() -> datetime:
    """E-Mail-Mahnschreiben gehen am nächsten Werktag um 9 Uhr hinaus (Praxis in Bayern)."""
    return mahnversandtermin(datetime.now(UTC), "BY")


def _nach_dem_termin() -> datetime:
    return _termin() + timedelta(minutes=1)


def _posten(client: TestClient, nummer: str) -> dict[str, Any]:
    op = client.get("/api/offene-posten").json()
    posten: dict[str, Any] = next(p for p in op["posten"] if p["rechnungsnummer"] == nummer)
    return posten


def _mahnen(client: TestClient, rechnung_id: str) -> dict[str, Any]:
    ergebnis: dict[str, Any]
    [ergebnis] = client.post(
        "/api/offene-posten/mahnungen", json={"rechnung_ids": [rechnung_id]}
    ).json()
    return ergebnis


def test_erinnerung_mahnung_ausbuchen_per_email(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, MIT_EMAIL)
    nummer = auftrag["rechnungen"][0]["nummer"]
    rid = auftrag["rechnungen"][0]["id"]

    _versendet_vor(db, nummer, 39)  # Zahlungsziel seit 9 Tagen abgelaufen: noch nicht
    m = _posten(client, nummer)["mahnung"]
    assert (m["stufe"], m["naechste"], m["faellig"], m["automatisch"]) == (
        0, "zahlungserinnerung", False, True,
    )  # fmt: skip
    assert _mahnen(client, rid)["ok"] is False

    _versendet_vor(db, nummer, 40)  # 10 Tage nach Ablauf: Erinnerung fällig
    op = client.get("/api/offene-posten").json()
    assert op["anzahl_mahnung_faellig"] == 1
    ergebnis = _mahnen(client, rid)
    assert ergebnis == {
        "rechnung_id": rid, "ok": True,
        "meldung": f"{nummer}: Zahlungserinnerung geht am {_termin():%d.%m.%Y} um 9 Uhr "
        "per E-Mail hinaus",
    }  # fmt: skip
    m = _posten(client, nummer)["mahnung"]
    assert m["laufend"]["stufe"] == "zahlungserinnerung" and m["faellig"] is False
    assert _mahnen(client, rid)["ok"] is False  # nicht doppelt

    mailer = Mailer()
    assert _worker(mailer) is False  # erst am nächsten Werktag um 9 Uhr
    assert _worker(mailer, _nach_dem_termin) is True
    [mail] = mailer.gesendet
    frist = _termin().date() + timedelta(days=14)  # ab dem Versandtag, nicht ab der Freigabe
    assert mail.betreff == f"Zahlungserinnerung zur Rechnung {nummer}"
    assert mail.text.startswith("Sehr geehrte Frau Beispiel,")
    assert f"bis zum {frist:%d.%m.%Y} zu überweisen" in mail.text
    assert "keinen Zahlungseingang" in mail.text
    assert [name for name, _ in mail.anhaenge] == [f"Rechnung_{nummer}.pdf"]
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "versendet"  # Mahnschreiben ändern den Status nicht
    assert detail["verlauf"][0]["text"].startswith(f"Zahlungserinnerung zu {nummer} versendet")
    assert detail["versand"]["status"] == "gesendet"  # zeigt weiter den Versand der Rechnung
    m = _posten(client, nummer)["mahnung"]
    assert (m["stufe"], m["naechste"], m["naechste_ab"], m["zuletzt"]["frist"]) == (
        1, "mahnung", (frist + timedelta(days=1)).isoformat(), frist.isoformat(),
    )  # fmt: skip

    # Frist abgelaufen → Mahnung, mit Bezug auf die Erinnerung
    _frist_abgelaufen(db, 1)
    assert _mahnen(client, rid)["meldung"].startswith(f"{nummer}: Mahnung geht am ")
    _worker(mailer, _nach_dem_termin)
    mahnung = mailer.gesendet[-1]
    erinnert_am = zeit.heute() - timedelta(days=15)
    assert mahnung.betreff == f"Mahnung zur Rechnung {nummer}"
    assert f"trotz meiner Zahlungserinnerung vom {erinnert_am:%d.%m.%Y}" in mahnung.text
    assert "Ratenzahlung" in mahnung.text

    # Nach der letzten Frist: ausgeschöpft, von Hand ausbuchen
    _frist_abgelaufen(db, 2)
    m = _posten(client, nummer)["mahnung"]
    assert (m["stufe"], m["naechste"], m["faellig"], m["ausgeschoepft"]) == (2, None, False, True)
    ausgebucht = client.post(f"/api/rechnungen/{rid}/ausbuchen", json={"grund": "Nachlass leer"})
    assert ausgebucht.status_code == 200, ausgebucht.text
    assert (ausgebucht.json()["status"], ausgebucht.json()["ausbuchungsgrund"]) == (
        "ausgebucht", "Nachlass leer",
    )  # fmt: skip
    assert client.get("/api/offene-posten").json()["anzahl"] == 0
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["status"] == "ausgebucht"

    # Zahlt doch noch jemand: erfassen
    bezahlt = client.post(f"/api/rechnungen/{rid}/bezahlt", json={"am": zeit.heute().isoformat()})
    assert bezahlt.json()["status"] == "bezahlt"
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["status"] == "bezahlt"


def test_erinnerung_per_brief(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, NUR_POST)
    nummer, rid = auftrag["rechnungen"][0]["nummer"], auftrag["rechnungen"][0]["id"]
    _versendet_vor(db, nummer, 43)  # Post: + 3 Tage Postlaufzeit
    assert (
        _mahnen(client, rid)["meldung"] == f"{nummer}: Zahlungserinnerung liegt in der Druckliste"
    )

    [brief] = client.get("/api/versand").json()["zu_drucken"]
    assert (brief["mahnstufe"], brief["gedruckt_am"]) == (1, None)
    assert brief["empfaenger"] == ["Paul Post", "Ahornweg 3", "80335 München"]
    assert client.post(f"/api/versand/{brief['id']}/als-versendet").status_code == 409

    pdf = client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]}).content
    seiten = PdfReader(BytesIO(pdf)).pages
    anschreiben = seiten[0].extract_text()
    frist = zeit.heute() + timedelta(days=3 + 14)
    assert "Sehr geehrter Herr Post" in anschreiben
    assert f"bis zum {frist:%d.%m.%Y}" in anschreiben
    assert "Die Rechnung liegt noch einmal bei." in anschreiben
    assert nummer in seiten[1].extract_text()  # Rechnung als Kopie dahinter

    assert client.post(f"/api/versand/{brief['id']}/als-versendet").status_code == 200
    archiv = client.get(f"/api/versand/{brief['id']}/pdf").content
    assert archiv == client.get(f"/api/versand/{brief['id']}/pdf").content
    m = _posten(client, nummer)["mahnung"]
    assert (m["stufe"], m["zuletzt"]["weg"], m["zuletzt"]["frist"]) == (
        1, "post", frist.isoformat(),
    )  # fmt: skip
    # Die Rechnung selbst bleibt unverändert
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert [r["status"] for r in detail["rechnungen"]] == ["offen"]


def test_zahlung_bricht_offenes_mahnschreiben_ab(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, NUR_POST)
    nummer, rid = auftrag["rechnungen"][0]["nummer"], auftrag["rechnungen"][0]["id"]
    _versendet_vor(db, nummer, 60)
    _mahnen(client, rid)
    assert len(client.get("/api/versand").json()["zu_drucken"]) == 1

    client.post(f"/api/rechnungen/{rid}/bezahlt", json={"am": zeit.heute().isoformat()})
    assert client.get("/api/versand").json()["zu_drucken"] == []
    verlauf = client.get(f"/api/auftraege/{auftrag['id']}").json()["verlauf"]
    assert any("abgebrochen (nicht mehr nötig)" in e["text"] for e in verlauf)


def test_mahnpause_und_institute(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    angehoerige = _versenden(client, MIT_EMAIL)
    nummer, rid = angehoerige["rechnungen"][0]["nummer"], angehoerige["rechnungen"][0]["id"]
    _versendet_vor(db, nummer, 60)

    # Pausieren nur mit Wiedervorlage – sonst gerät der Fall in Vergessenheit
    ohne = client.post(f"/api/rechnungen/{rid}/mahnpause", json={"pausiert": True})
    assert ohne.status_code == 409 and "Wiedervorlage" in ohne.json()["detail"]
    am = (zeit.heute() + timedelta(days=30)).isoformat()
    pause = client.post(
        f"/api/rechnungen/{rid}/mahnpause",
        json={"pausiert": True, "wiedervorlage_am": am, "notiz": "Ratenzahlung vereinbart"},
    )
    assert pause.json()["mahnpause"] is True
    detail = client.get(f"/api/auftraege/{angehoerige['id']}").json()
    assert detail["wiedervorlage"]["am"] == am
    assert detail["wiedervorlage"]["notiz"] == "Ratenzahlung vereinbart"
    m = _posten(client, nummer)["mahnung"]
    assert (m["pausiert"], m["faellig"], m["automatisch"]) == (True, False, False)
    assert "pausiert" in _mahnen(client, rid)["meldung"]
    client.post(f"/api/rechnungen/{rid}/mahnpause", json={"pausiert": False})
    assert _posten(client, nummer)["mahnung"]["faellig"] is True

    # Institute werden nicht automatisch gemahnt – nur als überfällig angezeigt
    institut = client.post(
        "/api/organisationen",
        json={"typ": "bestattungsinstitut", "name": "Institut", "email": "i@example.org"},
    ).json()
    auftrag = _auftrag(client, bestattungsinstitut_id=institut["id"])
    client.post(f"/api/auftraege/{auftrag['id']}/freigabe", json={"sofort": True})
    va = client.get(f"/api/auftraege/{auftrag['id']}").json()["versand"]
    client.post(f"/api/versand/{va['id']}/als-versendet")
    inst_nummer = va["rechnungsnummer"]
    _versendet_vor(db, inst_nummer, 60)
    posten = _posten(client, inst_nummer)
    assert posten["tage_ueberfaellig"] == 30
    assert (posten["mahnung"]["automatisch"], posten["mahnung"]["faellig"]) == (False, False)
    assert "nicht an Angehörige" in _mahnen(client, posten["rechnung_id"])["meldung"]


def test_auftrag_zeigt_mahnstand_wie_die_offenen_posten(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, MIT_EMAIL)
    nummer, rid = auftrag["rechnungen"][0]["nummer"], auftrag["rechnungen"][0]["id"]
    assert (auftrag["offener_posten"]["rechnungsnummer"], auftrag["mahnschreiben"]) == (nummer, [])

    _versendet_vor(db, nummer, 40)
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["offener_posten"] == _posten(client, nummer)
    assert detail["offener_posten"]["mahnung"]["faellig"] is True

    _mahnen(client, rid)
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    [schreiben] = detail["mahnschreiben"]
    assert (schreiben["stufe"], schreiben["am"]) == ("zahlungserinnerung", None)  # noch unterwegs
    assert detail["offener_posten"]["mahnung"]["laufend"]["versand_id"] == schreiben["versand_id"]

    assert detail["mahnschreiben"][0]["geplant_fuer"].startswith(_termin().date().isoformat())
    _worker(Mailer(), _nach_dem_termin)
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["mahnschreiben"][0]["am"] == _termin().date().isoformat()

    client.post(f"/api/rechnungen/{rid}/bezahlt", json={"am": zeit.heute().isoformat()})
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["offener_posten"] is None
    assert len(detail["mahnschreiben"]) == 1  # bleibt nachvollziehbar


def test_zahlung_vor_dem_termin_bricht_die_erinnerung_ab(client: TestClient, db: Session) -> None:
    """Genau dafür liegt eine Nacht dazwischen: Wer morgens den Eingang verbucht, verhindert die
    Erinnerung."""
    angemeldet_mit_praxis(client, db)
    auftrag = _versenden(client, MIT_EMAIL)
    nummer, rid = auftrag["rechnungen"][0]["nummer"], auftrag["rechnungen"][0]["id"]
    _versendet_vor(db, nummer, 40)
    _mahnen(client, rid)
    client.post(f"/api/rechnungen/{rid}/bezahlt", json={"am": zeit.heute().isoformat()})

    mailer = Mailer()
    _worker(mailer, _nach_dem_termin)
    assert mailer.gesendet == []
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["mahnschreiben"] == []  # abgebrochen
    assert any("abgebrochen (nicht mehr nötig)" in e["text"] for e in detail["verlauf"])
