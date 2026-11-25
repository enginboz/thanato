import os
from collections.abc import Iterator

os.environ.setdefault(
    "THANATO_DATABASE_URL", "postgresql://thanato:thanato@127.0.0.1:5433/thanato_test"
)
os.environ["THANATO_SESSION_COOKIE_SECURE"] = "false"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from thanato.db import get_engine, get_sessionmaker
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
        conn.execute(text("TRUNCATE mandant, benutzer, sitzung, stammdaten CASCADE"))


@pytest.fixture
def db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(), headers={"X-Requested-With": "thanato"}) as c:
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
