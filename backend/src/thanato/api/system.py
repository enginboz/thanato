from importlib.metadata import version

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from thanato.api.deps import DbSession
from thanato.config import get_settings

router = APIRouter(tags=["system"])


class Gesundheit(BaseModel):
    status: str
    datenbank: bool


class Info(BaseModel):
    version: str
    lizenz: str
    quellcode_url: str


@router.get("/health")
def health(db: DbSession) -> Gesundheit:
    db.execute(text("SELECT 1"))
    return Gesundheit(status="ok", datenbank=True)


@router.get("/info")
def info() -> Info:
    """Version, Lizenz und Quellcode – ohne Anmeldung (AGPL § 13)."""
    return Info(
        version=version("thanato"),
        lizenz="AGPL-3.0-or-later",
        quellcode_url=get_settings().quellcode_url,
    )
