from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from thanato.domain.buchung import Anteil, Teilbetrag, aufteilen, kategoriename, vermerk
from thanato.domain.fehler import FachlicherFehler

PRAXIS = [
    Anteil("Steuer '{jj}", Decimal("40")),
    Anteil("Ärzteversorgung '{jj}", Decimal("18.6")),
    Anteil("Bayr. Ärztekammer '{jj}", Decimal("0.61")),
]


def test_wie_in_der_altanwendung() -> None:
    teile = aufteilen(Decimal("195.74"), PRAXIS, "Income", date(2026, 11, 18))
    assert teile == [
        Teilbetrag("Income", Decimal("79.84")),
        Teilbetrag("Steuer '26", Decimal("78.30")),
        Teilbetrag("Ärzteversorgung '26", Decimal("36.41")),
        Teilbetrag("Bayr. Ärztekammer '26", Decimal("1.19")),
    ]


def test_kategoriename_mit_jahr() -> None:
    assert kategoriename("Steuer {jahr}", date(2027, 1, 5)) == "Steuer 2027"
    assert kategoriename("Steuer '{jj}", date(2027, 1, 5)) == "Steuer '27"
    assert kategoriename("Income", date(2027, 1, 5)) == "Income"


def test_ohne_anteile_alles_in_den_rest() -> None:
    assert aufteilen(Decimal("179.50"), [], "Einnahmen", date(2026, 1, 1)) == [
        Teilbetrag("Einnahmen", Decimal("179.50"))
    ]


@pytest.mark.parametrize(
    "anteile",
    [
        [Anteil("A", Decimal("60")), Anteil("B", Decimal("40"))],
        [Anteil("A", Decimal("0"))],
        [Anteil(" ", Decimal("5"))],
    ],
)
def test_ungueltige_anteile(anteile: list[Anteil]) -> None:
    with pytest.raises(FachlicherFehler):
        aufteilen(Decimal("100"), anteile, "Rest", date(2026, 1, 1))


@given(cent=st.integers(min_value=1, max_value=10_000_000))
def test_summe_stimmt_immer(cent: int) -> None:
    betrag = Decimal(cent) / 100
    teile = aufteilen(betrag, PRAXIS, "Income", date(2026, 1, 1))
    assert sum(t.betrag for t in teile) == betrag
    assert all(t.betrag >= 0 for t in teile)


def test_vermerk() -> None:
    assert vermerk(["LS-1352", "LS-1370"]) == "Leichenschau LS-1352 + LS-1370"
