from datetime import date

import holidays

BUNDESLAENDER = (
    "BB", "BE", "BW", "BY", "HB", "HE", "HH", "MV", "NI", "NW", "RP", "SH", "SL", "SN", "ST", "TH",
)  # fmt: skip


def ist_feiertag(datum: date, bundesland: str) -> bool:
    """Gesetzlicher Feiertag im Bundesland (für Zuschlag H)."""
    return datum in holidays.country_holidays("DE", subdiv=bundesland, years=datum.year)
