import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import delete, select

from thanato.api.deps import SESSION_COOKIE, AktuellerBenutzer, DbSession
from thanato.config import get_settings
from thanato.models import Benutzer, Sitzung
from thanato.security import neues_sitzungstoken, pruefe_passwort, token_hash

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginAnfrage(BaseModel):
    email: EmailStr
    passwort: str


class MandantInfo(BaseModel):
    id: uuid.UUID
    name: str


class Ich(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    mandant: MandantInfo


def _ich(b: Benutzer) -> Ich:
    return Ich(
        id=b.id,
        email=b.email,
        name=b.name,
        mandant=MandantInfo(id=b.mandant.id, name=b.mandant.name),
    )


@router.post("/login")
def login(daten: LoginAnfrage, db: DbSession, response: Response) -> Ich:
    benutzer = db.scalar(select(Benutzer).where(Benutzer.email == daten.email.lower()))
    if not pruefe_passwort(benutzer.passwort_hash if benutzer else None, daten.passwort) or (
        benutzer is None or not benutzer.aktiv
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-Mail oder Passwort falsch")

    settings = get_settings()
    token = neues_sitzungstoken()
    laufzeit = timedelta(hours=settings.session_lifetime_hours)
    db.add(
        Sitzung(
            token_hash=token_hash(token),
            benutzer_id=benutzer.id,
            laeuft_ab_am=datetime.now(UTC) + laufzeit,
        )
    )
    db.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(laufzeit.total_seconds()),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )
    return _ich(benutzer)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    db: DbSession,
    response: Response,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> None:
    if token:
        db.execute(delete(Sitzung).where(Sitzung.token_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/ich")
def ich(benutzer: AktuellerBenutzer) -> Ich:
    return _ich(benutzer)
