"""Lage des Anschriftfelds im Rechnungs-PDF (Fensterumschlag).

Die Sollwerte stammen aus einer Messung der bisherigen Rechnungen der Altanwendung, die in
Fensterumschlägen verschickt werden. Angegeben sind die Grundlinien in cm ab Seitenoberkante.
"""

from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any

import pytest
from pypdf import PdfReader

from thanato.models import Rechnung, Rechnungsposition, RechnungStatus
from thanato.pdf import rechnung_pdf

ABSENDER_CM = 4.87
EMPFAENGER_CM = [5.71, 6.21, 6.72]
LINKS_CM = 2.5
FENSTER_UNTEN_CM = 8.5  # Unterkante des bisherigen Anschriftfelds (4,5 cm + 4 cm)

PRAXIS: dict[str, Any] = {
    "praxisname": "Dr. med. Erika Musterfrau",
    "berufsbezeichnung": "Ärztin für Allgemeinmedizin",
    "zusatz": None,
    "adresse": "Musterstraße 1, 80331 München",
    "telefon": "089 1234567",
    "email": "praxis@thanato.example",
    "iban": "DE89 3704 0044 0532 0130 00",
    "bic": None,
    "steuernummer": None,
}


def _pdf(empfaenger: list[str], **praxis: Any) -> bytes:
    rechnung = Rechnung(
        nummer="LS-0042",
        version=1,
        rechnungsdatum=date(2026, 3, 12),
        gebuehrenordnung="GOÄ 2020",
        summe=Decimal("169.27"),
        status=RechnungStatus.OFFEN,
        empfaenger_zeilen=empfaenger,
        praxis={**PRAXIS, **praxis},
        leistung={
            "datum": "2026-03-10",
            "verstorbene_bezeichnung": "Verstorbener",
            "verstorbene_name": "Beispiel, Hans",
            "verstorbene_geburtsdatum": "1940-05-01",
        },
        positionen=[
            Rechnungsposition(
                reihenfolge=1, kurz="GOÄ-Nr. 101", beschreibung="x", betrag=Decimal("165.77")
            )
        ],
    )
    return rechnung_pdf(rechnung)


def _zeilen(pdf: bytes) -> dict[str, tuple[float, float]]:
    """Text → (Grundlinie in cm ab Oberkante, Abstand links in cm) für die erste Seite."""
    seite = PdfReader(BytesIO(pdf)).pages[0]
    hoehe = float(seite.mediabox.height)
    ergebnis: dict[str, tuple[float, float]] = {}

    def besucher(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip() and text.strip() not in ergebnis:
            y = tm[5] * cm[3] + cm[5]
            x = tm[4] * cm[0] + cm[4]
            ergebnis[text.strip()] = ((hoehe - y) * 2.54 / 72, x * 2.54 / 72)

    seite.extract_text(visitor_text=besucher)
    return ergebnis


def _pruefe_anschrift(pdf: bytes, empfaenger: list[str]) -> None:
    zeilen = _zeilen(pdf)
    absender = next(v for k, v in zeilen.items() if k.startswith("Dr. med. Erika Musterfrau ·"))
    assert absender == pytest.approx((ABSENDER_CM, LINKS_CM), abs=0.05)
    for erwartet, text in zip(EMPFAENGER_CM, empfaenger, strict=False):
        assert zeilen[text] == pytest.approx((erwartet, LINKS_CM), abs=0.05), text


def test_anschrift_an_derselben_stelle_wie_bisher() -> None:
    empfaenger = ["Anna Beispiel", "Ahornweg 3", "80335 München"]
    _pruefe_anschrift(_pdf(empfaenger), empfaenger)


def test_laengerer_briefkopf_verschiebt_die_anschrift_nicht() -> None:
    empfaenger = ["Anna Beispiel", "Ahornweg 3", "80335 München"]
    pdf = _pdf(empfaenger, zusatz="Notfallmedizin · Palliativmedizin", bic="COBADEFFXXX")
    _pruefe_anschrift(pdf, empfaenger)


def test_laengste_anschrift_bleibt_im_fenster() -> None:
    empfaenger = [
        "Zur Weiterleitung an die Angehörigen",
        "Bestattungshaus Beispiel",
        "Am Kirchplatz 10",
        "80331 Musterstadt",
    ]
    zeilen = _zeilen(_pdf(empfaenger))
    assert zeilen["80331 Musterstadt"][0] < FENSTER_UNTEN_CM


def test_girocode_nur_fuer_gueltige_rechnungen() -> None:
    from thanato.pdf import girocode

    rechnung = Rechnung(
        nummer="LS-0042",
        summe=Decimal("179.50"),
        status=RechnungStatus.OFFEN,
        praxis={**PRAXIS, "bic": "COBADEFFXXX"},  # alter Schnappschuss ohne Kontoinhaber
    )
    inhalt = girocode(rechnung)
    assert inhalt is not None
    zeilen = inhalt.split("\n")
    assert zeilen[5] == "Dr. med. Erika Musterfrau"  # Rückfall auf den Praxisnamen
    assert zeilen[6:8] == ["DE89370400440532013000", "EUR179.50"]
    assert zeilen[-1] == "Rechnung LS-0042"

    rechnung.praxis = {**PRAXIS, "kontoinhaber": "Gemeinschaftspraxis Musterfrau & Beispiel"}
    assert girocode(rechnung).split("\n")[5] == "Gemeinschaftspraxis Musterfrau & Beispiel"  # type: ignore[union-attr]

    rechnung.status = RechnungStatus.STORNIERT
    assert girocode(rechnung) is None


def test_pdf_mit_girocode_und_kontoinhaber() -> None:
    zeilen = _zeilen(_pdf(["Anna Beispiel", "Ahornweg 3", "80335 München"]))
    assert "Kontoinhaber:" in zeilen
    assert "Mit der Banking-App" in zeilen
