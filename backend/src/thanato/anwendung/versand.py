"""Freigabe und Versand von Rechnungen (ADR 0006). Committet nicht – das übernimmt der Aufrufer.

Ablauf: Freigabe erstellt (falls nötig) die Rechnung und einen Versandauftrag mit geplantem
Termin. E-Mails verschickt der Worker (thanato.anwendung.worker), Briefe erscheinen ab dem Termin
in der Druckliste und werden nach dem Drucken als versendet erfasst.
"""

from datetime import date, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.empfaenger import WirksamerEmpfaenger, wirksamer_empfaenger
from thanato.anwendung.rechnungen import erstelle_rechnung, gueltige_rechnung, rechnung_stornieren
from thanato.anwendung.texte import texte
from thanato.domain.anschrift import adresse_oder_none
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.status import Aktion, AuftragStatus, naechster_status
from thanato.domain.versandtermin import ZEITZONE, versandtermin
from thanato.models import (
    Auftrag,
    Benutzer,
    Rechnung,
    Stammdaten,
    Versandauftrag,
    VersandFaellig,
    VersandStatus,
    Versandweg,
)
from thanato.pdf import brief_pdf, rechnung_pdf

OFFENE_STATUS = (
    VersandStatus.GEPLANT,
    VersandStatus.IN_ARBEIT,
    VersandStatus.FEHLGESCHLAGEN,
    VersandStatus.UNKLAR,
)


def _termin_text(termin: datetime) -> str:
    return termin.astimezone(ZEITZONE).strftime("%d.%m.%Y um %H:%M Uhr")


def offener_versand(auftrag: Auftrag) -> Versandauftrag | None:
    rechnung = gueltige_rechnung(auftrag)
    if rechnung is None:
        return None
    return next((v for v in rechnung.versandauftraege if v.status in OFFENE_STATUS), None)


def geplanter_termin(auftrag: Auftrag, stammdaten: Stammdaten, jetzt: datetime) -> datetime:
    return versandtermin(
        auftrag.datum, stammdaten.versand_wartezeit_werktage, stammdaten.bundesland, jetzt
    )


def empfaenger_und_weg(auftrag: Auftrag) -> tuple[WirksamerEmpfaenger, Versandweg]:
    """E-Mail, wenn der Empfänger eine hat – sonst Post, sofern eine Postanschrift da ist."""
    wirksam = wirksamer_empfaenger(auftrag)
    if wirksam is None:
        raise FachlicherFehler("Es gibt noch keinen Rechnungsempfänger.")
    if wirksam.email:
        return wirksam, Versandweg.EMAIL
    k = wirksam.kontakt
    if adresse_oder_none(k.strasse, k.hausnummer, k.plz, k.ort) is None:
        raise FachlicherFehler(
            f"{wirksam.bezeichnung} hat weder E-Mail-Adresse noch vollständige Postanschrift."
        )
    return wirksam, Versandweg.POST


def freigeben(
    db: Session,
    auftrag: Auftrag,
    stammdaten: Stammdaten | None,
    benutzer: Benutzer,
    jetzt: datetime,
    *,
    sofort: bool = False,
) -> Versandauftrag:
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    wirksam, weg = empfaenger_und_weg(auftrag)
    termin = jetzt if sofort else geplanter_termin(auftrag, stammdaten, jetzt)

    if auftrag.status == AuftragStatus.ERFASST:
        # Rechnungsdatum = Versandtag: Zahlungsziel und Verzug beginnen mit dem Zugang.
        rechnung = erstelle_rechnung(
            auftrag, stammdaten, benutzer, termin.astimezone(ZEITZONE).date()
        )
        neu = True
    else:
        naechster_status(auftrag.status, Aktion.RECHNUNG_FREIGEBEN)  # wirft, wenn nicht erlaubt
        vorhandene = gueltige_rechnung(auftrag)
        if vorhandene is None:
            raise FachlicherFehler("Keine Rechnung zum Freigeben vorhanden.")
        rechnung = vorhandene
        neu = False

    betreff, text = texte(wirksam, rechnung, weg)
    va = Versandauftrag(
        weg=weg,
        empfaenger_email=rechnung.empfaenger_email if weg == Versandweg.EMAIL else None,
        geplant_fuer=termin,
        status=VersandStatus.GEPLANT,
        rechnung_bei_freigabe_erstellt=neu,
        betreff=betreff,
        text=text,
        benutzer_id=benutzer.id,
    )
    rechnung.versandauftraege.append(va)
    db.flush()  # ID für die Warteschlange
    if weg == Versandweg.EMAIL:
        db.add(VersandFaellig(versandauftrag_id=va.id, mandant_id=va.mandant_id, faellig_ab=termin))

    auftrag.status = naechster_status(auftrag.status, Aktion.RECHNUNG_FREIGEBEN)
    ziel = f"per E-Mail an {va.empfaenger_email}" if weg == Versandweg.EMAIL else "per Post"
    protokolliere(
        auftrag,
        benutzer,
        f"Rechnung {rechnung.nummer} freigegeben, Versand {ziel} am {_termin_text(termin)}",
    )
    return va


def abbrechen(db: Session, va: Versandauftrag, benutzer: Benutzer, heute: date) -> None:
    if va.status not in (VersandStatus.GEPLANT, VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR):
        raise FachlicherFehler("Dieser Versand lässt sich nicht mehr abbrechen.")
    rechnung = va.rechnung
    auftrag = rechnung.auftrag
    db.execute(delete(VersandFaellig).where(VersandFaellig.versandauftrag_id == va.id))
    va.status = VersandStatus.ABGEBROCHEN
    if va.rechnung_bei_freigabe_erstellt:
        auftrag.status = naechster_status(auftrag.status, Aktion.VERSAND_ABBRECHEN_MIT_STORNO)
        rechnung_stornieren(rechnung, "Versand vor dem Absenden abgebrochen", heute)
        protokolliere(
            auftrag, benutzer, f"Versand abgebrochen, Rechnung {rechnung.nummer} storniert"
        )
    else:
        auftrag.status = naechster_status(auftrag.status, Aktion.VERSAND_ABBRECHEN)
        protokolliere(auftrag, benutzer, f"Versand der Rechnung {rechnung.nummer} abgebrochen")


def erneut_versuchen(db: Session, va: Versandauftrag, benutzer: Benutzer, jetzt: datetime) -> None:
    if va.status not in (VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR):
        raise FachlicherFehler(
            "Nur fehlgeschlagene oder unklare Versände können wiederholt werden."
        )
    if va.weg != Versandweg.EMAIL:
        raise FachlicherFehler("Briefe werden über die Druckliste versendet.")
    va.status = VersandStatus.GEPLANT
    va.geplant_fuer = jetzt
    db.add(VersandFaellig(versandauftrag_id=va.id, mandant_id=va.mandant_id, faellig_ab=jetzt))
    protokolliere(
        va.rechnung.auftrag,
        benutzer,
        f"Versand der Rechnung {va.rechnung.nummer} wird erneut versucht",
    )


def versendet_pdf(va: Versandauftrag) -> bytes:
    """Was tatsächlich hinausgeht: Rechnung (E-Mail) bzw. Begleitschreiben + Rechnung (Post)."""
    if va.weg == Versandweg.POST:
        return brief_pdf(va.rechnung, va.text)
    return rechnung_pdf(va.rechnung)


def als_versendet_erfassen(
    db: Session,
    va: Versandauftrag,
    benutzer: Benutzer | None,
    jetzt: datetime,
    *,
    message_id: str | None = None,
    pdf: bytes | None = None,
) -> None:
    """Abschluss eines Versands – automatisch durch den Worker oder von Hand (Post, Klärung)."""
    if va.status not in (
        VersandStatus.GEPLANT,
        VersandStatus.IN_ARBEIT,
        VersandStatus.UNKLAR,
        VersandStatus.FEHLGESCHLAGEN,
    ):
        raise FachlicherFehler("Dieser Versand ist bereits abgeschlossen.")
    rechnung: Rechnung = va.rechnung
    auftrag = rechnung.auftrag
    db.execute(delete(VersandFaellig).where(VersandFaellig.versandauftrag_id == va.id))
    va.status = VersandStatus.GESENDET
    va.gesendet_am = jetzt
    va.message_id = message_id
    rechnung.versendet_am = jetzt
    rechnung.versandweg = va.weg
    rechnung.pdf_archiv = pdf if pdf is not None else versendet_pdf(va)
    auftrag.status = naechster_status(auftrag.status, Aktion.ALS_VERSENDET_ERFASSEN)
    ziel = f"per E-Mail an {va.empfaenger_email}" if va.weg == Versandweg.EMAIL else "per Post"
    protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} versendet {ziel}")
