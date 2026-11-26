"""Rechnungs-PDF mit Typst. Die Vorlage bekommt fertig formatierte Daten als JSON – dadurch gibt es
keine Template-Injection und keine Formatierungslogik in der Vorlage."""

import json
from datetime import date
from importlib.resources import files
from typing import Any

import segno
import typst

from thanato.domain.geld import formatiere_euro
from thanato.domain.girocode import girocode_inhalt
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
        "praxis": {
            **{k: v or "" for k, v in rechnung.praxis.items()},
            # Ältere Schnappschüsse kennen den Kontoinhaber noch nicht: dann der Praxisname
            "kontoinhaber": rechnung.praxis.get("kontoinhaber") or rechnung.praxis["praxisname"],
        },
        "positionen": [
            {"kurz": p.kurz, "beschreibung": p.beschreibung, "betrag": formatiere_euro(p.betrag)}
            for p in rechnung.positionen
        ],
        "summe": formatiere_euro(rechnung.summe),
        "storniert": rechnung.status == RechnungStatus.STORNIERT,
    }


def girocode(rechnung: Rechnung) -> str | None:
    """Inhalt des GiroCodes – nur für offene und bezahlte Rechnungen, nicht für stornierte."""
    if rechnung.status == RechnungStatus.STORNIERT:
        return None
    praxis = rechnung.praxis
    return girocode_inhalt(
        # Ältere Schnappschüsse kennen den Kontoinhaber noch nicht: dann der Praxisname
        name=praxis.get("kontoinhaber") or praxis["praxisname"],
        iban=praxis["iban"],
        bic=praxis.get("bic"),
        betrag=rechnung.summe,
        verwendungszweck=f"Rechnung {rechnung.nummer}",
    )


def _qr_svg(inhalt: str) -> str:
    # Fehlerkorrektur „M“ schreibt der EPC-Standard vor; boost_error=False hält sie dort fest.
    qr = segno.make_qr(inhalt, error="m", boost_error=False, encoding="utf-8")
    return str(qr.svg_inline(scale=1, border=0, dark="#000"))


def rechnung_pdf(rechnung: Rechnung) -> bytes:
    daten = json.dumps(rechnungsdaten(rechnung), ensure_ascii=False)
    eingaben = {"daten": daten}
    if (inhalt := girocode(rechnung)) is not None:
        eingaben["girocode"] = _qr_svg(inhalt)
    ergebnis = typst.compile(
        str(_VORLAGE),
        sys_inputs=eingaben,
        ignore_system_fonts=True,  # gleiche Ausgabe lokal und im Container
        pdf_standards=["a-2b"],  # archivtauglich
    )
    if not isinstance(ergebnis, bytes):
        raise TypeError("Typst hat kein PDF geliefert")
    return ergebnis
