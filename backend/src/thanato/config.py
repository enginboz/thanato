"""Zentrale, beim Start validierte Konfiguration.

Hier steht nur Infrastruktur. Fachliche Stammdaten (Praxisname, IBAN, …) liegen pro
Mandant in der Datenbank, nicht in Umgebungsvariablen.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="THANATO_", env_file=".env", extra="ignore")

    database_url: PostgresDsn
    session_cookie_secure: bool = True
    session_lifetime_hours: int = 24 * 7
    static_dir: Path | None = None
    """Verzeichnis mit dem gebauten Frontend. Ist es gesetzt, liefert die API es mit aus."""

    entfernung: Literal["aus", "ors", "fake"] = "aus"
    """Entfernungsberechnung: `ors` (Nominatim + openrouteservice), `fake` (nur Demo/Tests),
    `aus` (Kilometer werden manuell eingetragen)."""
    ors_api_key: SecretStr | None = None
    nominatim_url: str = "https://nominatim.openstreetmap.org/search"
    nominatim_user_agent: str | None = None
    """Pflicht laut Nominatim-Nutzungsrichtlinie: Anwendungsname und Kontaktadresse."""

    mailversand: Literal["fake", "smtp"] = "fake"
    """`fake` verschickt nichts (Entwicklung, Tests, Demo). Echte E-Mails nur mit `smtp` – dann
    gelten die SMTP-Einstellungen der jeweiligen Praxis."""
    geheimschluessel: SecretStr | None = None
    """Fernet-Schlüssel für Zugangsdaten in der Datenbank (SMTP-Passwort).
    Erzeugen mit `thanato schluessel-erzeugen`."""

    quellcode_url: str = "https://github.com/enginboz/thanato"
    """Wo der Quellcode dieser Instanz liegt – in der App verlinkt (AGPL § 13). Wer Thanato
    verändert und anderen über das Netz anbietet, trägt hier seine eigene Fassung ein."""

    adresspruefung: Literal["aus", "nominatim", "fake"] | None = None
    """Adressprüfung beim Ausfüllen. Ohne Angabe folgt sie `entfernung`
    (`ors` → `nominatim`, `fake` → `fake`, `aus` → `aus`)."""

    @property
    def adresspruefung_wirksam(self) -> Literal["aus", "nominatim", "fake"]:
        if self.adresspruefung is not None:
            return self.adresspruefung
        return {"ors": "nominatim", "fake": "fake", "aus": "aus"}[self.entfernung]  # type: ignore[return-value]

    @model_validator(mode="after")
    def _geodienste_vollstaendig(self) -> Self:
        if self.entfernung == "ors" and not (self.ors_api_key and self.nominatim_user_agent):
            raise ValueError(
                "THANATO_ENTFERNUNG=ors braucht THANATO_ORS_API_KEY "
                "und THANATO_NOMINATIM_USER_AGENT"
            )
        if self.mailversand == "smtp" and not self.geheimschluessel:
            raise ValueError("THANATO_MAILVERSAND=smtp braucht THANATO_GEHEIMSCHLUESSEL")
        if self.adresspruefung_wirksam == "nominatim" and not self.nominatim_user_agent:
            raise ValueError(
                "Die Adressprüfung über Nominatim braucht THANATO_NOMINATIM_USER_AGENT"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # Werte kommen aus der Umgebung bzw. .env
