import os
from collections.abc import Iterator

os.environ.setdefault(
    "THANATO_DATABASE_URL", "postgresql://thanato:thanato@127.0.0.1:5433/thanato_test"
)
os.environ["THANATO_SESSION_COOKIE_SECURE"] = "false"
os.environ["THANATO_MAILVERSAND"] = "fake"
# Fester Testschlüssel (nur für Tests): verschlüsselte Zugangsdaten
os.environ["THANATO_GEHEIMSCHLUESSEL"] = "bmVyZ2VuZC1ub2NoLWVpbi10ZXN0c2NobHVlc3NlbCE="

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from thanato.api.deps import get_adresspruefer, get_entfernungsdienst
from thanato.db import get_engine, get_sessionmaker
from thanato.integrationen.adresspruefung import FakeAdresspruefer
from thanato.main import create_app
from thanato.models import Benutzer, Mandant
from thanato.security import hash_passwort

PASSWORT = "ein-sicheres-passwort"


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def _leere_tabellen() -> Iterator[None]:
    yield
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE mandant, benutzer, sitzung CASCADE"))


@pytest.fixture
def db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


class StubEntfernung:
    """Feste Fahrstrecke, damit Beträge in Tests vorhersagbar sind."""

    def __init__(self, km: int = 7) -> None:
        self.km = km
        self.aufrufe = 0

    def fahrstrecke_km(self, start: object, ziel: object) -> int:
        self.aufrufe += 1
        return self.km


@pytest.fixture
def entfernung() -> StubEntfernung:
    return StubEntfernung()


@pytest.fixture
def client(entfernung: StubEntfernung) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_entfernungsdienst] = lambda: entfernung
    app.dependency_overrides[get_adresspruefer] = FakeAdresspruefer
    with TestClient(app, headers={"X-Requested-With": "thanato"}) as c:
        yield c


def lege_benutzer_an(db: Session, email: str, mandant_name: str = "Praxis") -> Benutzer:
    mandant = Mandant(name=mandant_name)
    db.add(mandant)
    db.flush()
    benutzer = Benutzer(
        mandant_id=mandant.id, email=email, name=email, passwort_hash=hash_passwort(PASSWORT)
    )
    db.add(benutzer)
    db.commit()
    return benutzer


def login(client: TestClient, email: str) -> None:
    antwort = client.post("/api/auth/login", json={"email": email, "passwort": PASSWORT})
    assert antwort.status_code == 200, antwort.text


STAMMDATEN = {
    "praxisname": "Dr. med. Erika Musterfrau",
    "strasse": "Praxisweg",
    "hausnummer": "1",
    "plz": "80331",
    "ort": "München",
    "iban": "DE89 3704 0044 0532 0130 00",
}


def angemeldet_mit_praxis(client: TestClient, db: Session, email: str = "a@example.org") -> None:
    lege_benutzer_an(db, email, f"Praxis {email}")
    login(client, email)
    assert client.put("/api/stammdaten", json=STAMMDATEN).status_code == 200


def auftrag_eingabe(**abweichend: object) -> dict[str, object]:
    eingabe: dict[str, object] = {
        "datum": "2026-03-10",  # Dienstag
        "uhrzeit": "14:30",
        "verstorbene": {
            "nachname": "Beispiel",
            "vorname": "Hans",
            "geburtsdatum": "1940-05-01",
            "geschlecht": "maennlich",
        },
        "einsatzort": {
            "strasse": "Lindenstraße",
            "hausnummer": "12",
            "plz": "80333",
            "ort": "München",
        },
        "angehoerige": [
            {
                "vorname": "Anna",
                "nachname": "Beispiel",
                "verwandtschaft": "Tochter",
                "strasse": "Ahornweg",
                "hausnummer": "3",
                "plz": "80335",
                "ort": "München",
            }
        ],
        "empfaenger": {"art": "angehoeriger", "index": 0},
    }
    eingabe.update(abweichend)
    return eingabe
