from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import StubEntfernung, angemeldet_mit_praxis, auftrag_eingabe, login


def test_auftrag_anlegen(client: TestClient, db: Session, entfernung: StubEntfernung) -> None:
    angemeldet_mit_praxis(client, db)
    antwort = client.post("/api/auftraege", json=auftrag_eingabe())
    assert antwort.status_code == 201, antwort.text
    auftrag = antwort.json()

    assert auftrag["nummer"] == 1
    assert auftrag["status"] == "erfasst"
    assert auftrag["fahrstrecke_km"] == 7
    assert auftrag["fahrstrecke_quelle"] == "berechnet"
    assert auftrag["empfaenger"]["bezeichnung"] == "Anna Beispiel"
    assert auftrag["angehoerige"][0]["ist_rechnungsempfaenger"] is True
    assert auftrag["erlaubte_aktionen"] == ["Rechnung erstellen", "Rechnung freigeben"]
    # Neueste zuerst
    assert [e["text"] for e in auftrag["verlauf"]] == [
        "Fahrstrecke berechnet: 7 km",
        "Auftrag 1 angelegt",
    ]
    assert entfernung.aufrufe == 1


def test_manuelle_fahrstrecke_wird_nicht_ueberschrieben(
    client: TestClient, db: Session, entfernung: StubEntfernung
) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe(fahrstrecke_km=30)).json()
    assert (auftrag["fahrstrecke_km"], auftrag["fahrstrecke_quelle"]) == (30, "manuell")
    assert entfernung.aufrufe == 0


def test_neuer_einsatzort_verwirft_berechnete_fahrstrecke(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe()).json()

    neu = auftrag_eingabe(
        einsatzort={
            "strasse": "Andere Straße",
            "hausnummer": "1",
            "plz": "85748",
            "ort": "Garching",
        },
        angehoerige=[{**auftrag["angehoerige"][0]}],
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu).json()
    assert geaendert["fahrstrecke_km"] is None

    berechnet = client.post(f"/api/auftraege/{auftrag['id']}/fahrstrecke").json()
    assert berechnet["fahrstrecke_km"] == 7


def test_nummern_fortlaufend_und_eindeutig(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    client.post("/api/auftraege", json=auftrag_eingabe(nummer=1046))
    assert client.get("/api/auftraege/naechste-nummer").json() == {"nummer": 1047}
    assert client.post("/api/auftraege", json=auftrag_eingabe()).json()["nummer"] == 1047

    doppelt = client.post("/api/auftraege", json=auftrag_eingabe(nummer=1046))
    assert doppelt.status_code == 409
    assert "schon vergeben" in doppelt.json()["detail"]


def test_nummern_sind_pro_mandant(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db, "a@example.org")
    client.post("/api/auftraege", json=auftrag_eingabe(nummer=500))
    angemeldet_mit_praxis(client, db, "b@example.org")
    assert client.post("/api/auftraege", json=auftrag_eingabe()).json()["nummer"] == 1


def test_angehoerige_abgleichen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe()).json()
    anna = auftrag["angehoerige"][0]

    neu = auftrag_eingabe(
        angehoerige=[{**anna, "telefon": "089 123"}, {"nachname": "Beispiel", "vorname": "Max"}],
        empfaenger={"art": "angehoeriger", "index": 1},
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu).json()
    assert [a["vorname"] for a in geaendert["angehoerige"]] == ["Anna", "Max"]
    assert geaendert["angehoerige"][0]["id"] == anna["id"]
    assert geaendert["angehoerige"][0]["telefon"] == "089 123"
    assert geaendert["empfaenger"]["bezeichnung"] == "Max Beispiel"

    nur_max = auftrag_eingabe(
        angehoerige=[geaendert["angehoerige"][1]], empfaenger={"art": "angehoeriger", "index": 0}
    )
    assert (
        len(client.put(f"/api/auftraege/{auftrag['id']}", json=nur_max).json()["angehoerige"]) == 1
    )


def _institut(
    client: TestClient, modus: str = "direkt", name: str = "Bestattungen Beispiel"
) -> str:
    antwort = client.post(
        "/api/organisationen",
        json={
            "typ": "bestattungsinstitut",
            "name": name,
            "email": "info@institut.example",
            "rechnungsmodus": modus,
        },
    )
    assert antwort.status_code == 201, antwort.text
    return str(antwort.json()["id"])


AUTOMATISCH = {"art": "automatisch"}


def test_automatisch_institut_vor_angehoerigen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    inst = _institut(client)
    auftrag = client.post(
        "/api/auftraege", json=auftrag_eingabe(bestattungsinstitut_id=inst, empfaenger=AUTOMATISCH)
    ).json()
    assert auftrag["empfaenger_wahl"] == "automatisch"
    assert auftrag["empfaenger"] == {
        "art": "bestattungsinstitut",
        "id": inst,
        "bezeichnung": "Bestattungen Beispiel",
        "email": "info@institut.example",
        "automatisch": True,
    }


def test_automatisch_angehoerige_wenn_institut_nicht_annimmt(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    inst = _institut(client, "an_angehoerige")
    angehoerige = [
        {"nachname": "Post", "strasse": "Weg", "hausnummer": "1", "plz": "80331", "ort": "München"},
        {"nachname": "Mail1", "email": "eins@example.org"},
        {"nachname": "Mail2", "email": "zwei@example.org"},
    ]
    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            bestattungsinstitut_id=inst, angehoerige=angehoerige, empfaenger=AUTOMATISCH
        ),
    ).json()
    # E-Mail vor Post, bei mehreren die erste in der Liste
    assert (auftrag["empfaenger"]["bezeichnung"], auftrag["empfaenger"]["automatisch"]) == (
        "Mail1",
        True,
    )
    assert [a["nachname"] for a in auftrag["angehoerige"]] == ["Post", "Mail1", "Mail2"]

    # Reihenfolge ändern: jetzt ist Mail2 die erste mit E-Mail
    neu = auftrag_eingabe(
        bestattungsinstitut_id=inst,
        angehoerige=[auftrag["angehoerige"][i] for i in (0, 2, 1)],
        empfaenger=AUTOMATISCH,
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu).json()
    assert geaendert["empfaenger"]["bezeichnung"] == "Mail2"


def test_institut_als_empfaenger_folgt_der_zuordnung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    erstes, zweites = _institut(client, name="Erstes"), _institut(client, name="Zweites")
    eingabe = auftrag_eingabe(
        bestattungsinstitut_id=erstes, empfaenger={"art": "bestattungsinstitut"}
    )
    auftrag = client.post("/api/auftraege", json=eingabe).json()
    assert (auftrag["empfaenger"]["bezeichnung"], auftrag["empfaenger"]["automatisch"]) == (
        "Erstes",
        False,
    )

    eingabe["bestattungsinstitut_id"] = zweites
    eingabe["angehoerige"] = auftrag["angehoerige"]
    assert (
        client.put(f"/api/auftraege/{auftrag['id']}", json=eingabe).json()["empfaenger"][
            "bezeichnung"
        ]
        == "Zweites"
    )


def test_ungueltige_empfaengerwahl(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    ohne_institut = client.post(
        "/api/auftraege", json=auftrag_eingabe(empfaenger={"art": "bestattungsinstitut"})
    )
    assert ohne_institut.status_code == 422
    assert "kein Bestattungsinstitut" in ohne_institut.text

    inst = _institut(client, "an_angehoerige")
    nimmt_nicht_an = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            bestattungsinstitut_id=inst, empfaenger={"art": "bestattungsinstitut"}
        ),
    )
    assert nimmt_nicht_an.status_code == 422
    assert "nimmt keine Rechnungen an" in nimmt_nicht_an.text

    als_behoerde = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(empfaenger={"art": "behoerde", "organisation_id": inst}),
    )
    assert als_behoerde.status_code == 422

    falsch = client.post("/api/auftraege", json=auftrag_eingabe(bestattungsinstitut_id=None))
    assert falsch.status_code == 201  # ohne Institut ist alles in Ordnung
    behoerde = client.post("/api/organisationen", json={"typ": "behoerde", "name": "Amt"}).json()
    kein_institut = client.post(
        "/api/auftraege", json=auftrag_eingabe(bestattungsinstitut_id=behoerde["id"])
    )
    assert kein_institut.status_code == 422


def test_institut_braucht_email(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    antwort = client.post(
        "/api/organisationen", json={"typ": "bestattungsinstitut", "name": "Ohne Mail"}
    )
    assert antwort.status_code == 422
    assert antwort.json()["detail"][0]["loc"] == ["body", "email"]
    # Behörden dürfen ohne E-Mail angelegt werden
    assert (
        client.post("/api/organisationen", json={"typ": "behoerde", "name": "Amt"}).status_code
        == 201
    )


def test_rechnung_an_institut_zur_weiterleitung(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    inst = _institut(client, "weiterleitung")
    auftrag = client.post(
        "/api/auftraege", json=auftrag_eingabe(bestattungsinstitut_id=inst, empfaenger=AUTOMATISCH)
    ).json()
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert vorschau["empfaenger"][:2] == [
        "Zur Weiterleitung an die Angehörigen",
        "Bestattungen Beispiel",
    ]


def test_eigener_vermerk_ueber_der_anschrift(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    antwort = client.post(
        "/api/organisationen",
        json={
            "typ": "bestattungsinstitut",
            "name": "Bestattungen Beispiel",
            "email": "info@institut.example",
            "rechnungsmodus": "weiterleitung",
            "vermerk": "ZUR VERRECHNUNG MIT DEN ANGEHÖRIGEN",
        },
    )
    assert antwort.status_code == 201, antwort.text
    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(bestattungsinstitut_id=antwort.json()["id"], empfaenger=AUTOMATISCH),
    ).json()
    vorschau = client.get(f"/api/auftraege/{auftrag['id']}/rechnungsvorschau").json()
    assert vorschau["empfaenger"][:2] == [
        "ZUR VERRECHNUNG MIT DEN ANGEHÖRIGEN",
        "Bestattungen Beispiel",
    ]


def test_ungueltige_eingaben(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    assert (
        client.post(
            "/api/auftraege", json=auftrag_eingabe(empfaenger={"art": "angehoeriger", "index": 5})
        ).status_code
        == 422
    )
    halbe_adresse = auftrag_eingabe(
        angehoerige=[{"nachname": "X", "strasse": "Nur Straße"}],
        empfaenger={"art": "automatisch"},
    )
    antwort = client.post("/api/auftraege", json=halbe_adresse)
    assert antwort.status_code == 422
    assert "vollständig" in antwort.text


def test_liste_und_suche(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    client.post("/api/auftraege", json=auftrag_eingabe())
    zweite = auftrag_eingabe()
    zweite["verstorbene"] = {**zweite["verstorbene"], "nachname": "Muster"}  # type: ignore[dict-item]
    client.post("/api/auftraege", json=zweite)

    assert [z["nummer"] for z in client.get("/api/auftraege").json()] == [2, 1]
    assert [z["verstorbene"] for z in client.get("/api/auftraege?suche=must").json()] == [
        "Muster, Hans"
    ]
    assert [z["nummer"] for z in client.get("/api/auftraege?suche=1").json()] == [1]
    assert client.get("/api/auftraege?status=bezahlt").json() == []


def test_fremde_auftraege_und_organisationen_unsichtbar(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db, "a@example.org")
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe()).json()
    org = client.post("/api/organisationen", json={"typ": "behoerde", "name": "Amt A"}).json()

    angemeldet_mit_praxis(client, db, "b@example.org")
    assert client.get(f"/api/auftraege/{auftrag['id']}").status_code == 404
    assert client.get("/api/auftraege").json() == []
    assert client.get("/api/organisationen").json() == []
    mit_fremder_org = auftrag_eingabe(
        beteiligte=[org["id"]], empfaenger={"art": "behoerde", "organisation_id": org["id"]}
    )
    assert client.post("/api/auftraege", json=mit_fremder_org).status_code == 404

    login(client, "a@example.org")
    assert client.get(f"/api/auftraege/{auftrag['id']}").status_code == 200


MELDEADRESSE = {"strasse": "Ahornweg", "hausnummer": "3", "plz": "80335", "ort": "München"}


def test_meldeadresse_standardmaessig_wie_einsatzort(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe()).json()
    assert auftrag["meldeadresse_art"] == "wie_einsatzort"
    assert auftrag["meldeadresse"] == auftrag["einsatzort"]

    # Folgt dem Einsatzort, wenn dieser korrigiert wird
    neu = auftrag_eingabe(
        einsatzort={**auftrag["einsatzort"], "hausnummer": "14"},
        angehoerige=auftrag["angehoerige"],
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu).json()
    assert geaendert["meldeadresse"]["hausnummer"] == "14"


def test_abweichende_meldeadresse(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(meldeadresse_art="abweichend", meldeadresse=MELDEADRESSE),
    ).json()
    assert auftrag["meldeadresse_art"] == "abweichend"
    assert auftrag["meldeadresse"] == MELDEADRESSE
    assert auftrag["einsatzort"]["strasse"] == "Lindenstraße"

    # Zurück auf „unbekannt“: gespeicherte Adresse wird verworfen
    neu = auftrag_eingabe(
        meldeadresse_art="unbekannt", meldeadresse=MELDEADRESSE, angehoerige=auftrag["angehoerige"]
    )
    geaendert = client.put(f"/api/auftraege/{auftrag['id']}", json=neu).json()
    assert (geaendert["meldeadresse_art"], geaendert["meldeadresse"]) == ("unbekannt", None)


def test_abweichende_meldeadresse_ist_pflicht(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    ohne = client.post("/api/auftraege", json=auftrag_eingabe(meldeadresse_art="abweichend"))
    assert ohne.status_code == 422
    assert "unbekannt" in ohne.text

    unvollstaendig = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            meldeadresse_art="abweichend", meldeadresse={**MELDEADRESSE, "strasse": ""}
        ),
    )
    assert unvollstaendig.status_code == 422
    assert unvollstaendig.json()["detail"][0]["loc"] == ["body", "meldeadresse", "strasse"]


def test_auslaendische_postleitzahlen(client: TestClient, db: Session) -> None:
    """Angehörige und Institute können im Ausland sitzen; die Leichenschau ist in Deutschland."""
    angemeldet_mit_praxis(client, db)
    institut = client.post(
        "/api/organisationen",
        json={
            "typ": "bestattungsinstitut",
            "name": "Funerar Beispiel",
            "email": "info@funerar.example",
            "strasse": "Strada Exemplu",
            "hausnummer": "1",
            "plz": "440001",
            "ort": "Satu Mare",
        },
    )
    assert institut.status_code == 201, institut.text
    assert client.get("/api/organisationen").status_code == 200

    ausland = [
        {
            "nachname": "Beispiel",
            "strasse": "Kade",
            "hausnummer": "1",
            "plz": "1234 AB",
            "ort": "Leiden",
        },
        {"nachname": "Muster", "strasse": "Gasse", "hausnummer": "2", "plz": "1010", "ort": "Wien"},
    ]
    auftrag = client.post("/api/auftraege", json=auftrag_eingabe(angehoerige=ausland))
    assert auftrag.status_code == 201, auftrag.text
    assert [a["plz"] for a in auftrag.json()["angehoerige"]] == ["1234 AB", "1010"]

    einsatzort = {"strasse": "Gasse", "hausnummer": "2", "plz": "1010", "ort": "Wien"}
    assert (
        client.post("/api/auftraege", json=auftrag_eingabe(einsatzort=einsatzort)).status_code
        == 422
    )


def test_institut_das_keine_rechnungen_mehr_annimmt_ist_kein_empfaenger(
    client: TestClient, db: Session
) -> None:
    """Wird ein Institut nachträglich umgestellt, gilt bei offenen Aufträgen wieder die Regel."""
    angemeldet_mit_praxis(client, db)
    inst = _institut(client, "direkt")
    auftrag = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(
            bestattungsinstitut_id=inst, empfaenger={"art": "bestattungsinstitut"}
        ),
    ).json()
    assert auftrag["empfaenger"]["bezeichnung"] == "Bestattungen Beispiel"

    org = client.get("/api/organisationen").json()[0]
    org["rechnungsmodus"] = "an_angehoerige"
    assert client.put(f"/api/organisationen/{inst}", json=org).status_code == 200

    neu = client.get(f"/api/auftraege/{auftrag['id']}").json()
    assert neu["empfaenger_wahl"] == "bestattungsinstitut"  # gespeichert bleibt die Wahl …
    assert (neu["empfaenger"]["bezeichnung"], neu["empfaenger"]["automatisch"]) == (
        "Anna Beispiel",
        True,
    )  # … wirksam ist aber die Regel
