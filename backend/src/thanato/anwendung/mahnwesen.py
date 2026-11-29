"""Zahlungserinnerung, Mahnung, Ausbuchen (Regeln: domain/mahnwesen.py). Committet nicht.

Mahnschreiben werden wie Rechnungen freigegeben und über die Outbox verschickt (E-Mail sofort,
Briefe über die Druckliste). Wird die Rechnung bezahlt, storniert oder ausgebucht, werden noch
nicht versendete Mahnschreiben abgebrochen.
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere, wiedervorlage_setzen
from thanato.anwendung.empfaenger import wirksamer_empfaenger
from thanato.anwendung.versand import (
    OFFENE_STATUS,
    bezeichnung,
    empfaenger_und_weg,
    gesendete_mahnungen,
    mahnschreiben_festlegen,
)
from thanato.domain.empfaenger import EmpfaengerArt
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.mahnwesen import GesendeteMahnung, Mahnstand, Mahnstufe, mahnstand
from thanato.domain.status import Aktion, naechster_status
from thanato.domain.versandtermin import ZEITZONE, mahnversandtermin
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.domain.zahlungsziel import Zustellweg, zahlungsstand
from thanato.models import (
    Benutzer,
    Rechnung,
    RechnungStatus,
    Stammdaten,
    Versandauftrag,
    VersandFaellig,
    VersandStatus,
    Versandweg,
)


@dataclass(frozen=True)
class MahnInfo:
    stand: Mahnstand
    automatisch: bool  # nur Angehörige werden automatisch gemahnt
    laufend: Versandauftrag | None  # Mahnschreiben freigegeben, aber noch nicht versendet
    letzte: Versandauftrag | None  # zuletzt versendetes Mahnschreiben

    @property
    def freigabe_moeglich(self) -> bool:
        return self.automatisch and self.laufend is None and self.stand.faellig


def _laufendes_mahnschreiben(rechnung: Rechnung) -> Versandauftrag | None:
    return next(
        (
            v
            for v in rechnung.versandauftraege
            if v.mahnstufe is not None and v.status in OFFENE_STATUS
        ),
        None,
    )


def mahn_info(rechnung: Rechnung, stammdaten: Stammdaten | None, heute: date) -> MahnInfo:
    if rechnung.versendet_am is None or rechnung.versandweg is None:
        raise FachlicherFehler(f"Rechnung {rechnung.nummer} wurde noch nicht versendet.")
    versendet = rechnung.versendet_am.astimezone(ZEITZONE).date()
    ziel = zahlungsstand(versendet, Zustellweg(rechnung.versandweg.value), heute).faellig_am
    gesendet = gesendete_mahnungen(rechnung)
    stand = mahnstand(
        ziel,
        [
            GesendeteMahnung(Mahnstufe(v.mahnstufe), v.frist)
            for v in gesendet
            if v.mahnstufe is not None and v.frist is not None
        ],
        stammdaten.erinnerung_nach_tagen if stammdaten else 10,
        heute,
    )
    wirksam = wirksamer_empfaenger(rechnung.auftrag)
    automatisch = (
        wirksam is not None
        and wirksam.art == EmpfaengerArt.ANGEHOERIGER
        and not rechnung.mahnpause
        and rechnung.status == RechnungStatus.OFFEN
    )
    return MahnInfo(
        stand=stand,
        automatisch=automatisch,
        laufend=_laufendes_mahnschreiben(rechnung),
        letzte=gesendet[-1] if gesendet else None,
    )


def mahnung_freigeben(
    db: Session,
    rechnung: Rechnung,
    stammdaten: Stammdaten | None,
    benutzer: Benutzer,
    jetzt: datetime,
) -> Versandauftrag:
    """Gibt die fällige Mahnstufe frei: Eine E-Mail wird für den nächsten Werktag, 9 Uhr, geplant
    (domain.versandtermin.mahnversandtermin), ein Brief kommt in die Druckliste."""
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    if rechnung.status != RechnungStatus.OFFEN:
        raise FachlicherFehler(f"Rechnung {rechnung.nummer} ist nicht offen.")
    heute = jetzt.astimezone(ZEITZONE).date()
    info = mahn_info(rechnung, stammdaten, heute)
    if rechnung.mahnpause:
        raise FachlicherFehler(f"Für Rechnung {rechnung.nummer} ist das Mahnen pausiert.")
    if not info.automatisch:
        raise FachlicherFehler(
            f"Rechnung {rechnung.nummer} geht nicht an Angehörige – bitte von Hand nachfassen."
        )
    if info.laufend is not None:
        raise FachlicherFehler(f"{bezeichnung(info.laufend)} ist bereits freigegeben.")
    if info.stand.naechste is None or not info.stand.faellig:
        raise FachlicherFehler(f"Für Rechnung {rechnung.nummer} ist keine Mahnung fällig.")

    auftrag = rechnung.auftrag
    wirksam, weg = empfaenger_und_weg(auftrag)
    termin = mahnversandtermin(jetzt, stammdaten.bundesland) if weg == Versandweg.EMAIL else jetzt
    va = Versandauftrag(
        auftrag=auftrag,
        rechnung=rechnung,
        rechnungsnummer=rechnung.nummer,
        mahnstufe=int(info.stand.naechste),
        weg=weg,
        empfaenger_email=wirksam.email,
        geplant_fuer=termin,
        status=VersandStatus.GEPLANT,
        rechnung_bei_freigabe_erstellt=False,
        betreff="",
        text="",
        benutzer_id=benutzer.id,
    )
    # Frist ab dem geplanten Versandtag; bei Briefen vorläufig – beim Druck neu festgelegt
    versandtag = termin.astimezone(ZEITZONE).date()
    mahnschreiben_festlegen(va, rechnung, wirksam, versandtag, stammdaten.mahnfrist_tage)
    db.add(va)
    db.flush()
    if weg == Versandweg.EMAIL:
        db.add(VersandFaellig(versandauftrag_id=va.id, mandant_id=va.mandant_id, faellig_ab=termin))
        ziel = f"geht am {versandtag:%d.%m.%Y} um 9 Uhr per E-Mail an {wirksam.email}"
    else:
        ziel = "liegt in der Druckliste"
    protokolliere(auftrag, benutzer, f"{bezeichnung(va)} freigegeben, {ziel}")
    return va


def offene_mahnschreiben_abbrechen(db: Session, rechnung: Rechnung) -> None:
    """Bezahlt, storniert oder ausgebucht: Was noch nicht hinaus ist, bleibt liegen.
    Ein Mahnschreiben, das der Worker gerade sendet („in Arbeit“), lässt sich nicht aufhalten."""
    for va in rechnung.versandauftraege:
        if va.mahnstufe is not None and va.status in (
            VersandStatus.GEPLANT,
            VersandStatus.FEHLGESCHLAGEN,
            VersandStatus.UNKLAR,
        ):
            va.status = VersandStatus.ABGEBROCHEN
            eintrag = db.get(VersandFaellig, va.id)
            if eintrag is not None:
                db.delete(eintrag)
            protokolliere(
                rechnung.auftrag, None, f"{bezeichnung(va)} abgebrochen (nicht mehr nötig)"
            )


def ausbuchen(db: Session, rechnung: Rechnung, benutzer: Benutzer, grund: str, am: date) -> None:
    if rechnung.status != RechnungStatus.OFFEN or rechnung.versendet_am is None:
        raise FachlicherFehler("Nur versendete, offene Rechnungen lassen sich ausbuchen.")
    auftrag = rechnung.auftrag
    auftrag.status = naechster_status(auftrag.status, Aktion.AUSBUCHEN)
    rechnung.status = RechnungStatus.AUSGEBUCHT
    rechnung.ausgebucht_am = am
    rechnung.ausbuchungsgrund = grund
    offene_mahnschreiben_abbrechen(db, rechnung)
    protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} ausgebucht: {grund}")


def mahnpause_setzen(
    db: Session,
    rechnung: Rechnung,
    benutzer: Benutzer,
    pausiert: bool,
    wiedervorlage: Wiedervorlage | None,
    heute: date,
) -> None:
    """Pausieren nur mit Wiedervorlage – sonst gerät der Fall in Vergessenheit. Sie wird am Auftrag
    gesetzt; ist sie fällig, erscheint der Fall wieder in der Übersicht. Fortsetzen lässt die
    Wiedervorlage stehen (sie wird wie jede andere erledigt)."""
    if rechnung.status != RechnungStatus.OFFEN:
        raise FachlicherFehler(f"Rechnung {rechnung.nummer} ist nicht offen.")
    if pausiert and wiedervorlage is None:
        raise FachlicherFehler("Bitte ein Datum für die Wiedervorlage angeben.")
    if pausiert and wiedervorlage is not None:
        wiedervorlage_setzen(rechnung.auftrag, benutzer, wiedervorlage, None, heute)
    if rechnung.mahnpause == pausiert:
        return
    rechnung.mahnpause = pausiert
    if pausiert:
        offene_mahnschreiben_abbrechen(db, rechnung)
    text = "pausiert" if pausiert else "wieder aufgenommen"
    protokolliere(rechnung.auftrag, benutzer, f"Mahnen für Rechnung {rechnung.nummer} {text}")
