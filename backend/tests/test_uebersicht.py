"""Startseite: „Zu tun“ nur bei Handlungsbedarf, alles andere „im Blick“."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import STAMMDATEN, angemeldet_mit_praxis
from tests.test_mahnwesen import _sql
from tests.test_offene_posten import _versenden, _versendet_vor
from tests.test_versand import MIT_EMAIL, _auftrag
from thanato.domain import zeit


def _uebersicht(client: TestClient) -> dict[str, Any]:
    antwort = client.get("/api/uebersicht")
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _zu_tun(client: TestClient) -> dict[str, list[dict[str, Any]]]:
    return {z["art"]: z["faelle"] for z in _uebersicht(client)["zu_tun"]}


def _an_institut(
    client: TestClient, angehoerige: list[dict[str, Any]] = MIT_EMAIL
) -> dict[str, Any]:
    """Versendete Rechnung an ein Institut, das Rechnungen annimmt."""
    institut = client.post(
        "/api/organisationen",
        json={"typ": "bestattungsinstitut", "name": "Institut", "email": "i@example.org"},
    ).json()
    auftrag = _auftrag(client, angehoerige=angehoerige, bestattungsinstitut_id=institut["id"])
    client.post(f"/api/auftraege/{auftrag['id']}/freigabe", json={"sofort": True})
    va = client.get(f"/api/auftraege/{auftrag['id']}").json()["versand"]
    client.post(f"/api/versand/{va['id']}/als-versendet")
    return client.get(f"/api/auftraege/{auftrag['id']}").json()  # type: ignore[no-any-return]


def test_leer_und_freigabe(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    u = _uebersicht(client)
    assert (u["zu_tun"], u["praxisdaten_fehlen"], u["im_blick"]["offen_anzahl"]) == ([], False, 0)

    bereit = _auftrag(client)
    ohne_empfaenger = _auftrag(client, angehoerige=[])
    zu_tun = _zu_tun(client)
    assert [f["auftragsnummer"] for f in zu_tun["freigabe"]] == [bereit["nummer"]]
    [fall] = zu_tun["unvollstaendig"]
    assert fall["auftragsnummer"] == ohne_empfaenger["nummer"] and "Rechnungsempfänger" in (
        fall["hinweis"] or ""
    )


def test_angehoerige_mahnen_und_pausieren(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _versenden(client, MIT_EMAIL)
    nummer, rid = a["rechnungen"][0]["nummer"], a["rechnungen"][0]["id"]

    _versendet_vor(db, nummer, 35)  # 5 Tage überfällig: Erinnerung erst nach 10 Tagen
    u = _uebersicht(client)
    assert u["zu_tun"] == [] and u["im_blick"]["offen_anzahl"] == 1

    _versendet_vor(db, nummer, 45)
    [fall] = _zu_tun(client)["mahnschreiben"]
    assert fall["hinweis"] == f"{nummer}: Zahlungserinnerung fällig"

    # Pausiert mit Wiedervorlage: nichts zu tun, nur im Blick
    am = (zeit.heute() + timedelta(days=30)).isoformat()
    client.post(f"/api/rechnungen/{rid}/mahnpause", json={"pausiert": True, "wiedervorlage_am": am})
    u = _uebersicht(client)
    assert (u["zu_tun"], u["im_blick"]["zurueckgestellt"]) == ([], 1)
    assert u["im_blick"]["naechste_wiedervorlage"] == am

    # Altfall: Pause ohne Wiedervorlage → Datum setzen
    _sql(db, "UPDATE auftrag SET wiedervorlage_am = NULL WHERE id = :id", id=a["id"])
    assert "Datum setzen" in _zu_tun(client)["pause_ohne_wiedervorlage"][0]["hinweis"]

    # Fällige Wiedervorlage
    _sql(db, "UPDATE auftrag SET wiedervorlage_am = :am, wiedervorlage_notiz = 'Amt anrufen'"
         " WHERE id = :id", am=zeit.heute(), id=a["id"])  # fmt: skip
    zu_tun = _zu_tun(client)
    assert zu_tun["wiedervorlage"][0]["hinweis"] == "fällig heute: Amt anrufen"
    assert "pause_ohne_wiedervorlage" not in zu_tun
    assert _uebersicht(client)["im_blick"]["zurueckgestellt"] == 0  # nur an einer Stelle


def test_wiedervorlage_stellt_unvollstaendigen_auftrag_zurueck(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client, angehoerige=[])
    pfad = f"/api/auftraege/{a['id']}/wiedervorlage"
    assert list(_zu_tun(client)) == ["unvollstaendig"]

    # Termin in der Zukunft: nichts zu tun, nur im Blick
    am = (zeit.heute() + timedelta(days=7)).isoformat()
    client.put(pfad, json={"am": am, "notiz": "Nachlassgericht"})
    u = _uebersicht(client)
    assert (u["zu_tun"], u["im_blick"]["zurueckgestellt"]) == ([], 1)

    # Fällig: nur unter den Wiedervorlagen
    client.put(pfad, json={"am": zeit.heute().isoformat(), "notiz": "Nachlassgericht"})
    u = _uebersicht(client)
    assert [z["art"] for z in u["zu_tun"]] == ["wiedervorlage"]
    assert u["im_blick"]["zurueckgestellt"] == 0

    # Erledigt, Empfänger fehlt weiter: taucht von selbst wieder auf
    client.put(pfad, json={"am": None, "vermerk": "keine Auskunft"})
    assert list(_zu_tun(client)) == ["unvollstaendig"]


def test_wiedervorlage_haelt_keine_freigabe_auf(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _auftrag(client)
    am = (zeit.heute() + timedelta(days=7)).isoformat()
    client.put(f"/api/auftraege/{a['id']}/wiedervorlage", json={"am": am})
    u = _uebersicht(client)
    assert [z["art"] for z in u["zu_tun"]] == ["freigabe"]
    assert u["im_blick"]["zurueckgestellt"] == 0


def test_institut_erst_nach_schonfrist(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _an_institut(client)
    nummer = a["rechnungen"][0]["nummer"]

    _versendet_vor(db, nummer, 40)  # 10 Tage überfällig, Schonfrist 14
    u = _uebersicht(client)
    assert (u["zu_tun"], u["im_blick"]["verzug"]) == ([], 1)

    _versendet_vor(db, nummer, 45)
    [fall] = _zu_tun(client)["nachfassen"]
    assert fall["institut"] == "Institut"
    assert fall["hinweis"] == f"{nummer} an Institut: 15 Tage überfällig – an Angehörige umstellen?"

    # Mit Wiedervorlage zurückgestellt – auch ohne Mahnpause
    pfad = f"/api/auftraege/{a['id']}/wiedervorlage"
    client.put(pfad, json={"am": (zeit.heute() + timedelta(days=7)).isoformat()})
    u = _uebersicht(client)
    assert (u["zu_tun"], u["im_blick"]["zurueckgestellt"]) == ([], 1)
    client.put(pfad, json={"am": None})

    # Schonfrist ist einstellbar
    client.put("/api/stammdaten", json={**STAMMDATEN, "nachfassen_nach_tagen": 30})
    assert _uebersicht(client)["im_blick"]["verzug"] == 1


def test_an_angehoerige_umstellen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    a = _an_institut(client)
    nummer = a["rechnungen"][0]["nummer"]
    _versendet_vor(db, nummer, 45)
    assert _zu_tun(client)["nachfassen"][0]["auftrag_id"] == a["id"]

    antwort = client.post(
        f"/api/auftraege/{a['id']}/an-angehoerige", json={"institut_sperren": True}
    )
    assert antwort.status_code == 200, antwort.text
    detail = antwort.json()
    assert (detail["status"], detail["rechnungen"][0]["status"]) == ("erfasst", "storniert")
    assert detail["rechnungen"][0]["storno_grund"] == "Institut zahlt nicht"
    assert detail["empfaenger"]["bezeichnung"] == "Anna Beispiel"
    texte = [e["text"] for e in detail["verlauf"]]
    assert "Rechnung geht künftig an Anna Beispiel statt an Institut" in texte
    assert "Institut nimmt künftig keine Rechnungen an" in texte
    assert detail["bestattungsinstitut"]["rechnungsmodus"] == "an_angehoerige"

    # Nicht mehr nachfassen, sondern neu freigeben
    zu_tun = _zu_tun(client)
    assert "nachfassen" not in zu_tun
    assert [f["auftrag_id"] for f in zu_tun["freigabe"]] == [a["id"]]


def test_umstellen_nur_mit_erreichbaren_angehoerigen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    ohne = _an_institut(client, angehoerige=[{"vorname": "Max", "nachname": "Unbekannt"}])
    antwort = client.post(f"/api/auftraege/{ohne['id']}/an-angehoerige", json={})
    assert (
        antwort.status_code == 409
        and "E-Mail-Adresse oder Postanschrift" in (antwort.json()["detail"])
    )
    assert client.get(f"/api/auftraege/{ohne['id']}").json()["rechnungen"][0]["status"] == "offen"

    an_angehoerige = _versenden(client, MIT_EMAIL)
    antwort = client.post(f"/api/auftraege/{an_angehoerige['id']}/an-angehoerige", json={})
    assert (
        antwort.status_code == 409
        and "nicht an ein Bestattungsinstitut" in (antwort.json()["detail"])
    )
