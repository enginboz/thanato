"""Verwaltungsbefehle: `uv run thanato --help`."""

import json
import uuid
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select

from thanato.db import get_sessionmaker
from thanato.models import Benutzer, Mandant
from thanato.security import hash_passwort

app = typer.Typer(no_args_is_help=True, help="Thanato-Verwaltung")


@app.command("mandant-anlegen")
def mandant_anlegen(name: str) -> None:
    """Legt einen neuen Mandanten (Praxis) an und gibt seine ID aus."""
    with get_sessionmaker()() as db:
        mandant = Mandant(name=name)
        db.add(mandant)
        db.commit()
        typer.echo(mandant.id)


@app.command("benutzer-anlegen")
def benutzer_anlegen(
    mandant_id: Annotated[uuid.UUID, typer.Option("--mandant")],
    email: Annotated[str, typer.Option()],
    name: Annotated[str, typer.Option()],
    passwort: Annotated[str, typer.Option(prompt=True, hide_input=True, confirmation_prompt=True)],
) -> None:
    """Legt einen Benutzer für einen Mandanten an."""
    if len(passwort) < 12:
        raise typer.BadParameter("Das Passwort muss mindestens 12 Zeichen lang sein.")
    with get_sessionmaker()() as db:
        if db.get(Mandant, mandant_id) is None:
            raise typer.BadParameter(f"Mandant {mandant_id} existiert nicht.")
        email = email.strip().lower()
        if db.scalar(select(Benutzer).where(Benutzer.email == email)):
            raise typer.BadParameter(f"Benutzer {email} existiert bereits.")
        db.add(
            Benutzer(
                mandant_id=mandant_id, email=email, name=name, passwort_hash=hash_passwort(passwort)
            )
        )
        db.commit()
    typer.echo(f"Benutzer {email} angelegt.")


@app.command("demo-anlegen")
def demo_anlegen_befehl(
    passwort: Annotated[
        str, typer.Option(help="Passwort für demo@thanato.example")
    ] = "demo-passwort-123",
) -> None:
    """Legt die Demo-Praxis mit erfundenen Beispielaufträgen an (Entwicklung und Demo)."""
    from thanato.demo import DEMO_EMAIL, demo_anlegen

    with get_sessionmaker()() as db:
        if demo_anlegen(db, passwort) is None:
            typer.echo("Demo-Praxis existiert bereits. Neu aufsetzen: make reset")
            return
    typer.echo(f"Demo-Praxis angelegt. Login: {DEMO_EMAIL} / {passwort}")


@app.command("openapi")
def openapi_exportieren(ziel: Path) -> None:
    """Schreibt das OpenAPI-Schema (Grundlage für den generierten Frontend-Client)."""
    from thanato.main import create_app

    schema = create_app(pruefe_db_rolle=False).openapi()
    ziel.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    typer.echo(f"OpenAPI-Schema geschrieben: {ziel}")


@app.command("worker")
def worker(
    intervall: Annotated[float, typer.Option(help="Sekunden zwischen zwei Prüfungen")] = 15.0,
) -> None:
    """Startet den Versand-Worker (verschickt fällige E-Mails). Beenden mit Strg+C / SIGTERM."""
    import logging
    import signal
    import threading

    from thanato.anwendung.worker import laufen
    from thanato.db import assert_role_respects_rls, get_engine

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    assert_role_respects_rls(get_engine())
    stopp = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopp.set())
    signal.signal(signal.SIGINT, lambda *_: stopp.set())
    laufen(get_sessionmaker(), stopp, intervall)


@app.command("schluessel-erzeugen")
def schluessel_erzeugen() -> None:
    """Erzeugt einen Wert für THANATO_GEHEIMSCHLUESSEL (verschlüsselt gespeicherte Zugangsdaten)."""
    from thanato.security import neuer_geheimschluessel

    typer.echo(neuer_geheimschluessel())


@app.command("altdaten-importieren")
def altdaten_importieren(
    mandant_id: Annotated[uuid.UUID, typer.Option("--mandant", help="Leerer Ziel-Mandant")],
    pdf_basis: Annotated[
        Path, typer.Option(help="Ordner „instance“ der Altanwendung (Rechnungs-PDFs)")
    ],
    quelle: Annotated[
        str,
        typer.Option(envvar="THANATO_ALT_DATABASE_URL", help="Datenbank der Altanwendung"),
    ],
    ausfuehren: Annotated[
        bool, typer.Option("--ausfuehren", help="Wirklich speichern (sonst nur Probelauf)")
    ] = False,
) -> None:
    """Übernimmt die Daten der Altanwendung (docs/umstieg.md). Ohne --ausfuehren: Probelauf."""
    from thanato.altdaten.importieren import ImportFehler, importieren

    try:
        bericht = importieren(quelle, mandant_id, pdf_basis, ausfuehren=ausfuehren)
    except ImportFehler as e:
        typer.echo(f"Abgebrochen: {e}", err=True)
        raise typer.Exit(2) from e
    for zeile in bericht.zeilen():
        typer.echo(zeile)
    if bericht.fehler:
        raise typer.Exit(1)
