from datetime import date

import pytest

from thanato.domain.zahlungsziel import Zustellweg, zahlungsstand

VERSAND = date(2026, 3, 2)


@pytest.mark.parametrize(
    ("heute", "ueberfaellig_tage"),
    [
        (date(2026, 3, 2), 0),
        (date(2026, 4, 1), 0),  # Tag 30 nach Zugang: noch nicht in Verzug
        (date(2026, 4, 2), 1),
        (date(2026, 4, 11), 10),
    ],
)
def test_email_zugang_am_versandtag(heute: date, ueberfaellig_tage: int) -> None:
    stand = zahlungsstand(VERSAND, Zustellweg.EMAIL, heute)
    assert stand.zugang == VERSAND
    assert stand.faellig_am == date(2026, 4, 1)
    assert stand.tage_ueberfaellig == ueberfaellig_tage
    assert stand.ueberfaellig == (ueberfaellig_tage > 0)


def test_post_mit_laufzeit() -> None:
    stand = zahlungsstand(VERSAND, Zustellweg.POST, date(2026, 4, 2))
    assert stand.zugang == date(2026, 3, 5)
    assert stand.faellig_am == date(2026, 4, 4)
    assert not stand.ueberfaellig
    assert stand.tage_seit_versand == 31
