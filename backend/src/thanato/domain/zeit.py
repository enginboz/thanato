"""Fachliche Zeit: Die Praxis arbeitet in deutscher Zeit, der Server (Container) meist in UTC.

„Heute“ ist deshalb immer der Kalendertag in Europe/Berlin – nie `date.today()`, das sich nach der
Zeitzone des Servers richtet und zwischen Mitternacht und 1 Uhr (Sommerzeit: 2 Uhr) noch den
Vortag liefern würde. Zeitpunkte werden zeitzonenbewusst (UTC) gespeichert.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

ZEITZONE = ZoneInfo("Europe/Berlin")


def heute() -> date:
    return datetime.now(ZEITZONE).date()
