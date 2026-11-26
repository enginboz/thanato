"""Statusmaschine eines Auftrags. Jeder Statuswechsel läuft über `naechster_status`.

    erfasst ──Rechnung freigeben──▶ freigegeben ──versendet──▶ versendet ──Zahlung──▶ bezahlt
       │  ▲                            │   (geplanter Versand)     │
       │  └──────Versand abbrechen─────┘                           │
       │                                                            │
       └─Rechnung erstellen─▶ abgerechnet ─(freigeben / versendet / Zahlung)─┘

    versendet ──Ausbuchen (uneinbringlich)──▶ ausgebucht ──Zahlung──▶ bezahlt

Zahlungserinnerung und Mahnung ändern den Status nicht (domain/mahnwesen.py).

„Überfällig“ ist kein Status, sondern wird aus Versanddatum und Zahlungsziel berechnet.
"""

from enum import StrEnum

from thanato.domain.fehler import FachlicherFehler


class AuftragStatus(StrEnum):
    ERFASST = "erfasst"
    ABGERECHNET = "abgerechnet"  # Rechnung erstellt, aber (noch) nicht versendet
    FREIGEGEBEN = "freigegeben"  # Versand geplant
    VERSENDET = "versendet"
    BEZAHLT = "bezahlt"
    AUSGEBUCHT = "ausgebucht"  # Forderung uneinbringlich, Zahlung bleibt möglich


class Aktion(StrEnum):
    RECHNUNG_ERSTELLEN = "Rechnung erstellen"
    RECHNUNG_FREIGEBEN = "Rechnung freigeben"
    VERSAND_ABBRECHEN = "Versand abbrechen"
    VERSAND_ABBRECHEN_VERWERFEN = "Versand abbrechen und Rechnung verwerfen"
    ALS_VERSENDET_ERFASSEN = "Als versendet erfassen"
    RECHNUNG_STORNIEREN = "Rechnung stornieren"
    ZAHLUNG_ERFASSEN = "Zahlung erfassen"
    AUSBUCHEN = "Ausbuchen"


_E, _A, _F, _V, _B, _X = (
    AuftragStatus.ERFASST,
    AuftragStatus.ABGERECHNET,
    AuftragStatus.FREIGEGEBEN,
    AuftragStatus.VERSENDET,
    AuftragStatus.BEZAHLT,
    AuftragStatus.AUSGEBUCHT,
)

_UEBERGAENGE: dict[tuple[AuftragStatus, Aktion], AuftragStatus] = {
    (_E, Aktion.RECHNUNG_ERSTELLEN): _A,
    (_E, Aktion.RECHNUNG_FREIGEBEN): _F,
    (_A, Aktion.RECHNUNG_FREIGEBEN): _F,
    # War die Rechnung schon vor der Freigabe da, bleibt sie beim Abbrechen bestehen …
    (_F, Aktion.VERSAND_ABBRECHEN): _A,
    # … entstand sie erst mit der Freigabe (oder beim Drucken), wird sie verworfen: Eine nie
    # versendete Rechnung wurde nie ausgestellt. Die Nummer wird wieder frei.
    (_F, Aktion.VERSAND_ABBRECHEN_VERWERFEN): _E,
    (_F, Aktion.ALS_VERSENDET_ERFASSEN): _V,
    (_A, Aktion.ALS_VERSENDET_ERFASSEN): _V,
    (_A, Aktion.RECHNUNG_STORNIEREN): _E,
    (_V, Aktion.RECHNUNG_STORNIEREN): _E,
    (_A, Aktion.ZAHLUNG_ERFASSEN): _B,
    (_V, Aktion.ZAHLUNG_ERFASSEN): _B,
    (_V, Aktion.AUSBUCHEN): _X,
    (_X, Aktion.ZAHLUNG_ERFASSEN): _B,  # zahlt doch noch jemand
}


def naechster_status(aktuell: AuftragStatus, aktion: Aktion) -> AuftragStatus:
    try:
        return _UEBERGAENGE[(aktuell, aktion)]
    except KeyError:
        raise FachlicherFehler(f"„{aktion}“ ist im Status „{aktuell}“ nicht möglich.") from None


def erlaubte_aktionen(aktuell: AuftragStatus) -> list[Aktion]:
    return [aktion for (status, aktion) in _UEBERGAENGE if status == aktuell]
