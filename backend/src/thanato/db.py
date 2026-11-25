"""Datenbankanbindung und Mandantenkontext.

Mandantentrennung passiert in der Datenbank per Row-Level-Security (siehe ADR 0002).
Die Anwendung setzt pro Transaktion `app.mandant_id`; Policies filtern darauf.
"""

import uuid
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, Session, SessionTransaction, sessionmaker

from thanato.config import get_settings

_MANDANT_KEY = "mandant_id"


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    url = str(get_settings().database_url).replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def _set_mandant_setting(connection: Connection, mandant_id: uuid.UUID) -> None:
    # is_local=true: gilt nur für die laufende Transaktion, kann also nicht über den
    # Connection-Pool in eine fremde Anfrage durchsickern.
    connection.execute(
        text("SELECT set_config('app.mandant_id', :m, true)"), {"m": str(mandant_id)}
    )


@event.listens_for(Session, "after_begin")
def _mandant_in_neue_transaktion(
    session: Session, _transaction: SessionTransaction, connection: Connection
) -> None:
    mandant_id = session.info.get(_MANDANT_KEY)
    if mandant_id is not None:
        _set_mandant_setting(connection, mandant_id)


def bind_mandant(session: Session, mandant_id: uuid.UUID) -> None:
    """Bindet die Session an einen Mandanten – für die laufende und alle folgenden Transaktionen."""
    session.info[_MANDANT_KEY] = mandant_id
    _set_mandant_setting(session.connection(), mandant_id)


def get_session() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


def assert_role_respects_rls(engine: Engine) -> None:
    """Superuser und Rollen mit BYPASSRLS würden die Mandantentrennung aushebeln."""
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    if row.rolsuper or row.rolbypassrls:
        raise RuntimeError(
            "Die Datenbankrolle umgeht Row-Level-Security (SUPERUSER oder BYPASSRLS). "
            "Bitte eine eingeschränkte Rolle verwenden (docs/entwicklung.md, Abschnitt Datenbank)."
        )
