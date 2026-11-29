from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from thanato.api import (
    adressen,
    anfragen,
    anlagen,
    auftraege,
    auth,
    einstellungen,
    offene_posten,
    organisationen,
    rechnungen,
    stammdaten,
    system,
    uebersicht,
    versand,
    zahlungen,
)
from thanato.config import get_settings
from thanato.db import assert_role_respects_rls, get_engine

CSRF_HEADER = "X-Requested-With"
_UNSICHERE_METHODEN = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    assert_role_respects_rls(get_engine())
    yield


def create_app(*, pruefe_db_rolle: bool = True) -> FastAPI:
    app = FastAPI(
        title="Thanato",
        version="0.1.0",
        lifespan=_lifespan if pruefe_db_rolle else None,
    )

    @app.middleware("http")
    async def csrf_schutz(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Ein eigener Header erzwingt bei Cross-Origin-Anfragen einen CORS-Preflight, den wir
        # nicht erlauben. Zusammen mit SameSite=Lax genügt das als CSRF-Schutz (ADR 0003).
        if (
            request.method in _UNSICHERE_METHODEN
            and request.url.path.startswith("/api/")
            and request.headers.get(CSRF_HEADER) != "thanato"
        ):
            return JSONResponse({"detail": "CSRF-Header fehlt"}, status_code=403)
        return await call_next(request)

    api = APIRouter(prefix="/api")
    api.include_router(system.router)
    api.include_router(auth.router)
    api.include_router(stammdaten.router)
    api.include_router(organisationen.router)
    api.include_router(auftraege.router)
    api.include_router(rechnungen.router)
    api.include_router(adressen.router)
    api.include_router(versand.router)
    api.include_router(einstellungen.router)
    api.include_router(offene_posten.router)
    api.include_router(zahlungen.router)
    api.include_router(anfragen.router)
    api.include_router(uebersicht.router)
    api.include_router(anlagen.router)
    app.include_router(api)

    static_dir = get_settings().static_dir
    if static_dir is not None:
        _frontend_ausliefern(app, static_dir)

    return app


def _frontend_ausliefern(app: FastAPI, static_dir: Path) -> None:
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")
    index = static_dir / "index.html"
    wurzel = static_dir.resolve()

    @app.get("/{pfad:path}", include_in_schema=False)
    def spa(pfad: str) -> Response:
        if pfad.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        datei = (static_dir / pfad).resolve()
        if pfad and datei.is_file() and datei.is_relative_to(wurzel):
            return FileResponse(datei)
        return FileResponse(index)  # Client-seitiges Routing übernimmt React
