"""Ermittelt den wirksamen Rechnungsempfänger eines Auftrags (gewählt oder nach Regel)."""

import uuid
from dataclasses import dataclass

from thanato.domain.anfrage import pruefe_freigabe
from thanato.domain.anschrift import (
    VERMERK_WEITERLEITUNG,
    adresse_oder_none,
    anschrift_organisation,
    anschrift_person,
    voller_name,
)
from thanato.domain.empfaenger import (
    EmpfaengerArt,
    InstitutRechnungen,
    Kontakt,
    automatische_wahl,
)
from thanato.models import Angehoeriger, Auftrag, Organisation


@dataclass(frozen=True)
class WirksamerEmpfaenger:
    art: EmpfaengerArt  # nie AUTOMATISCH
    kontakt: Organisation | Angehoeriger
    automatisch: bool

    @property
    def id(self) -> uuid.UUID:
        return self.kontakt.id

    @property
    def email(self) -> str | None:
        return self.kontakt.email

    @property
    def bezeichnung(self) -> str:
        k = self.kontakt
        return k.name if isinstance(k, Organisation) else voller_name(k.vorname, k.nachname)

    def anschrift(self) -> list[str]:
        k = self.kontakt
        adresse = adresse_oder_none(k.strasse, k.hausnummer, k.plz, k.ort)
        if isinstance(k, Organisation):
            vermerk = (
                k.vermerk or VERMERK_WEITERLEITUNG
                if k.rechnungsmodus == InstitutRechnungen.WEITERLEITUNG
                else None
            )
            return anschrift_organisation(k.name, adresse, k.email, vermerk)
        return anschrift_person(k.vorname, k.nachname, adresse, k.email)


def _kontakt(a: Angehoeriger) -> Kontakt:
    adresse = adresse_oder_none(a.strasse, a.hausnummer, a.plz, a.ort)
    return Kontakt(hat_email=bool(a.email), hat_adresse=adresse is not None)


def wirksamer_empfaenger(auftrag: Auftrag) -> WirksamerEmpfaenger | None:
    """None bedeutet: noch offen (niemand gewählt bzw. niemand nach der Regel erreichbar).

    Ein Institut, das keine Rechnungen (mehr) annimmt, ist nie Empfänger – auch wenn es früher
    gewählt wurde: Dann gilt die Regel, und die Angehörigen bekommen die Rechnung."""
    gewaehlt: Organisation | Angehoeriger | None
    match auftrag.empfaenger_art:
        case EmpfaengerArt.BESTATTUNGSINSTITUT:
            inst = auftrag.bestattungsinstitut
            if inst is None or not inst.rechnungsmodus.nimmt_an:
                return _nach_regel(auftrag)
            gewaehlt = inst
        case EmpfaengerArt.BEHOERDE:
            gewaehlt = auftrag.empfaenger_behoerde
        case EmpfaengerArt.ANGEHOERIGER:
            gewaehlt = next((a for a in auftrag.angehoerige if a.ist_rechnungsempfaenger), None)
        case _:
            return _nach_regel(auftrag)
    return WirksamerEmpfaenger(auftrag.empfaenger_art, gewaehlt, False) if gewaehlt else None


def _nach_regel(auftrag: Auftrag) -> WirksamerEmpfaenger | None:
    inst = auftrag.bestattungsinstitut
    wahl = automatische_wahl(
        inst.rechnungsmodus if inst else None, [_kontakt(a) for a in auftrag.angehoerige]
    )
    if wahl is None:
        return None
    if wahl.art == EmpfaengerArt.BESTATTUNGSINSTITUT and inst is not None:
        return WirksamerEmpfaenger(wahl.art, inst, True)
    if wahl.index is not None:
        return WirksamerEmpfaenger(wahl.art, auftrag.angehoerige[wahl.index], True)
    return None


def erreichbare_angehoerige(auftrag: Auftrag) -> Angehoeriger | None:
    """Wen die Regel unter den Angehörigen wählen würde: zuerst mit E-Mail, dann mit Anschrift."""
    wahl = automatische_wahl(None, [_kontakt(a) for a in auftrag.angehoerige])
    return auftrag.angehoerige[wahl.index] if wahl and wahl.index is not None else None


def pruefe_beauftragung(auftrag: Auftrag) -> None:
    """Vor Rechnung und Freigabe: Geht die Rechnung ans Institut, muss es bestätigt sein."""
    w = wirksamer_empfaenger(auftrag)
    if w is not None and w.art == EmpfaengerArt.BESTATTUNGSINSTITUT:
        pruefe_freigabe(auftrag.beauftragung.value, True, w.bezeichnung)
