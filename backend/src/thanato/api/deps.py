from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from thanato.anwendung.buchungen import BuchhaltungFuer, buchhaltung_fuer
from thanato.db import bind_mandant, get_session
from thanato.integrationen.adresspruefung import Adresspruefer
from thanato.integrationen.entfernung import Entfernungsdienst
from thanato.integrationen.geodienste import geodienste
from thanato.models import Benutzer, Sitzung
from thanato.security import token_hash

SESSION_COOKIE = "thanato_sitzung"

DbSession = Annotated[Session, Depends(get_session)]


def aktueller_benutzer(
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Benutzer:
    """Löst die Sitzung auf und bindet die DB-Session an den Mandanten des Benutzers."""
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nicht angemeldet")
    sitzung = db.get(Sitzung, token_hash(token))
    if sitzung is None or sitzung.laeuft_ab_am <= datetime.now(UTC) or not sitzung.benutzer.aktiv:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sitzung abgelaufen")
    bind_mandant(db, sitzung.benutzer.mandant_id)
    return sitzung.benutzer


AktuellerBenutzer = Annotated[Benutzer, Depends(aktueller_benutzer)]


def get_entfernungsdienst() -> Entfernungsdienst | None:
    return geodienste().entfernung


def get_adresspruefer() -> Adresspruefer | None:
    return geodienste().adresspruefung


Entfernung = Annotated[Entfernungsdienst | None, Depends(get_entfernungsdienst)]
Pruefer = Annotated[Adresspruefer | None, Depends(get_adresspruefer)]


def get_buchhaltung_fuer() -> BuchhaltungFuer:
    """Wie die Buchhaltung einer Praxis angesprochen wird – in Tests durch einen Fake ersetzt."""
    return buchhaltung_fuer


BuchhaltungFuerDep = Annotated[BuchhaltungFuer, Depends(get_buchhaltung_fuer)]
