"""Gebührenberechnung: Beträge und Grenzfälle, siehe docs/adr/0005."""

from datetime import date, time
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.gebuehren import (
    GOAE_2020,
    Leistungsfall,
    berechne_positionen,
    gebuehrenordnung_fuer,
    summe,
)

DIENSTAG = date(2026, 3, 10)
SAMSTAG = date(2026, 3, 14)


def fall(
    uhrzeit: time = time(12),
    datum: date = DIENSTAG,
    km: int = 7,
    besondere_umstaende: bool = False,
    feiertag: bool = False,
) -> Leistungsfall:
    return Leistungsfall(datum, uhrzeit, km, besondere_umstaende, feiertag)


def kurz(f: Leistungsfall) -> list[str]:
    return [p.kurz for p in berechne_positionen(f, GOAE_2020)]


def test_standardfall_werktags_tagsueber() -> None:
    positionen = berechne_positionen(fall(), GOAE_2020)
    assert [(p.kurz, p.betrag) for p in positionen] == [
        ("GOÄ-Nr. 101", Decimal("165.77")),
        ("Auslagen", Decimal("3.50")),
        ("Wegegeld", Decimal("10.23")),
    ]
    assert summe(positionen) == Decimal("179.50")


def test_vollstaendigster_fall_nachts_am_wochenende_mit_besonderen_umstaenden() -> None:
    positionen = berechne_positionen(
        fall(time(23, 30), SAMSTAG, km=3, besondere_umstaende=True), GOAE_2020
    )
    assert [p.kurz for p in positionen] == [
        "GOÄ-Nr. 101", "Auslagen", "Zuschlag G", "Zuschlag H", "Wegegeld", "GOÄ-Nr. 102",
    ]  # fmt: skip
    # 165,77 + 3,50 + 26,23 + 19,82 + 10,23 (2–5 km nachts) + 27,63
    assert summe(positionen) == Decimal("253.18")


@pytest.mark.parametrize(
    ("uhrzeit", "zuschlag"),
    [
        (time(5, 59), "Zuschlag G"),
        (time(6, 0), "Zuschlag F"),
        (time(7, 59), "Zuschlag F"),
        (time(8, 0), None),
        (time(19, 59), None),
        (time(20, 0), "Zuschlag F"),
        (time(21, 59), "Zuschlag F"),
        (time(22, 0), "Zuschlag G"),
        (time(0, 0), "Zuschlag G"),
    ],
)
def test_zeitzuschlaege_an_den_grenzen(uhrzeit: time, zuschlag: str | None) -> None:
    zuschlaege = {"Zuschlag F", "Zuschlag G"} & set(kurz(fall(uhrzeit)))
    assert zuschlaege == ({zuschlag} if zuschlag else set())


@pytest.mark.parametrize(
    ("uhrzeit", "tageszeit"),
    [(time(7, 59), "nachts"), (time(8, 0), "tags"), (time(19, 59), "tags"), (time(20), "nachts")],
)
def test_wegegeld_tag_und_nacht(uhrzeit: time, tageszeit: str) -> None:
    wegegeld = next(
        p for p in berechne_positionen(fall(uhrzeit), GOAE_2020) if p.kurz == "Wegegeld"
    )
    assert wegegeld.beschreibung.endswith(f"({tageszeit})")


@pytest.mark.parametrize(
    ("km", "tags", "nachts"),
    [
        (0, "3.58", "7.16"),
        (1, "3.58", "7.16"),
        (2, "6.65", "10.23"),
        (4, "6.65", "10.23"),
        (5, "10.23", "15.34"),
        (9, "10.23", "15.34"),
        (10, "15.34", "25.56"),
        (25, "15.34", "25.56"),
    ],
)
def test_wegegeldstufen(km: int, tags: str, nachts: str) -> None:
    def betrag(t: time) -> Decimal:
        return berechne_positionen(fall(t, km=km), GOAE_2020)[-1].betrag

    assert betrag(time(12)) == Decimal(tags)
    assert betrag(time(23)) == Decimal(nachts)


def test_ab_26_km_reiseentschaedigung_statt_wegegeld() -> None:
    position = berechne_positionen(fall(km=26), GOAE_2020)[-1]
    assert position.kurz == "Reiseentschädigung"
    assert position.betrag == Decimal("64.65")  # 2 × 26 × 0,26 + 51,13
    assert "0,26 €/km" in position.beschreibung
    assert "8 Std. (51,13 €)" in position.beschreibung


def test_feiertag_unter_der_woche_loest_zuschlag_h_aus() -> None:
    assert "Zuschlag H" in kurz(fall(feiertag=True))
    assert "Zuschlag H" not in kurz(fall())


def test_abweichende_fahrtkosten_ersetzen_nur_den_fahrtkostenbetrag() -> None:
    positionen = berechne_positionen(fall(), GOAE_2020, fahrtkosten_abweichend=Decimal("5.115"))
    assert positionen[-1].betrag == Decimal("5.12")
    assert positionen[-1].beschreibung.endswith("(anteilig berechnet)")
    assert summe(positionen) == Decimal("174.39")


def test_negative_werte_werden_abgelehnt() -> None:
    with pytest.raises(FachlicherFehler):
        berechne_positionen(fall(km=-1), GOAE_2020)
    with pytest.raises(FachlicherFehler):
        berechne_positionen(fall(), GOAE_2020, fahrtkosten_abweichend=Decimal("-1"))


def test_gebuehrenordnung_nach_leistungsdatum() -> None:
    assert gebuehrenordnung_fuer(date(2026, 1, 1)) is GOAE_2020
    with pytest.raises(FachlicherFehler, match="keine Gebührenordnung"):
        gebuehrenordnung_fuer(date(2019, 12, 31))


@given(
    uhrzeit=st.times(),
    datum=st.dates(min_value=date(2020, 1, 1), max_value=date(2035, 12, 31)),
    km=st.integers(min_value=0, max_value=500),
    besondere_umstaende=st.booleans(),
    feiertag=st.booleans(),
)
def test_eigenschaften_jeder_rechnung(
    uhrzeit: time, datum: date, km: int, besondere_umstaende: bool, feiertag: bool
) -> None:
    positionen = berechne_positionen(
        Leistungsfall(datum, uhrzeit, km, besondere_umstaende, feiertag), GOAE_2020
    )
    namen = [p.kurz for p in positionen]
    # Grundleistung und Auslagen immer, genau einmal Fahrtkosten, höchstens ein Zeitzuschlag
    assert namen[:2] == ["GOÄ-Nr. 101", "Auslagen"]
    assert sum(n in {"Wegegeld", "Reiseentschädigung"} for n in namen) == 1
    assert sum(n in {"Zuschlag F", "Zuschlag G"} for n in namen) <= 1
    # Beträge sind positiv und auf Cent genau
    assert all(p.betrag > 0 and p.betrag == p.betrag.quantize(Decimal("0.01")) for p in positionen)
    assert summe(positionen) >= Decimal("172.85")  # Mindestbetrag: 101 + Auslagen + Wegegeld < 2 km
