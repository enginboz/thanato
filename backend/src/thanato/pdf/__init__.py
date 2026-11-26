"""Rechnungs-PDF mit Typst. Die Vorlage bekommt fertig formatierte Daten als JSON – dadurch gibt es
keine Template-Injection und keine Formatierungslogik in der Vorlage."""

import json
from datetime import date
from importlib.resources import files
from typing import Any

import typst

from thanato.domain.geld import formatiere_euro
from thanato.models import Rechnung, RechnungStatus

_VORLAGE = files("thanato.pdf") / "rechnung.typ"


def _datum(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.%Y")


def rechnungsdaten(rechnung: Rechnung) -> dict[str, Any]:
    leistung = rechnung.leistung
    return {
        "nummer": rechnung.nummer,
        "rechnungsdatum": rechnung.rechnungsdatum.strftime("%d.%m.%Y"),
        "leistungsdatum": _datum(leistung["datum"]),
        "verstorbene_bezeichnung": leistung["verstorbene_bezeichnung"],
        "verstorbene": f"{leistung['verstorbene_name']} "
        f"(* {_datum(leistung['verstorbene_geburtsdatum'])})",
        "empfaenger": rechnung.empfaenger_zeilen,
        "praxis": {k: v or "" for k, v in rechnung.praxis.items()},
        "positionen": [
            {"kurz": p.kurz, "beschreibung": p.beschreibung, "betrag": formatiere_euro(p.betrag)}
            for p in rechnung.positionen
        ],
        "summe": formatiere_euro(rechnung.summe),
        "storniert": rechnung.status == RechnungStatus.STORNIERT,
    }


def rechnung_pdf(rechnung: Rechnung) -> bytes:
    daten = json.dumps(rechnungsdaten(rechnung), ensure_ascii=False)
    ergebnis = typst.compile(
        str(_VORLAGE),
        sys_inputs={"daten": daten},
        ignore_system_fonts=True,  # gleiche Ausgabe lokal und im Container
        pdf_standards=["a-2b"],  # archivtauglich
    )
    if not isinstance(ergebnis, bytes):
        raise TypeError("Typst hat kein PDF geliefert")
    return ergebnis
