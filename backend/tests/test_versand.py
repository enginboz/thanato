"""Freigabe, Versand-Worker, Post und Übersicht (ADR 0006)."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe
from thanato.anwendung.worker import WIEDERHOLUNGEN, naechsten_abarbeiten
from thanato.db import bind_mandant, get_engine, get_sessionmaker
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.versandtermin import pruefe_selbstversand
from thanato.integrationen.mail import FakeMailer, Nachricht
from thanato.models import Rechnung, Versandauftrag, VersandStatus

MIT_EMAIL = [
    {"vorname": "Anna", "nachname": "Beispiel", "anrede": "frau", "email": "anna@example.org"}
]
NUR_POST = [
    {"vorname": "Paul", "nachname": "Post", "anrede": "herr",
     "strasse": "Ahornweg", "hausnummer": "3", "plz": "80335", "ort": "München"},
]  # fmt: skip


def _auftrag(
    client: TestClient, angehoerige: list[dict[str, Any]] = MIT_EMAIL, **weiter: Any
) -> dict[str, Any]:
    antwort = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(angehoerige=angehoerige, empfaenger={"art": "automatisch"}, **weiter),
    )
    assert antwort.status_code == 201, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def _freigeben(client: TestClient, aid: str, sofort: bool = True) -> dict[str, Any]:
    antwort = client.post(f"/api/auftraege/{aid}/freigabe", json={"sofort": sofort})
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


class Mailer(FakeMailer):
    """Fake, der auf Wunsch Fehler wirft."""

    def __init__(self, fehler: Exception | None = None) -> None:
        super().__init__()
        self.fehler = fehler
        self.versuche = 0

    def senden(self, nachricht: Nachricht) -> str:
        self.versuche += 1
        if self.fehler:
            raise self.fehler
        return super().senden(nachricht)


def _worker(mailer: Mailer, uhr: Callable[[], datetime] | None = None) -> bool:
    return naechsten_abarbeiten(
        get_sessionmaker(),
        lambda db, mandant_id: (mailer, "praxis@example.org"),
        uhr or (lambda: datetime.now(UTC) + timedelta(seconds=1)),
    )


def _feste_uhr(zeitpunkt: datetime) -> Callable[[], datetime]:
    return lambda: zeitpunkt


def _versand(db: Session, mandant_id: Any) -> Versandauftrag:
    db.expire_all()
    bind_mandant(db, mandant_id)
    return db.scalars(select(Versandauftrag)).one()


# --- Freigabe und E-Mail -------------------------------------------------------------------


def test_freigabe_plant_versand_nach_wartefrist(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, datum=datetime.now(UTC).date().isoformat())
    assert auftrag["versandtermin"] is not None

    nach = _freigeben(client, auftrag["id"], sofort=False)
    assert nach["status"] == "freigegeben"
    assert nach["versand"]["status"] == "geplant"
    assert nach["versand"]["weg"] == "email"
    assert nach["versand"]["empfaenger_email"] == "anna@example.org"
    termin = datetime.fromisoformat(nach["versand"]["geplant_fuer"])
    assert termin > datetime.now(UTC) and termin.astimezone().hour in (8, 9, 10)  # 9 Uhr Berlin
    # Rechnungsdatum = Versandtag
    assert nach["rechnungen"][0]["rechnungsdatum"] == termin.astimezone().date().isoformat()

    # Vor dem Termin tut der Worker nichts
    assert _worker(Mailer(), uhr=lambda: datetime.now(UTC)) is False


def test_worker_versendet_und_archiviert(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    _freigeben(client, auftrag["id"])
    mailer = Mailer()

    assert _worker(mailer) is True
    assert _worker(mailer) is False  # nichts mehr zu tun

    [nachricht] = mailer.gesendet
    assert nachricht.empfaenger == "anna@example.org"
    assert nachricht.betreff == "Leichenschau"
    assert nachricht.text.startswith("Sehr geehrte Frau Beispiel,")
    assert "Im Anhang finden Sie die Rechnung LS-0001." in nachricht.text
    assert "\n\nMit einem stillen Gruß\nDr. med. Erika Musterfrau\n" in nachricht.text
    [(dateiname, pdf)] = nachricht.anhaenge
    assert dateiname == "Rechnung_LS-0001.pdf" and pdf.startswith(b"%PDF")

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "versendet"
    assert detail["versand"]["status"] == "gesendet"
    assert "versendet per E-Mail an anna@example.org" in detail["verlauf"][0]["text"]

    bind_mandant(db, db.scalars(select(Rechnung.mandant_id)).first() or _mandant(db))
    rechnung = db.scalars(select(Rechnung)).one()
    assert rechnung.pdf_archiv == pdf  # genau das versendete PDF

    # Bezahlt markieren geht danach wie gewohnt
    bezahlt = client.post(
        f"/api/rechnungen/{detail['rechnungen'][0]['id']}/bezahlt", json={"am": "2026-03-20"}
    )
    assert bezahlt.status_code == 200


def _mandant(db: Session) -> Any:
    from thanato.models import Mandant

    return db.scalars(select(Mandant.id)).first()


def test_fehlschlag_wird_wiederholt_und_endet_als_fehlgeschlagen(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    _freigeben(client, _auftrag(client)["id"])
    mailer = Mailer(fehler=ConnectionRefusedError("Bridge nicht erreichbar"))
    mandant_id = _mandant(db)

    uhr = datetime.now(UTC) + timedelta(seconds=1)
    for versuch, pause in enumerate(WIEDERHOLUNGEN, start=1):
        assert _worker(mailer, uhr=_feste_uhr(uhr))
        va = _versand(db, mandant_id)
        assert (va.status, va.versuche) == (VersandStatus.GEPLANT, versuch)
        assert "Bridge nicht erreichbar" in (va.letzter_fehler or "")
        assert _worker(mailer, uhr=_feste_uhr(uhr)) is False  # erst nach der Pause wieder
        uhr += pause + timedelta(seconds=1)

    assert _worker(mailer, uhr=_feste_uhr(uhr))
    va = _versand(db, mandant_id)
    assert va.status == VersandStatus.FEHLGESCHLAGEN
    assert mailer.versuche == len(WIEDERHOLUNGEN) + 1

    # Manuell erneut versuchen – diesmal klappt es
    client.post(f"/api/versand/{va.id}/erneut")
    assert _worker(Mailer())
    assert _versand(db, mandant_id).status == VersandStatus.GESENDET


def test_unterbrochener_versand_wird_unklar_und_nie_doppelt_gesendet(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    _freigeben(client, _auftrag(client)["id"])
    mandant_id = _mandant(db)
    # Zustand nach Phase 1 und Absturz: in Arbeit, Frist abgelaufen
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE versand_faellig "
                "SET in_arbeit = true, faellig_ab = now() - interval '1 minute'"
            )
        )
        conn.execute(text("SELECT set_config('app.mandant_id', :m, true)"), {"m": str(mandant_id)})
        conn.execute(text("UPDATE versandauftrag SET status = 'in_arbeit', versuche = 1"))
    mailer = Mailer()

    assert _worker(mailer)
    assert mailer.versuche == 0  # nicht erneut gesendet
    va = _versand(db, mandant_id)
    assert va.status == VersandStatus.UNKLAR
    assert _worker(mailer) is False

    # Klärung von Hand: war doch angekommen
    erfasst = client.post(f"/api/versand/{va.id}/als-versendet")
    assert erfasst.json()["status"] == "gesendet"


# --- Abbrechen -----------------------------------------------------------------------------


def test_abbrechen_verwirft_bei_freigabe_erstellte_rechnung(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _freigeben(client, _auftrag(client)["id"], sofort=False)
    antwort = client.post(f"/api/versand/{auftrag['versand']['id']}/abbrechen")
    assert antwort.json()["status"] == "abgebrochen"

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "erfasst"
    assert detail["rechnungen"] == []  # nie versendet = nie ausgestellt
    assert "vor dem Versand verworfen" in detail["verlauf"][0]["text"]
    assert _worker(Mailer(), uhr=lambda: datetime.now(UTC) + timedelta(days=30)) is False

    # Erneute Freigabe bekommt wieder dieselbe Nummer
    wieder = _freigeben(client, auftrag["id"], sofort=False)
    assert [r["nummer"] for r in wieder["rechnungen"]] == ["LS-0001"]


def test_abbrechen_behaelt_vorher_erstellte_rechnung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": auftrag["datum"]}
    )
    freigegeben = _freigeben(client, auftrag["id"], sofort=False)
    client.post(f"/api/versand/{freigegeben['versand']['id']}/abbrechen")

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "abgerechnet"
    assert [r["status"] for r in detail["rechnungen"]] == ["offen"]


def test_freigegebener_auftrag_kann_nicht_bezahlt_oder_storniert_werden(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _freigeben(client, _auftrag(client)["id"], sofort=False)
    rid = auftrag["rechnungen"][0]["id"]
    assert (
        client.post(f"/api/rechnungen/{rid}/bezahlt", json={"am": "2026-03-20"}).status_code == 409
    )
    assert client.post(f"/api/rechnungen/{rid}/storno", json={"grund": "x"}).status_code == 409


# --- Post ----------------------------------------------------------------------------------


def _brief(client: TestClient) -> tuple[dict[str, Any], dict[str, Any]]:
    auftrag = _freigeben(client, _auftrag(client, angehoerige=NUR_POST)["id"])
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    return auftrag, brief


def test_brief_rechnung_entsteht_erst_beim_druck(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag, brief = _brief(client)
    assert auftrag["status"] == "freigegeben"
    assert auftrag["rechnungen"] == []  # noch keine Rechnung …
    assert auftrag["versand"]["rechnungsnummer"] == "LS-0001"  # … aber die Nummer steht fest
    assert auftrag["versand"]["gedruckt_am"] is None
    assert "Brief liegt in der Druckliste" in auftrag["verlauf"][0]["text"]
    assert (brief["faellig"], brief["gedruckt_am"], brief["summe"]) == (True, None, "179.50")
    assert brief["leichenschau"] == auftrag["datum"]
    assert _worker(Mailer()) is False  # Briefe verschickt der Worker nicht

    # Vor dem Druck: Entwurf mit Begleitschreiben ansehen, aber nicht als versendet erfassen
    entwurf = PdfReader(BytesIO(client.get(f"/api/versand/{brief['id']}/pdf").content)).pages
    assert len(entwurf) == 2 and "ENTWURF" in entwurf[0].extract_text()
    zu_frueh = client.post(f"/api/versand/{brief['id']}/als-versendet")
    assert zu_frueh.status_code == 409 and "zuerst drucken" in zu_frueh.json()["detail"]

    druck = client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]})
    seiten = PdfReader(BytesIO(druck.content)).pages
    assert len(seiten) == 2  # Begleitschreiben + Rechnung
    assert "Sehr geehrter Herr Post" in seiten[0].extract_text()
    assert "ENTWURF" not in seiten[0].extract_text()

    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    [rechnung] = detail["rechnungen"]
    assert rechnung["nummer"] == "LS-0001"
    assert rechnung["rechnungsdatum"] == zeit.heute().isoformat()  # Drucktag
    assert detail["versand"]["gedruckt_am"] is not None
    assert "gedruckt" in detail["verlauf"][0]["text"]
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    assert brief["text"].startswith("Sehr geehrter Herr Post,")
    assert "Beiliegend finden Sie die Rechnung LS-0001." in brief["text"]
    assert brief["text"].endswith("Mit einem stillen Gruß\nDr. med. Erika Musterfrau")

    # Nochmal drucken (z. B. Papierstau): keine neue Rechnung
    client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]})
    assert len(client.get(f"/api/auftraege/{auftrag['id']}").json()["rechnungen"]) == 1

    client.post(f"/api/versand/{brief['id']}/als-versendet")
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "versendet"
    assert client.get("/api/versand").json()["zu_drucken"] == []


def test_brief_mit_vorhandener_rechnung_muss_trotzdem_gedruckt_werden(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, angehoerige=NUR_POST)
    client.post(
        f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": auftrag["datum"]}
    )
    _freigeben(client, auftrag["id"])
    [brief] = client.get("/api/versand").json()["zu_drucken"]
    assert brief["gedruckt_am"] is None  # Rechnung gibt es schon, gedruckt ist trotzdem nichts
    zu_frueh = client.post(f"/api/versand/{brief['id']}/als-versendet")
    assert zu_frueh.status_code == 409

    client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]})
    assert client.post(f"/api/versand/{brief['id']}/als-versendet").status_code == 200
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert detail["status"] == "versendet"
    assert len(detail["rechnungen"]) == 1  # die vorhandene, keine neue


def test_brief_abbrechen_vor_und_nach_dem_druck(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag, brief = _brief(client)
    client.post(f"/api/versand/{brief['id']}/abbrechen")
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert (detail["status"], detail["rechnungen"]) == ("erfasst", [])
    assert "noch nicht gedruckt" in detail["verlauf"][0]["text"]

    # Gedruckt, aber nie abgeschickt: Rechnung wird verworfen, Nummer wieder frei
    _, brief = _brief(client)
    client.post("/api/versand/druck", json={"versand_ids": [brief["id"]]})
    client.post(f"/api/versand/{brief['id']}/abbrechen")
    detail = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert (detail["status"], detail["rechnungen"]) == ("erfasst", [])
    assert _freigeben(client, auftrag["id"])["versand"]["rechnungsnummer"] == "LS-0001"


def test_vorschau_bei_brief_mit_begleitschreiben(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client, angehoerige=NUR_POST)
    seiten = PdfReader(
        BytesIO(client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau.pdf").content)
    ).pages
    assert len(seiten) == 2
    assert "Sehr geehrter Herr Post" in seiten[0].extract_text()


def test_ohne_email_und_ohne_postanschrift_nicht_freigebbar(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    antwort = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            angehoerige=[{"nachname": "Ohne"}], empfaenger={"art": "angehoeriger", "index": 0}
        ),
    )
    auftrag = antwort.json()
    freigabe = client.post(f"/api/auftraege/{auftrag['id']}/freigabe", json={"sofort": True})
    assert freigabe.status_code == 409
    assert "weder E-Mail-Adresse noch vollständige Postanschrift" in freigabe.json()["detail"]


# --- Übersicht und Sammelfreigabe ------------------------------------------------------------


def test_uebersicht_und_sammelfreigabe(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    institut = client.post(
        "/api/organisationen",
        json={"typ": "bestattungsinstitut", "name": "Institut", "email": "i@example.org"},
    ).json()
    gut = _auftrag(client, bestattungsinstitut_id=institut["id"])
    weit = _auftrag(client, fahrstrecke_km=40)
    offen = _auftrag(client, angehoerige=[])

    bereit = {z["auftragsnummer"]: z for z in client.get("/api/versand").json()["bereit"]}
    assert bereit[gut["nummer"]]["warnungen"] == []
    assert bereit[gut["nummer"]]["empfaenger"] == "Institut"
    assert bereit[gut["nummer"]]["summe"] == "179.50"
    assert "Reiseentschädigung (40 km)" in bereit[weit["nummer"]]["warnungen"]
    assert "Rechnungsempfänger" in bereit[offen["nummer"]]["hindernis"]

    ergebnisse = client.post(
        "/api/versand/freigeben", json={"auftrag_ids": [gut["id"], offen["id"], weit["id"]]}
    ).json()
    assert [e["ok"] for e in ergebnisse] == [True, False, True]
    uebersicht = client.get("/api/versand").json()
    assert len(uebersicht["geplant"]) == 2
    assert [z["auftragsnummer"] for z in uebersicht["bereit"]] == [offen["nummer"]]
    an_institut = next(v for v in uebersicht["geplant"] if v["auftragsnummer"] == gut["nummer"])
    assert "zur durchgeführten Leichenschau.\n\nBeste Grüße" in an_institut["text"]


def test_pdf_entwurf_ohne_speichern(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    pdf = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert "ENTWURF" in PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["rechnungen"] == []


# --- Mandantentrennung im Worker ---------------------------------------------------------------


def test_warteschlange_enthaelt_nur_ids_und_zeiten() -> None:
    spalten = {c["name"] for c in inspect(get_engine()).get_columns("versand_faellig")}
    assert spalten == {"versandauftrag_id", "mandant_id", "faellig_ab", "in_arbeit"}


def test_worker_arbeitet_im_kontext_des_jeweiligen_mandanten(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db, "a@example.org")
    _freigeben(client, _auftrag(client)["id"])
    angemeldet_mit_praxis(client, db, "b@example.org")
    _freigeben(
        client, _auftrag(client, angehoerige=[{**MIT_EMAIL[0], "email": "b@example.org"}])["id"]
    )
    mailer = Mailer()
    while _worker(mailer):
        pass
    assert sorted(n.empfaenger for n in mailer.gesendet) == ["anna@example.org", "b@example.org"]
    # B sieht nur seinen eigenen Versand
    assert [v["empfaenger_email"] for v in client.get("/api/versand").json()["versendet"]] == [
        "b@example.org"
    ]


# --- Mail-Einstellungen ----------------------------------------------------------------------


def test_mail_einstellungen_passwort_verschluesselt_und_nie_ausgeliefert(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    eingabe = {
        "smtp_host": "127.0.0.1", "smtp_port": 1025, "tls": "starttls", "zertifikat_pruefen": False,
        "benutzer": "praxis@example.org", "passwort": "geheim-123",
        "absender": "praxis@example.org",
    }  # fmt: skip
    antwort = client.put("/api/einstellungen/mail", json=eingabe).json()
    assert antwort["passwort_gesetzt"] is True
    assert "passwort" not in antwort
    assert client.get("/api/einstellungen/mail").json()["modus"] == "fake"

    with get_engine().connect() as conn:
        conn.execute(
            text("SELECT set_config('app.mandant_id', :m, false)"), {"m": str(_mandant(db))}
        )
        gespeichert = conn.execute(
            text("SELECT passwort_verschluesselt FROM mail_einstellungen")
        ).scalar_one()
    assert "geheim-123" not in gespeichert

    # Ohne neues Passwort bleibt das alte erhalten
    ohne = {k: v for k, v in eingabe.items() if k != "passwort"}
    assert client.put("/api/einstellungen/mail", json=ohne).json()["passwort_gesetzt"] is True

    test = client.post("/api/einstellungen/mail/test")
    assert test.status_code == 200
    assert "Fake-Modus" in test.json()["detail"]


@pytest.mark.parametrize(
    ("anrede", "erwartet"),
    [
        ("frau", "Sehr geehrte Frau Beispiel,"),
        ("herr", "Sehr geehrter Herr Beispiel,"),
        (None, "Guten Tag Anna Beispiel,"),
    ],
)
def test_anrede_im_mailtext(
    client: TestClient, db: Session, anrede: str | None, erwartet: str
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _freigeben(
        client, _auftrag(client, angehoerige=[{**MIT_EMAIL[0], "anrede": anrede}])["id"]
    )
    [versand] = client.get("/api/versand").json()["geplant"]
    assert versand["text"].startswith(erwartet)
    assert auftrag["status"] == "freigegeben"


# --- Selbst verschickt -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("am", "fehler"),
    [
        (date(2026, 12, 2), None),  # Rechnungsdatum selbst
        (date(2026, 12, 4), None),  # heute
        (date(2026, 12, 5), "Zukunft"),
        (date(2026, 12, 1), "vor dem Rechnungsdatum"),
    ],
)
def test_selbstversand_datum(am: date, fehler: str | None) -> None:
    if fehler is None:
        pruefe_selbstversand(am, date(2026, 12, 2), date(2026, 12, 4))
        return
    with pytest.raises(FachlicherFehler, match=fehler):
        pruefe_selbstversand(am, date(2026, 12, 2), date(2026, 12, 4))


def test_selbst_verschickt(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _auftrag(client)
    heute = zeit.heute()
    vorgestern = (heute - timedelta(days=2)).isoformat()
    pfad = f"/api/auftraege/{auftrag['id']}/selbst-verschickt"
    eingabe = {"am": vorgestern, "weg": "email", "notiz": "mit Frage nach dem Stand"}

    # Ohne erstellte Rechnung gibt es nichts zu erfassen
    assert client.post(pfad, json=eingabe).status_code == 409

    client.post(f"/api/auftraege/{auftrag['id']}/rechnungen", json={"rechnungsdatum": vorgestern})
    zu_spaet = {**eingabe, "am": (heute + timedelta(days=1)).isoformat()}
    assert "Zukunft" in client.post(pfad, json=zu_spaet).json()["detail"]

    antwort = client.post(pfad, json=eingabe)
    assert antwort.status_code == 200, antwort.text
    detail = antwort.json()
    [rechnung] = detail["rechnungen"]
    assert (detail["status"], rechnung["versandweg"]) == ("versendet", "email")
    tag = f"{heute - timedelta(days=2):%d.%m.%Y}"
    assert detail["verlauf"][0]["text"] == (
        f"Rechnung LS-0001 selbst verschickt am {tag} per E-Mail: mit Frage nach dem Stand"
    )

    # Nichts geht hinaus, aber das Zahlungsziel läuft ab dem Versandtag
    mailer = Mailer()
    assert _worker(mailer) is False and mailer.gesendet == []
    [posten] = client.get("/api/offene-posten").json()["posten"]
    assert (posten["versendet_am"], posten["tage_seit_versand"]) == (vorgestern, 2)
    assert client.get("/api/versand").json()["bereit"] == []
    db.rollback()
    bind_mandant(db, _mandant(db))
    archiviert = db.scalars(select(Rechnung)).unique().one()
    assert (archiviert.pdf_archiv or b"").startswith(b"%PDF")

    # Nur einmal
    assert client.post(pfad, json=eingabe).status_code == 409


def test_selbst_verschickt_nicht_bei_geplantem_versand(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = _freigeben(client, _auftrag(client)["id"], sofort=False)
    antwort = client.post(
        f"/api/auftraege/{auftrag['id']}/selbst-verschickt",
        json={"am": zeit.heute().isoformat(), "weg": "email"},
    )
    assert antwort.status_code == 409
    assert client.get(f"/api/auftraege/{auftrag['id']}").json()["status"] == "freigegeben"
