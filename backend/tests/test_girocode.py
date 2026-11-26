from decimal import Decimal

import pytest

from thanato.domain.fehler import FachlicherFehler
from thanato.domain.girocode import girocode_inhalt


def test_aufbau_nach_epc069() -> None:
    inhalt = girocode_inhalt(
        name="Dr. med. Erika Musterfrau",
        iban="DE89 3704 0044 0532 0130 00",
        bic="cobadeffxxx",
        betrag=Decimal("179.5"),
        verwendungszweck="Rechnung LS-0042",
    )
    assert inhalt.split("\n") == [
        "BCD", "002", "1", "SCT", "COBADEFFXXX", "Dr. med. Erika Musterfrau",
        "DE89370400440532013000", "EUR179.50", "", "", "Rechnung LS-0042",
    ]  # fmt: skip
    assert len(inhalt.encode()) <= 331  # Höchstlänge laut Standard


def test_bic_ist_optional() -> None:
    inhalt = girocode_inhalt(
        name="Praxis", iban="DE89370400440532013000", betrag=Decimal("1"), verwendungszweck="x"
    )
    assert inhalt.split("\n")[4] == ""


@pytest.mark.parametrize(
    ("aenderung", "meldung"),
    [
        ({"name": "  "}, "Kontoinhaber"),
        ({"name": "x" * 71}, "70 Zeichen"),
        ({"verwendungszweck": "x" * 141}, "zu lang"),
        ({"betrag": Decimal("0")}, "Betrag"),
    ],
)
def test_grenzen(aenderung: dict[str, object], meldung: str) -> None:
    werte: dict[str, object] = {
        "name": "Praxis", "iban": "DE89370400440532013000",
        "betrag": Decimal("10"), "verwendungszweck": "x",
    }  # fmt: skip
    werte.update(aenderung)
    with pytest.raises(FachlicherFehler, match=meldung):
        girocode_inhalt(**werte)  # type: ignore[arg-type]
