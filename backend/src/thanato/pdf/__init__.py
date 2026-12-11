"""Rechnungs-PDF mit Typst. Die Vorlage bekommt fertig formatierte Daten als JSON – dadurch gibt es
keine Template-Injection und keine Formatierungslogik in der Vorlage."""

import json
from collections.abc import Sequence
from datetime import date
from importlib.resources import files
from io import BytesIO
from typing import Any

import segno
import typst
from pypdf import PdfWriter

from thanato.domain.geld import formatiere_euro
from thanato.domain.girocode import girocode_inhalt
from thanato.models import Rechnung, RechnungStatus

_VORLAGE = files("thanato.pdf") / "rechnung.typ"
_ANSCHREIBEN = files("thanato.pdf") / "anschreiben.typ"


def _datum(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.%Y")


def _praxis(rechnung: Rechnung) -> dict[str, str]:
    return {
        **{k: v or "" for k, v in rechnung.praxis.items()},
        # Ältere Schnappschüsse kennen den Kontoinhaber noch nicht: dann der Praxisname
        "kontoinhaber": rechnung.praxis.get("kontoinhaber") or rechnung.praxis["praxisname"],
    }


def rechnungsdaten(rechnung: Rechnung, *, entwurf: bool = False) -> dict[str, Any]:
    leistung = rechnung.leistung
    return {
        "nummer": rechnung.nummer,
        "rechnungsdatum": rechnung.rechnungsdatum.strftime("%d.%m.%Y"),
        "leistungsdatum": _datum(leistung["datum"]),
        "verstorbene_bezeichnung": leistung["verstorbene_bezeichnung"],
        "verstorbene": f"{leistung['verstorbene_name']} "
        f"(* {_datum(leistung['verstorbene_geburtsdatum'])})",
        "empfaenger": rechnung.empfaenger_zeilen,
        "praxis": _praxis(rechnung),
        "positionen": [
            {"kurz": p.kurz, "beschreibung": p.beschreibung, "betrag": formatiere_euro(p.betrag)}
            for p in rechnung.positionen
        ],
        "summe": formatiere_euro(rechnung.summe),
        "storniert": rechnung.status == RechnungStatus.STORNIERT,
        "entwurf": entwurf,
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


def _kompilieren(vorlage: Any, eingaben: dict[str, str]) -> bytes:
    ergebnis = typst.compile(
        str(vorlage),
        sys_inputs=eingaben,
        ignore_system_fonts=True,  # gleiche Ausgabe lokal und im Container
        pdf_standards=["a-2b"],  # archivtauglich
    )
    if not isinstance(ergebnis, bytes):
        raise TypeError("Typst hat kein PDF geliefert")
    return ergebnis


def rechnung_pdf(rechnung: Rechnung, *, entwurf: bool = False) -> bytes:
    """Rechnungs-PDF. Entwürfe (Vorschau vor der Freigabe) tragen ein Wasserzeichen und keinen
    GiroCode – ein Entwurf soll nicht versehentlich bezahlt werden."""
    eingaben = {"daten": json.dumps(rechnungsdaten(rechnung, entwurf=entwurf), ensure_ascii=False)}
    if not entwurf and (inhalt := girocode(rechnung)) is not None:
        eingaben["girocode"] = _qr_svg(inhalt)
    return _kompilieren(_VORLAGE, eingaben)


def rechnung_dokument(rechnung: Rechnung) -> bytes:
    """Die Rechnung, wie sie angezeigt und Mahnschreiben beigelegt wird: neu erzeugt aus den
    gespeicherten Daten – bei übernommenen Rechnungen das Original aus der Altanwendung."""
    if rechnung.uebernommen:
        if rechnung.pdf_archiv is None:  # pragma: no cover – der Import legt es immer ab
            raise ValueError(f"Rechnung {rechnung.nummer}: Original-PDF fehlt")
        return rechnung.pdf_archiv
    return rechnung_pdf(rechnung)


def anschreiben_pdf(
    rechnung: Rechnung,
    text: str,
    *,
    entwurf: bool = False,
    titel: str | None = None,
    datum: date | None = None,
    empfaenger: list[str] | None = None,
    mit_girocode: bool = False,
    betreff: str | None = None,
) -> bytes:
    """Anschreiben für den Postversand – Begleitschreiben zur Rechnung oder Mahnschreiben.
    Absätze sind durch Leerzeilen getrennt. `mit_girocode`: GiroCode im Schreiben selbst, wenn die
    beigelegte Rechnung keinen (aktuellen) hat. `betreff`: fett über dem Text (z. B. an
    Gerichte)."""
    daten = {
        "titel": titel or betreff or f"Begleitschreiben zur Rechnung {rechnung.nummer}",
        "betreff": betreff,
        "datum": (datum or rechnung.rechnungsdatum).strftime("%d.%m.%Y"),
        "praxis": _praxis(rechnung),
        "empfaenger": empfaenger or rechnung.empfaenger_zeilen,
        "absaetze": [absatz.split("\n") for absatz in text.split("\n\n")],
        "entwurf": entwurf,
    }
    eingaben = {"daten": json.dumps(daten, ensure_ascii=False)}
    if mit_girocode and not entwurf and (inhalt := girocode(rechnung)) is not None:
        eingaben["girocode"] = _qr_svg(inhalt)
    return _kompilieren(_ANSCHREIBEN, eingaben)


def zusammenfuegen(pdfs: Sequence[bytes]) -> bytes:
    schreiber = PdfWriter()
    for pdf in pdfs:
        schreiber.append(BytesIO(pdf))
    ausgabe = BytesIO()
    schreiber.write(ausgabe)
    return ausgabe.getvalue()


def brief_pdf(
    rechnung: Rechnung, text: str, *, betreff: str | None = None, entwurf: bool = False
) -> bytes:
    """Postsendung: Begleitschreiben (Anschrift im Fenster) und dahinter die Rechnung."""
    return zusammenfuegen(
        [
            anschreiben_pdf(rechnung, text, entwurf=entwurf, betreff=betreff),
            rechnung_pdf(rechnung, entwurf=entwurf),
        ]
    )


def mahnbrief_pdf(
    rechnung: Rechnung,
    text: str,
    *,
    titel: str,
    datum: date,
    empfaenger: list[str],
    entwurf: bool = False,
) -> bytes:
    """Mahnschreiben: Schreiben und dahinter die Rechnung (mit GiroCode) als Kopie. Bei übernommenen
    Rechnungen liegt das Original bei; der GiroCode mit der aktuellen Bankverbindung steht dann im
    Schreiben – auf dem Original kann noch ein altes Konto stehen."""
    return zusammenfuegen(
        [
            anschreiben_pdf(
                rechnung,
                text,
                entwurf=entwurf,
                titel=titel,
                datum=datum,
                empfaenger=empfaenger,
                mit_girocode=rechnung.uebernommen,
            ),
            rechnung_dokument(rechnung),
        ]
    )
