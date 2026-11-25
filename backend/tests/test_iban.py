import pytest

from thanato.domain.iban import formatiere_iban, ist_gueltige_iban


@pytest.mark.parametrize(
    "iban",
    ["DE89370400440532013000", "de89 3704 0044 0532 0130 00", "AT611904300234573201"],
)
def test_gueltige_iban(iban: str) -> None:
    assert ist_gueltige_iban(iban)


@pytest.mark.parametrize(
    "iban",
    [
        "DE89370400440532013001",  # Prüfziffer falsch
        "DE8937040044053201300",  # zu kurz
        "XX",
        "",
        "DE89-3704-0044",
    ],
)
def test_ungueltige_iban(iban: str) -> None:
    assert not ist_gueltige_iban(iban)


def test_formatierung() -> None:
    assert formatiere_iban("de89370400440532013000") == "DE89 3704 0044 0532 0130 00"
