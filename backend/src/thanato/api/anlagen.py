import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Body, HTTPException, Query, Response, status

from thanato.anwendung.auftraege import protokolliere
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell
from thanato.domain.anlage import MEDIENTYP, art_erkennen, dateiname, pruefe_groesse
from thanato.domain.fehler import FachlicherFehler
from thanato.models import Anlage, Auftrag

router = APIRouter(tags=["anlagen"])


class AnlageDaten(Modell):
    id: uuid.UUID
    dateiname: str
    beschreibung: str | None
    art: str
    groesse: int
    erstellt_am: datetime
    benutzer: str | None

    @classmethod
    def aus(cls, a: Anlage) -> "AnlageDaten":
        return cls(
            id=a.id,
            dateiname=a.dateiname,
            beschreibung=a.beschreibung,
            art=a.art,
            groesse=a.groesse,
            erstellt_am=a.erstellt_am,
            benutzer=a.benutzer.name if a.benutzer else None,
        )


def _lade(db: DbSession, anlage_id: uuid.UUID) -> Anlage:
    anlage = db.get(Anlage, anlage_id)  # RLS: fremde Anlagen gibt es schlicht nicht
    if anlage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Anlage nicht gefunden")
    return anlage


@router.post(
    "/auftraege/{aid}/anlagen",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": Meldung}},
    openapi_extra={
        "requestBody": {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
def hochladen(
    aid: uuid.UUID,
    benutzer: AktuellerBenutzer,
    db: DbSession,
    name: Annotated[str, Query(alias="dateiname", max_length=1000)],
    beschreibung: Annotated[str | None, Query(max_length=255)] = None,
    inhalt: Annotated[bytes, Body(media_type="application/octet-stream")] = b"",
) -> AnlageDaten:
    """Datei als Rohdaten im Body; Name und Beschreibung als Parameter."""
    auftrag = db.get(Auftrag, aid)
    if auftrag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Auftrag nicht gefunden")
    try:
        pruefe_groesse(len(inhalt))
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    anlage = Anlage(
        dateiname=dateiname(name),
        beschreibung=(beschreibung or "").strip() or None,
        art=art_erkennen(inhalt),
        groesse=len(inhalt),
        inhalt=inhalt,
        benutzer_id=benutzer.id,
    )
    auftrag.anlagen.append(anlage)
    protokolliere(auftrag, benutzer, f"Anlage hinzugefügt: {anlage.dateiname}")
    db.commit()
    return AnlageDaten.aus(anlage)


@router.get(
    "/anlagen/{anlage_id}",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def abrufen(anlage_id: uuid.UUID, _b: AktuellerBenutzer, db: DbSession) -> Response:
    """PDF und Bilder (am Inhalt erkannt) im Browser, alles andere nur zum Herunterladen."""
    anlage = _lade(db, anlage_id)
    medientyp = MEDIENTYP.get(anlage.art)
    ascii_name = anlage.dateiname.encode("ascii", "replace").decode().replace('"', "'")
    art = "inline" if medientyp else "attachment"
    utf8_name = quote(anlage.dateiname)
    kopf = {
        "Content-Disposition": f"{art}; filename=\"{ascii_name}\"; filename*=UTF-8''{utf8_name}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    if medientyp and medientyp.startswith("image/"):
        kopf["Content-Security-Policy"] = "default-src 'none'; img-src 'self'"
    return Response(anlage.inhalt, media_type=medientyp or "application/octet-stream", headers=kopf)


@router.delete("/anlagen/{anlage_id}")
def loeschen(anlage_id: uuid.UUID, benutzer: AktuellerBenutzer, db: DbSession) -> Meldung:
    anlage = _lade(db, anlage_id)
    auftrag = db.get(Auftrag, anlage.auftrag_id)
    name = anlage.dateiname
    db.delete(anlage)
    if auftrag is not None:
        protokolliere(auftrag, benutzer, f"Anlage gelöscht: {name}")
    db.commit()
    return Meldung(detail=f"„{name}“ gelöscht.")
