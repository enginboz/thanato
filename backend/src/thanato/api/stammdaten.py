from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from thanato.anwendung.anfragen import alle_planen
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.domain.feiertage import BUNDESLAENDER
from thanato.domain.iban import ist_gueltige_iban, normalisiere_iban
from thanato.models import Stammdaten

router = APIRouter(prefix="/stammdaten", tags=["stammdaten"])


class StammdatenDaten(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    praxisname: str = Field(min_length=1, max_length=200)
    berufsbezeichnung: str | None = Field(default=None, max_length=200)
    zusatz: str | None = Field(default=None, max_length=200)
    strasse: str = Field(min_length=1, max_length=120)
    hausnummer: str = Field(min_length=1, max_length=20)
    plz: str = Field(pattern=r"^\d{5}$")
    ort: str = Field(min_length=1, max_length=120)
    telefon: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    iban: str
    kontoinhaber: str | None = Field(
        default=None,
        max_length=70,
        description="Nur angeben, wenn das Konto nicht auf den Praxisnamen läuft",
    )
    bic: str | None = Field(default=None, pattern=r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$")
    steuernummer: str | None = Field(default=None, max_length=30)
    bundesland: str = Field(default="BY", description="Für Feiertage (Zuschlag H)")
    versand_wartezeit_werktage: int = Field(
        default=2,
        ge=0,
        le=10,
        description="Versand frühestens so viele Werktage nach der Leichenschau",
    )
    erinnerung_nach_tagen: int = Field(
        default=10,
        ge=0,
        le=90,
        description="Zahlungserinnerung frühestens so viele Tage nach Ablauf des Zahlungsziels",
    )
    mahnfrist_tage: int = Field(
        default=14,
        ge=7,
        le=60,
        description="Neue Zahlungsfrist in Zahlungserinnerung und Mahnung (ab Zugang)",
    )
    anfrage_wartezeit_werktage: int = Field(
        default=2,
        ge=0,
        le=20,
        description="Anfrage zur Beauftragung frühestens so viele Werktage nach der Leichenschau",
    )
    anfrage_frist_tage: int = Field(
        default=7, ge=1, le=60, description="So lange auf die Antwort des Instituts warten"
    )
    anfragen_automatisch: bool = Field(
        default=True, description="Anfragen zur Beauftragung von selbst senden (Werktag, 9 Uhr)"
    )
    nachfassen_nach_tagen: int = Field(
        default=14,
        ge=0,
        le=90,
        description="Institute und Behörden: nach so vielen Tagen Verzug nachfassen",
    )

    @field_validator("bundesland")
    @classmethod
    def _bundesland_pruefen(cls, wert: str) -> str:
        if wert not in BUNDESLAENDER:
            raise ValueError("Unbekanntes Bundesland")
        return wert

    @field_validator("iban")
    @classmethod
    def _iban_pruefen(cls, wert: str) -> str:
        if not ist_gueltige_iban(wert):
            raise ValueError("Ungültige IBAN (Prüfziffer stimmt nicht)")
        return normalisiere_iban(wert)


@router.get("")
def lesen(benutzer: AktuellerBenutzer, db: DbSession) -> StammdatenDaten | None:
    daten = db.get(Stammdaten, benutzer.mandant_id)
    return StammdatenDaten.model_validate(daten) if daten else None


@router.put("")
def speichern(
    eingabe: StammdatenDaten, benutzer: AktuellerBenutzer, db: DbSession
) -> StammdatenDaten:
    daten = db.get(Stammdaten, benutzer.mandant_id) or Stammdaten(mandant_id=benutzer.mandant_id)
    for feld, wert in eingabe.model_dump().items():
        setattr(daten, feld, wert)
    db.add(daten)
    alle_planen(db, daten, datetime.now(UTC))  # Wartezeit oder Automatik kann sich geändert haben
    db.commit()
    return StammdatenDaten.model_validate(daten)
