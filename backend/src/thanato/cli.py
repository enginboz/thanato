"""Verwaltungsbefehle: `uv run thanato --help`."""

import json
import uuid
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select

from thanato.db import bind_mandant, get_sessionmaker
from thanato.models import Benutzer, Mandant, Stammdaten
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
def demo_anlegen(
    passwort: Annotated[
        str, typer.Option(help="Passwort für demo@thanato.example")
    ] = "demo-passwort-123",
) -> None:
    """Legt einen Demo-Mandanten mit erfundenen Daten an (für lokale Entwicklung und Demo)."""
    with get_sessionmaker()() as db:
        if db.scalar(select(Benutzer).where(Benutzer.email == "demo@thanato.example")):
            typer.echo("Demo-Mandant existiert bereits.")
            return
        mandant = Mandant(name="Demo-Praxis")
        db.add(mandant)
        db.flush()
        db.add(
            Benutzer(
                mandant_id=mandant.id,
                email="demo@thanato.example",
                name="Dr. Demo",
                passwort_hash=hash_passwort(passwort),
            )
        )
        bind_mandant(db, mandant.id)
        db.add(
            Stammdaten(
                mandant_id=mandant.id,
                praxisname="Dr. med. Erika Musterfrau",
                berufsbezeichnung="Ärztin für Allgemeinmedizin",
                strasse="Musterstraße",
                hausnummer="1",
                plz="80331",
                ort="München",
                email="praxis@thanato.example",
                iban="DE89370400440532013000",
            )
        )
        db.commit()
    typer.echo(f"Demo-Mandant angelegt. Login: demo@thanato.example / {passwort}")


@app.command("openapi")
def openapi_exportieren(ziel: Path) -> None:
    """Schreibt das OpenAPI-Schema (Grundlage für den generierten Frontend-Client)."""
    from thanato.main import create_app

    schema = create_app(pruefe_db_rolle=False).openapi()
    ziel.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    typer.echo(f"OpenAPI-Schema geschrieben: {ziel}")
