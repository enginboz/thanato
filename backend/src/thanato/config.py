"""Zentrale, beim Start validierte Konfiguration.

Hier steht nur Infrastruktur. Fachliche Stammdaten (Praxisname, IBAN, …) liegen pro
Mandant in der Datenbank, nicht in Umgebungsvariablen.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="THANATO_", env_file=".env", extra="ignore")

    database_url: PostgresDsn
    session_cookie_secure: bool = True
    session_lifetime_hours: int = 24 * 7
    static_dir: Path | None = None
    """Verzeichnis mit dem gebauten Frontend. Ist es gesetzt, liefert die API es mit aus."""


@lru_cache
def get_settings() -> Settings:
    return Settings()  # Werte kommen aus der Umgebung bzw. .env
