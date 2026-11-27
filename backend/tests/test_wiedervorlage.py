from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe
from thanato.anwendung.auftraege import wiedervorlage_setzen
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.wiedervorlage import Wiedervorlage, ist_faellig, protokolltexte, pruefe_neue
from thanato.models import Auftrag

HEUTE = date(2026, 11, 27)
W = Wiedervorlage(date(2026, 12, 3), "Kripo anrufen")

# --- Fachregel -----------------------------------------------------------------------------


def test_faellig_ab_dem_tag_selbst() -> None:
    assert not ist_faellig(None, HEUTE)
    assert not ist_faellig(Wiedervorlage(HEUTE + timedelta(days=1)), HEUTE)
    assert ist_faellig(Wiedervorlage(HEUTE), HEUTE)
    assert ist_faellig(Wiedervorlage(HEUTE - timedelta(days=300)), HEUTE)


def test_neue_wiedervorlage_nicht_in_der_vergangenheit() -> None:
    pruefe_neue(Wiedervorlage(HEUTE), HEUTE)
    with pytest.raises(FachlicherFehler, match="Vergangenheit"):
        pruefe_neue(Wiedervorlage(HEUTE - timedelta(days=1)), HEUTE)


@pytest.mark.parametrize(
    ("alt", "neu", "vermerk", "erwartet"),
    [
        (None, W, None, ["Neue Wiedervorlage am 03.12.2026: Kripo anrufen"]),
        (
            W,
            Wiedervorlage(date(2026, 12, 10)),
            None,
            ["Wiedervorlage geändert: 10.12.2026"],
        ),
        (W, W, None, []),
        (W, None, None, ["Wiedervorlage erledigt"]),
        (W, None, "Tochter ermittelt", ["Wiedervorlage erledigt: Tochter ermittelt"]),
        (
            W,
            Wiedervorlage(date(2027, 1, 15), "Amt fragen"),
            "Zahlt im Januar",
            [
                "Wiedervorlage erledigt: Zahlt im Januar",
                "Neue Wiedervorlage am 15.01.2027: Amt fragen",
            ],
        ),
        # Erledigt und mit demselben Termin wieder vorgelegt
        (W, W, "Niemand erreicht", ["Wiedervorlage erledigt: Niemand erreicht"]),
    ],
)
def test_protokolltexte(
    alt: Wiedervorlage | None, neu: Wiedervorlage | None, vermerk: str | None, erwartet: list[str]
) -> None:
    assert protokolltexte(alt, neu, vermerk) == erwartet


# --- API -----------------------------------------------------------------------------------


def _anlegen(client: TestClient, **abweichend: object) -> dict:  # type: ignore[type-arg]
    antwort = client.post("/api/auftraege", json=auftrag_eingabe(**abweichend))
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _setzen(client: TestClient, aid: str, **eingabe: object) -> dict:  # type: ignore[type-arg]
    antwort = client.put(f"/api/auftraege/{aid}/wiedervorlage", json=eingabe)
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_setzen_aendern_erledigen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _anlegen(client)
    assert auftrag["wiedervorlage"] is None

    morgen = (zeit.heute() + timedelta(days=1)).isoformat()
    a = _setzen(client, auftrag["id"], am=morgen, notiz="Nachlassgericht anschreiben")
    assert a["wiedervorlage"] == {
        "am": morgen,
        "notiz": "Nachlassgericht anschreiben",
        "faellig": False,
    }

    heute = zeit.heute().isoformat()
    a = _setzen(client, auftrag["id"], am=heute, notiz="Nachlassgericht anschreiben")
    assert a["wiedervorlage"]["faellig"] is True

    a = _setzen(client, auftrag["id"], am=None, vermerk="Sohn ermittelt")
    assert a["wiedervorlage"] is None
    texte = [e["text"] for e in a["verlauf"]]
    assert texte[:3] == [
        "Wiedervorlage erledigt: Sohn ermittelt",
        f"Wiedervorlage geändert: {zeit.heute():%d.%m.%Y}: Nachlassgericht anschreiben",
        f"Neue Wiedervorlage am {zeit.heute() + timedelta(days=1):%d.%m.%Y}: "
        "Nachlassgericht anschreiben",
    ]


def test_vergangenes_datum_wird_abgelehnt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _anlegen(client)
    gestern = (zeit.heute() - timedelta(days=1)).isoformat()
    antwort = client.put(f"/api/auftraege/{auftrag['id']}/wiedervorlage", json={"am": gestern})
    assert antwort.status_code == 409


def test_faellige_wiedervorlage_behaelt_ihr_datum_wenn_nur_die_notiz_sich_aendert() -> None:
    """Etwa aus der Altanwendung übernommen: Geprüft wird nur ein neues Datum."""
    auftrag = Auftrag(wiedervorlage_am=date(2026, 2, 28), ereignisse=[])
    wiedervorlage_setzen(auftrag, None, Wiedervorlage(date(2026, 2, 28), "Amt fragen"), None, HEUTE)
    assert (auftrag.wiedervorlage_am, auftrag.wiedervorlage_notiz) == (
        date(2026, 2, 28),
        "Amt fragen",
    )
    with pytest.raises(FachlicherFehler):
        wiedervorlage_setzen(auftrag, None, Wiedervorlage(date(2026, 3, 1)), None, HEUTE)


def test_liste_filtert_und_sortiert_nach_termin(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    ohne = _anlegen(client, nummer=1)
    spaet = _anlegen(client, nummer=2)
    frueh = _anlegen(client, nummer=3)
    _setzen(client, spaet["id"], am=(zeit.heute() + timedelta(days=30)).isoformat())
    _setzen(client, frueh["id"], am=zeit.heute().isoformat(), notiz="Kripo anrufen")

    liste = client.get("/api/auftraege", params={"wiedervorlage": True}).json()
    assert [(z["nummer"], z["wiedervorlage_faellig"]) for z in liste] == [(3, True), (2, False)]
    assert [z["wiedervorlage_notiz"] for z in liste] == ["Kripo anrufen", None]

    alle = client.get("/api/auftraege").json()
    assert [z["nummer"] for z in alle] == [3, 2, 1]
    assert next(z for z in alle if z["id"] == ohne["id"])["wiedervorlage_am"] is None


def test_zahlung_erledigt_die_wiedervorlage(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _anlegen(client)
    _setzen(client, auftrag["id"], am=zeit.heute().isoformat(), notiz="Beim Amt nachfragen")
    rechnung = client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": "2026-03-12"}
    ).json()
    client.post(f"/api/rechnungen/{rechnung['id']}/bezahlt", json={"am": "2026-03-20"})

    a = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert a["wiedervorlage"] is None
    assert "Wiedervorlage erledigt: Zahlung eingegangen" in [e["text"] for e in a["verlauf"]]
