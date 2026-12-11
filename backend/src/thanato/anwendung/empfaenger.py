"""Ermittelt den wirksamen Rechnungsempfänger eines Auftrags (gewählt oder nach Regel)."""

import uuid
from dataclasses import dataclass

from thanato.domain import nachlass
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
from thanato.models import Angehoeriger, Auftrag, MeldeadresseArt, Organisation


@dataclass(frozen=True)
class WirksamerEmpfaenger:
    art: EmpfaengerArt  # nie AUTOMATISCH
    kontakt: Organisation | Angehoeriger
    automatisch: bool
    nachlassfall: nachlass.Fall | None = None
    """Nur bei Art NACHLASS (Erben unbekannt): `kontakt` ist dann das Nachlassgericht."""

    @property
    def kontakt_name(self) -> str:
        k = self.kontakt
        return k.name if isinstance(k, Organisation) else voller_name(k.vorname, k.nachname)

    @property
    def id(self) -> uuid.UUID:
        return self.kontakt.id

    @property
    def email(self) -> str | None:
        # An den Nachlass immer per Post (die Gerichte stellen auf geschützten Verkehr um)
        return None if self.art == EmpfaengerArt.NACHLASS else self.kontakt.email

    @property
    def bezeichnung(self) -> str:
        if self.nachlassfall is not None:
            return nachlass.bezeichnung(self.nachlassfall)
        return self.kontakt_name

    def anschrift(self) -> list[str]:
        k = self.kontakt
        adresse = adresse_oder_none(k.strasse, k.hausnummer, k.plz, k.ort)
        if self.nachlassfall is not None:
            return nachlass.anschrift(self.nachlassfall, self.kontakt_name, adresse)
        if isinstance(k, Organisation):
            vermerk = (
                k.vermerk or VERMERK_WEITERLEITUNG
                if k.rechnungsmodus == InstitutRechnungen.WEITERLEITUNG
                else None
            )
            return anschrift_organisation(k.name, adresse, k.email, vermerk)
        return anschrift_person(k.vorname, k.nachname, adresse, k.email)


def _fall(a: Auftrag) -> nachlass.Fall:
    match a.meldeadresse_art:
        case MeldeadresseArt.ABWEICHEND:
            wohnhaft = adresse_oder_none(
                a.melde_strasse, a.melde_hausnummer, a.melde_plz, a.melde_ort
            )
        case MeldeadresseArt.WIE_EINSATZORT:
            wohnhaft = adresse_oder_none(
                a.einsatzort_strasse, a.einsatzort_hausnummer, a.einsatzort_plz, a.einsatzort_ort
            )
        case _:
            wohnhaft = None
    return nachlass.Fall(
        verstorbene=voller_name(a.verstorbene_vorname, a.verstorbene_nachname),
        geburtsdatum=a.verstorbene_geburtsdatum,
        leichenschau=a.datum,
        wohnhaft=wohnhaft.einzeilig() if wohnhaft else None,
    )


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
        case EmpfaengerArt.NACHLASS:
            gericht = auftrag.empfaenger_behoerde
            if gericht is None:
                return None
            return WirksamerEmpfaenger(EmpfaengerArt.NACHLASS, gericht, False, _fall(auftrag))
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
