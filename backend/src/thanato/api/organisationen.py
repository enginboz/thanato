import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError
from pydantic import EmailStr, Field
from sqlalchemy import select

from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Modell, OptionaleAdresse, OptText, Text
from thanato.domain.empfaenger import InstitutRechnungen
from thanato.models import Organisation, OrganisationTyp

router = APIRouter(prefix="/organisationen", tags=["organisationen"])


class OrganisationEingabe(OptionaleAdresse):
    typ: OrganisationTyp
    name: Text = Field(max_length=200)
    email: EmailStr | None = None
    telefon: OptText = Field(default=None, max_length=50)
    rechnungsmodus: InstitutRechnungen = Field(
        default=InstitutRechnungen.DIREKT, description="Nur für Bestattungsinstitute relevant"
    )
    vermerk: OptText = Field(
        default=None,
        max_length=100,
        description="Vermerk über der Anschrift bei `weiterleitung`; leer = Standardvermerk",
    )
    bemerkung: OptText = None
    aktiv: bool = True


class OrganisationDaten(OrganisationEingabe):
    id: uuid.UUID


class OrganisationKurz(Modell):
    id: uuid.UUID
    typ: OrganisationTyp
    name: str
    rechnungsmodus: InstitutRechnungen


def _pruefe(eingabe: OrganisationEingabe) -> None:
    """Institute brauchen eine E-Mail-Adresse (Rechnungsversand). Als Feldfehler gemeldet, damit
    das Formular ihn direkt am Feld anzeigt."""
    if eingabe.typ == OrganisationTyp.BESTATTUNGSINSTITUT and not eingabe.email:
        raise RequestValidationError(
            [{"type": "missing", "loc": ("body", "email"), "msg": "Pflichtfeld", "input": None}]
        )


def lade_organisation(db: DbSession, oid: uuid.UUID) -> Organisation:
    # RLS: Organisationen fremder Mandanten sind schlicht nicht vorhanden.
    org = db.get(Organisation, oid)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation nicht gefunden")
    return org


@router.get("")
def liste(
    _b: AktuellerBenutzer, db: DbSession, typ: OrganisationTyp | None = None, alle: bool = False
) -> list[OrganisationDaten]:
    abfrage = select(Organisation).order_by(Organisation.name)
    if typ:
        abfrage = abfrage.where(Organisation.typ == typ)
    if not alle:
        abfrage = abfrage.where(Organisation.aktiv)
    return [OrganisationDaten.model_validate(o) for o in db.scalars(abfrage)]


@router.post("", status_code=status.HTTP_201_CREATED)
def anlegen(
    eingabe: OrganisationEingabe, _b: AktuellerBenutzer, db: DbSession
) -> OrganisationDaten:
    _pruefe(eingabe)
    org = Organisation(**eingabe.model_dump())
    db.add(org)
    db.commit()
    return OrganisationDaten.model_validate(org)


@router.put("/{oid}")
def aendern(
    oid: uuid.UUID, eingabe: OrganisationEingabe, _b: AktuellerBenutzer, db: DbSession
) -> OrganisationDaten:
    _pruefe(eingabe)
    org = lade_organisation(db, oid)
    for feld, wert in eingabe.model_dump().items():
        setattr(org, feld, wert)
    db.commit()
    return OrganisationDaten.model_validate(org)
