"""Einordnung offener Rechnungen für die Übersicht (domain/uebersicht.py)."""

from dataclasses import replace

import pytest

from thanato.domain.uebersicht import Fakten, Lage, einordnen

BASIS = Fakten(
    an_angehoerige=True,
    pausiert=False,
    hat_wiedervorlage=False,
    tage_ueberfaellig=0,
    mahnschreiben_unterwegs=False,
    gemahnt=False,
    stufe_faellig=False,
    ausgeschoepft=False,
)


@pytest.mark.parametrize(
    ("aenderung", "erwartet"),
    [
        ({}, Lage.OFFEN),
        ({"tage_ueberfaellig": 5}, Lage.OFFEN),  # Erinnerung erst nach 10 Tagen
        ({"tage_ueberfaellig": 12, "stufe_faellig": True}, Lage.MAHNSCHREIBEN_FAELLIG),
        ({"tage_ueberfaellig": 20, "gemahnt": True}, Lage.MAHNVERFAHREN),
        ({"stufe_faellig": True, "mahnschreiben_unterwegs": True}, Lage.MAHNVERFAHREN),
        ({"gemahnt": True, "ausgeschoepft": True}, Lage.AUSGESCHOEPFT),
        # Pause schlägt alles – mit Wiedervorlage nur „im Blick“
        (
            {"pausiert": True, "hat_wiedervorlage": True, "stufe_faellig": True},
            Lage.ZURUECKGESTELLT,
        ),
        ({"pausiert": True, "ausgeschoepft": True}, Lage.PAUSE_OHNE_WIEDERVORLAGE),
        # Wiedervorlage ohne Pause: stellt zurück, hält aber kein Mahnschreiben auf
        (
            {"gemahnt": True, "ausgeschoepft": True, "hat_wiedervorlage": True},
            Lage.ZURUECKGESTELLT,
        ),
        ({"stufe_faellig": True, "hat_wiedervorlage": True}, Lage.MAHNSCHREIBEN_FAELLIG),
        ({"hat_wiedervorlage": True}, Lage.OFFEN),
    ],
)
def test_angehoerige(aenderung: dict[str, object], erwartet: Lage) -> None:
    assert einordnen(replace(BASIS, **aenderung)) == erwartet  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("tage", "schonfrist", "erwartet"),
    [
        (0, 14, Lage.OFFEN),
        (1, 14, Lage.VERZUG),
        (13, 14, Lage.VERZUG),
        (14, 14, Lage.NACHFASSEN),
        (40, 14, Lage.NACHFASSEN),
        (5, 30, Lage.VERZUG),
        (1, 0, Lage.NACHFASSEN),  # ohne Schonfrist: sofort nachfassen
        (0, 0, Lage.OFFEN),
    ],
)
def test_institute_und_behoerden(tage: int, schonfrist: int, erwartet: Lage) -> None:
    f = replace(BASIS, an_angehoerige=False, tage_ueberfaellig=tage)
    assert einordnen(f, schonfrist) == erwartet


def test_institut_pausiert() -> None:
    f = replace(BASIS, an_angehoerige=False, tage_ueberfaellig=40, pausiert=True)
    assert einordnen(f) == Lage.PAUSE_OHNE_WIEDERVORLAGE
    assert einordnen(replace(f, hat_wiedervorlage=True)) == Lage.ZURUECKGESTELLT


def test_institut_mit_wiedervorlage() -> None:
    f = replace(BASIS, an_angehoerige=False, hat_wiedervorlage=True)
    assert einordnen(replace(f, tage_ueberfaellig=40)) == Lage.ZURUECKGESTELLT
    assert einordnen(replace(f, tage_ueberfaellig=5)) == Lage.VERZUG  # Schonfrist läuft noch


def test_zu_tun() -> None:
    assert {lage for lage in Lage if lage.zu_tun} == {
        Lage.MAHNSCHREIBEN_FAELLIG,
        Lage.AUSGESCHOEPFT,
        Lage.PAUSE_OHNE_WIEDERVORLAGE,
        Lage.NACHFASSEN,
    }
