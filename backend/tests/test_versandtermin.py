from datetime import date, datetime, time

import pytest

from thanato.domain.versandtermin import ZEITZONE, mahnversandtermin, plus_werktage, versandtermin


def um(tag: date, stunde: int, minute: int = 0) -> datetime:
    return datetime.combine(tag, time(stunde, minute), tzinfo=ZEITZONE)


MO, DI, MI, DO, FR, SA, SO = (date(2026, 3, d) for d in range(9, 16))


@pytest.mark.parametrize(
    ("start", "n", "erwartet"),
    [
        (MO, 2, MI),
        (DO, 2, date(2026, 3, 16)),  # über das Wochenende: Montag
        (FR, 2, date(2026, 3, 17)),
        (SA, 2, date(2026, 3, 17)),
        (date(2026, 12, 23), 2, date(2026, 12, 28)),  # 24. ist Werktag, 25./26. Feiertage + WE
    ],
)
def test_plus_werktage(start: date, n: int, erwartet: date) -> None:
    assert plus_werktage(start, n, "BY") == erwartet


def test_feiertage_je_bundesland() -> None:
    # 6. Januar ist nur in manchen Ländern Feiertag
    assert plus_werktage(date(2026, 1, 5), 1, "BY") == date(2026, 1, 7)
    assert plus_werktage(date(2026, 1, 5), 1, "NW") == date(2026, 1, 6)


def test_normalfall_freigabe_direkt_nach_der_leichenschau() -> None:
    assert versandtermin(DO, 2, "BY", um(DO, 15)) == um(date(2026, 3, 16), 9)


def test_frist_abgelaufen_tagsueber_sofort() -> None:
    jetzt = um(date(2026, 3, 16), 14, 30)
    assert versandtermin(MO, 2, "BY", jetzt) == jetzt


@pytest.mark.parametrize(
    ("jetzt", "erwartet"),
    [
        (um(date(2026, 3, 16), 22), um(date(2026, 3, 17), 9)),  # abends → nächster Morgen
        (um(date(2026, 3, 17), 6), um(date(2026, 3, 17), 9)),  # früh morgens → heute 9 Uhr
        (um(SA, 11), um(date(2026, 3, 16), 9)),  # Wochenende → Montag
    ],
)
def test_frist_abgelaufen_ausserhalb_der_zeiten(jetzt: datetime, erwartet: datetime) -> None:
    assert versandtermin(date(2026, 3, 2), 2, "BY", jetzt) == erwartet


def test_zeitzonen_werden_beachtet() -> None:
    # 07:30 UTC im März = 08:30 in Berlin → tagsüber, also sofort
    from datetime import UTC

    jetzt_utc = datetime(2026, 3, 16, 7, 30, tzinfo=UTC)
    assert versandtermin(date(2026, 3, 2), 2, "BY", jetzt_utc) == jetzt_utc.astimezone(ZEITZONE)


@pytest.mark.parametrize(
    ("jetzt", "erwartet"),
    [
        (
            datetime(2026, 11, 25, 7, 0),
            datetime(2026, 11, 26, 9, 0),
        ),  # Mi früh → Do (nie am selben Tag)
        (datetime(2026, 11, 25, 22, 0), datetime(2026, 11, 26, 9, 0)),  # Mi abends → Do
        (datetime(2026, 11, 27, 18, 0), datetime(2026, 11, 30, 9, 0)),  # Fr → Mo
        (datetime(2026, 11, 29, 12, 0), datetime(2026, 11, 30, 9, 0)),  # So → Mo
        (datetime(2026, 12, 23, 10, 0), datetime(2026, 12, 24, 9, 0)),  # Heiligabend ist Werktag
        (datetime(2026, 12, 24, 10, 0), datetime(2026, 12, 28, 9, 0)),  # über die Feiertage → Mo
    ],
)
def test_mahnversandtermin(jetzt: datetime, erwartet: datetime) -> None:
    termin = mahnversandtermin(jetzt.replace(tzinfo=ZEITZONE), "BY")
    assert termin == erwartet.replace(tzinfo=ZEITZONE)
