import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.exceptions import RequestValidationError
from pydantic import EmailStr, Field
from sqlalchemy import select

from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Modell, OptionaleAdresse, OptText
from thanato.domain.anschrift import voller_name
from thanato.domain.empfaenger import InstitutRechnungen
from thanato.models import Anrede, Organisation, OrganisationTyp

router = APIRouter(prefix="/organisationen", tags=["organisationen"])


class OrganisationEingabe(OptionaleAdresse):
    typ: OrganisationTyp
    name: OptText = Field(
        default=None, max_length=200, description="Pflicht außer bei Betreuungen (dort gebildet)"
    )
    anrede: Anrede | None = Field(default=None, description="Nur bei Betreuungen")
    vorname: OptText = Field(default=None, max_length=120, description="Nur bei Betreuungen")
    nachname: OptText = Field(
        default=None,
        max_length=120,
        description="Bei Betreuungen Pflicht: Nachname der Person oder Name des Büros",
    )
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
    beauftragung_erfragen: bool = Field(
        default=False,
        description="Nur Institute: vor der Rechnung immer die Beauftragung bestätigen lassen",
    )
    auskunft_bestattungsinstitut: bool = Field(
        default=False,
        description="Nur Behörden: gibt Auskunft, welches Bestattungsinstitut beauftragt wurde",
    )
    bemerkung: OptText = None
    aktiv: bool = True


class OrganisationDaten(OrganisationEingabe):
    id: uuid.UUID
    name: str


class OrganisationKurz(Modell):
    id: uuid.UUID
    typ: OrganisationTyp
    name: str
    rechnungsmodus: InstitutRechnungen


def _pflichtfeld(feld: str) -> RequestValidationError:
    """Als Feldfehler gemeldet, damit das Formular ihn direkt am Feld anzeigt."""
    return RequestValidationError(
        [{"type": "missing", "loc": ("body", feld), "msg": "Pflichtfeld", "input": None}]
    )


def _werte(eingabe: OrganisationEingabe) -> dict[str, object]:
    """Prüft die Eingabe und liefert die zu speichernden Werte. Institute brauchen eine
    E-Mail-Adresse (Rechnungsversand); Betreuungen einen Nachnamen, aus dem der Name entsteht."""
    werte = eingabe.model_dump()
    if eingabe.typ == OrganisationTyp.BETREUUNG:
        if not eingabe.nachname:
            raise _pflichtfeld("nachname")
        werte["name"] = voller_name(eingabe.vorname or None, eingabe.nachname)
    else:
        if not eingabe.name:
            raise _pflichtfeld("name")
        werte.update(anrede=None, vorname=None, nachname=None)
    if eingabe.typ != OrganisationTyp.BESTATTUNGSINSTITUT:
        werte["beauftragung_erfragen"] = False
    if eingabe.typ != OrganisationTyp.BEHOERDE:
        werte["auskunft_bestattungsinstitut"] = False
    if eingabe.typ == OrganisationTyp.BESTATTUNGSINSTITUT and not eingabe.email:
        raise _pflichtfeld("email")
    return werte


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
    org = Organisation(**_werte(eingabe))
    db.add(org)
    db.commit()
    return OrganisationDaten.model_validate(org)


@router.put("/{oid}")
def aendern(
    oid: uuid.UUID, eingabe: OrganisationEingabe, _b: AktuellerBenutzer, db: DbSession
) -> OrganisationDaten:
    werte = _werte(eingabe)
    org = lade_organisation(db, oid)
    for feld, wert in werte.items():
        setattr(org, feld, wert)
    db.commit()
    return OrganisationDaten.model_validate(org)
