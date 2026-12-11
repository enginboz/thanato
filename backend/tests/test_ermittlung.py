"""Bestattungsinstitut bei einer Auskunftsstelle erfragen (z. B. Städtische Friedhöfe München)."""

from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe
from thanato.anwendung.worker import _fake_mailer
from thanato.domain import zeit


def _org(client: TestClient, **daten: Any) -> dict[str, Any]:
    antwort = client.post("/api/organisationen", json=daten)
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _stelle(client: TestClient) -> dict[str, Any]:
    return _org(
        client,
        typ="behoerde",
        name="Städtische Friedhöfe München",
        email="auskunft@friedhoefe.example",
        auskunft_bestattungsinstitut=True,
    )


def _ohne_empfaenger(client: TestClient) -> dict[str, Any]:
    antwort = client.post(
        "/api/auftraege", json=auftrag_eingabe(angehoerige=[], empfaenger={"art": "automatisch"})
    )
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_erfragen_und_institut_erfassen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    stelle, a = _stelle(client), _ohne_empfaenger(client)
    pfad = f"/api/auftraege/{a['id']}/institut-erfragen"

    vorschau = client.get(pfad, params={"stelle_id": stelle["id"]}).json()
    assert vorschau["email"] == "auskunft@friedhoefe.example"
    assert "Könnten Sie mir bitte das zuständige Bestattungsinstitut mitteilen?" in vorschau["text"]
    assert "Vielen Dank und freundliche Grüße" in vorschau["text"]

    vorher = len(_fake_mailer.gesendet)
    antwort = client.post(pfad, json={"stelle_id": stelle["id"]})
    assert antwort.status_code == 200, antwort.text
    mail = _fake_mailer.gesendet[vorher]
    assert (mail.empfaenger, mail.betreff) == ("auskunft@friedhoefe.example", vorschau["betreff"])
    detail = antwort.json()
    assert detail["institut_erfragt"] is True
    frist = (zeit.heute() + timedelta(days=7)).isoformat()
    assert detail["wiedervorlage"]["am"] == frist
    assert any(
        "Bestattungsinstitut bei Städtische Friedhöfe" in e["text"] for e in detail["verlauf"]
    )

    # Die Stelle nennt das Institut: gilt als beauftragt, Rechnung geht an das Institut
    institut = _org(client, typ="bestattungsinstitut", name="Pietät Exempel", email="p@ex.example")
    antwort = client.post(
        f"/api/auftraege/{a['id']}/institut-ermittelt",
        json={"institut_id": institut["id"], "vermerk": "Mail vom 11.12."},
    )
    assert antwort.status_code == 200, antwort.text
    detail = antwort.json()
    assert (detail["bestattungsinstitut"]["name"], detail["beauftragung"]) == (
        "Pietät Exempel",
        "bestaetigt",
    )
    assert detail["empfaenger"]["bezeichnung"] == "Pietät Exempel"
    assert (detail["wiedervorlage"], detail["institut_erfragt"]) == (None, False)
    assert any(
        "Auskunft: beauftragt ist Pietät Exempel (Mail vom 11.12.)" in e["text"]
        for e in detail["verlauf"]
    )
    assert client.post(f"/api/auftraege/{a['id']}/freigabe", json={}).status_code == 200


def test_keine_auskunft_und_grenzen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    stelle, a = _stelle(client), _ohne_empfaenger(client)
    client.post(f"/api/auftraege/{a['id']}/institut-erfragen", json={"stelle_id": stelle["id"]})
    detail = client.post(f"/api/auftraege/{a['id']}/institut-ermittelt", json={}).json()
    assert (detail["wiedervorlage"], detail["bestattungsinstitut"]) == (None, None)
    zu_tun = {z["art"] for z in client.get("/api/uebersicht").json()["zu_tun"]}
    assert "unvollstaendig" in zu_tun  # taucht wieder auf

    # Nur ausgewiesene Auskunftsstellen; nicht bei schon bekanntem Institut
    amt = _org(client, typ="behoerde", name="Gesundheitsamt", email="g@amt.example")
    antwort = client.post(
        f"/api/auftraege/{a['id']}/institut-erfragen", json={"stelle_id": amt["id"]}
    )
    assert antwort.status_code == 409 and "Auskunftsstelle" in antwort.json()["detail"]
    institut = _org(client, typ="bestattungsinstitut", name="Institut", email="i@ex.example")
    mit = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            bestattungsinstitut_id=institut["id"], empfaenger={"art": "automatisch"}
        ),
    ).json()
    antwort = client.post(
        f"/api/auftraege/{mit['id']}/institut-erfragen", json={"stelle_id": stelle["id"]}
    )
    assert (
        antwort.status_code == 409 and "schon ein Bestattungsinstitut" in antwort.json()["detail"]
    )

    # Der Haken gilt nur für Behörden
    inst = _org(
        client,
        typ="bestattungsinstitut",
        name="X",
        email="x@ex.example",
        auskunft_bestattungsinstitut=True,
    )
    assert inst["auskunft_bestattungsinstitut"] is False
