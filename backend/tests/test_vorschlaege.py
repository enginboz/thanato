from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import angemeldet_mit_praxis, auftrag_eingabe


def _ort(strasse: str, hausnummer: str = "1", plz: str = "80331") -> dict[str, str]:
    return {"strasse": strasse, "hausnummer": hausnummer, "plz": plz, "ort": "München"}


def _auftrag(client: TestClient, **abweichend: object) -> None:
    antwort = client.post(
        "/api/auftraege",
        json=auftrag_eingabe(angehoerige=[], empfaenger={"art": "automatisch"}, **abweichend),
    )
    assert antwort.status_code == 201, antwort.text


def _suche(client: TestClient, suche: str) -> list[dict[str, object]]:
    antwort = client.get("/api/adressen/vorschlaege", params={"suche": suche})
    assert antwort.status_code == 200, antwort.text
    return antwort.json()  # type: ignore[no-any-return]


def test_suche_ab_wortanfang(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _auftrag(client, einsatzort=_ort("Kastanienring"))
    _auftrag(client, einsatzort=_ort("Am Kanal"))
    _auftrag(client, einsatzort=_ort("Ost-Kaiserweg"))
    _auftrag(client, einsatzort=_ort("Ahornweg"))  # „ka“ nur mitten im Wort: kein Treffer

    assert sorted(str(v["strasse"]) for v in _suche(client, "ka")) == [
        "Am Kanal",
        "Kastanienring",
        "Ost-Kaiserweg",
    ]
    assert [v["strasse"] for v in _suche(client, "kas")] == ["Kastanienring"]
    assert _suche(client, "orn") == []


def test_suche_nach_plz(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _auftrag(client, einsatzort=_ort("Ahornweg", plz="80331"))
    _auftrag(client, einsatzort=_ort("Birkenstraße", plz="85748"))
    assert [v["strasse"] for v in _suche(client, "857")] == ["Birkenstraße"]


def test_alle_quellen_und_institutsname(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    client.post(
        "/api/organisationen",
        json={
            "typ": "bestattungsinstitut",
            "name": "Bestattungen Mustermann",
            "email": "info@mustermann.example",
            **_ort("Friedhofstraße", "5"),
        },
    )
    _auftrag(
        client,
        einsatzort=_ort("Lindenstraße"),
        meldeadresse_art="abweichend",
        meldeadresse=_ort("Meldeweg"),
    )
    client.post(
        "/api/auftraege",
        json=auftrag_eingabe(angehoerige=[{"nachname": "X", **_ort("Angehörigenallee")}]),
    )

    assert [v["strasse"] for v in _suche(client, "meldeweg")] == ["Meldeweg"]
    assert [v["strasse"] for v in _suche(client, "angehörigen")] == ["Angehörigenallee"]
    institut = _suche(client, "mustermann")  # Treffer über den Namen
    assert [(v["strasse"], v["bezeichnung"]) for v in institut] == [
        ("Friedhofstraße", "Bestattungen Mustermann")
    ]


def test_gleiche_adressen_zusammengefasst_und_haeufige_zuerst(
    client: TestClient, db: Session
) -> None:
    angemeldet_mit_praxis(client, db)
    _auftrag(client, einsatzort=_ort("Sonnenweg", "3"))
    for _ in range(3):
        _auftrag(client, einsatzort=_ort("sonnenweg", "12"))  # andere Schreibweise, gleiche Adresse
    _auftrag(client, einsatzort=_ort("Sonnenweg", "12"))

    vorschlaege = _suche(client, "sonnen")
    assert [(v["hausnummer"], v["anzahl"]) for v in vorschlaege] == [("12", 4), ("3", 1)]
    assert vorschlaege[0]["strasse"] == "Sonnenweg"  # zuletzt verwendete Schreibweise


def test_platzhalter_werden_nicht_ausgewertet(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db)
    _auftrag(client, einsatzort=_ort("Ahornweg"))
    assert _suche(client, "%") == []
    assert _suche(client, "_horn") == []


def test_nur_eigene_adressen(client: TestClient, db: Session) -> None:
    angemeldet_mit_praxis(client, db, "a@example.org")
    _auftrag(client, einsatzort=_ort("Geheimweg"))
    angemeldet_mit_praxis(client, db, "b@example.org")
    assert _suche(client, "geheim") == []
