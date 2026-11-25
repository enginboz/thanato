from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from thanato.api.deps import DbSession

router = APIRouter(tags=["system"])


class Gesundheit(BaseModel):
    status: str
    datenbank: bool


@router.get("/health")
def health(db: DbSession) -> Gesundheit:
    db.execute(text("SELECT 1"))
    return Gesundheit(status="ok", datenbank=True)
