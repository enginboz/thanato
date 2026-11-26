"""Statusmaschine eines Auftrags. Jeder Statuswechsel läuft über `naechster_status`."""

from enum import StrEnum

from thanato.domain.fehler import FachlicherFehler


class AuftragStatus(StrEnum):
    ERFASST = "erfasst"
    ABGERECHNET = "abgerechnet"
    BEZAHLT = "bezahlt"


class Aktion(StrEnum):
    RECHNUNG_ERSTELLEN = "Rechnung erstellen"
    RECHNUNG_STORNIEREN = "Rechnung stornieren"
    ZAHLUNG_ERFASSEN = "Zahlung erfassen"


_UEBERGAENGE: dict[tuple[AuftragStatus, Aktion], AuftragStatus] = {
    (AuftragStatus.ERFASST, Aktion.RECHNUNG_ERSTELLEN): AuftragStatus.ABGERECHNET,
    (AuftragStatus.ABGERECHNET, Aktion.RECHNUNG_STORNIEREN): AuftragStatus.ERFASST,
    (AuftragStatus.ABGERECHNET, Aktion.ZAHLUNG_ERFASSEN): AuftragStatus.BEZAHLT,
}


def naechster_status(aktuell: AuftragStatus, aktion: Aktion) -> AuftragStatus:
    try:
        return _UEBERGAENGE[(aktuell, aktion)]
    except KeyError:
        raise FachlicherFehler(f"„{aktion}“ ist im Status „{aktuell}“ nicht möglich.") from None


def erlaubte_aktionen(aktuell: AuftragStatus) -> list[Aktion]:
    return [aktion for (status, aktion) in _UEBERGAENGE if status == aktuell]
