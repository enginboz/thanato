"""Freigabe und Versand von Rechnungen (ADR 0006). Committet nicht – das übernimmt der Aufrufer.

E-Mail: Die Freigabe erstellt (falls nötig) die Rechnung – Rechnungsdatum ist der geplante
Versandtag nach der Wartefrist. Der Worker (thanato.anwendung.worker) verschickt sie zum Termin.

Brief: Die Freigabe legt nur die Rechnungsnummer fest und stellt den Brief sofort in die
Druckliste. Die Rechnung entsteht erst beim Drucken – mit dem Drucktag als Rechnungsdatum –, denn
wann gedruckt wird, entscheidet die Praxis. Danach wird der Brief von Hand als versendet erfasst.

Wird ein Versand abgebrochen, bevor etwas hinausging, wird eine durch ihn entstandene Rechnung
verworfen (nicht storniert): Sie wurde nie ausgestellt, ihre Nummer wird wieder frei.
"""

from datetime import date, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere
from thanato.anwendung.empfaenger import WirksamerEmpfaenger, wirksamer_empfaenger
from thanato.anwendung.rechnungen import erstelle_rechnung, gueltige_rechnung, rechnung_entwurf
from thanato.anwendung.texte import texte
from thanato.domain.anschrift import adresse_oder_none, rechnungsnummer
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
from thanato.pdf import brief_pdf, rechnung_pdf, zusammenfuegen

OFFENE_STATUS = (
    VersandStatus.GEPLANT,
    VersandStatus.IN_ARBEIT,
    VersandStatus.FEHLGESCHLAGEN,
    VersandStatus.UNKLAR,
)


def _termin_text(termin: datetime) -> str:
    return termin.astimezone(ZEITZONE).strftime("%d.%m.%Y um %H:%M Uhr")


def offener_versand(auftrag: Auftrag) -> Versandauftrag | None:
    return next((v for v in auftrag.versandauftraege if v.status in OFFENE_STATUS), None)


def geplanter_termin(auftrag: Auftrag, stammdaten: Stammdaten, jetzt: datetime) -> datetime:
    """Versandtermin einer E-Mail nach Wartefrist (Briefe kommen sofort in die Druckliste)."""
    return versandtermin(
        auftrag.datum, stammdaten.versand_wartezeit_werktage, stammdaten.bundesland, jetzt
    )


def naechste_rechnungsnummer(auftrag: Auftrag) -> str:
    version = max((r.version for r in auftrag.rechnungen), default=0) + 1
    return rechnungsnummer(auftrag.nummer, version)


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
    neuer_status = naechster_status(auftrag.status, Aktion.RECHNUNG_FREIGEBEN)
    vorhandene = gueltige_rechnung(auftrag) if auftrag.status == AuftragStatus.ABGERECHNET else None
    if auftrag.status == AuftragStatus.ABGERECHNET and vorhandene is None:
        raise FachlicherFehler("Keine Rechnung zum Freigeben vorhanden.")

    rechnung: Rechnung | None
    if weg == Versandweg.EMAIL:
        termin = jetzt if sofort else geplanter_termin(auftrag, stammdaten, jetzt)
        # Rechnungsdatum = Versandtag: Zahlungsziel und Verzug beginnen mit dem Zugang.
        rechnung = vorhandene or erstelle_rechnung(
            auftrag, stammdaten, benutzer, termin.astimezone(ZEITZONE).date()
        )
        betreff, text = texte(wirksam, rechnung, weg)
        nummer = rechnung.nummer
    else:
        termin = jetzt  # Briefe kommen sofort in die Druckliste
        rechnung = vorhandene  # sonst entsteht sie beim Drucken
        nummer = rechnung.nummer if rechnung else naechste_rechnungsnummer(auftrag)
        # Vorläufiger Text für die Vorschau; beim Drucken mit aktuellem Stand festgelegt
        vorlage = rechnung or rechnung_entwurf(
            auftrag, stammdaten, jetzt.astimezone(ZEITZONE).date()
        )
        betreff, text = texte(wirksam, vorlage, weg)

    va = Versandauftrag(
        auftrag=auftrag,
        rechnung=rechnung,
        rechnungsnummer=nummer,
        weg=weg,
        empfaenger_email=wirksam.email if weg == Versandweg.EMAIL else None,
        geplant_fuer=termin,
        status=VersandStatus.GEPLANT,
        rechnung_bei_freigabe_erstellt=vorhandene is None,
        betreff=betreff,
        text=text,
        benutzer_id=benutzer.id,
    )
    db.add(va)
    db.flush()  # ID für die Warteschlange
    if weg == Versandweg.EMAIL:
        db.add(VersandFaellig(versandauftrag_id=va.id, mandant_id=va.mandant_id, faellig_ab=termin))
        ziel = f"Versand per E-Mail an {va.empfaenger_email} am {_termin_text(termin)}"
    else:
        ziel = "Brief liegt in der Druckliste"
    auftrag.status = neuer_status
    protokolliere(auftrag, benutzer, f"Rechnung {nummer} freigegeben, {ziel}")
    return va


def briefe_drucken(
    db: Session, vas: list[Versandauftrag], benutzer: Benutzer, jetzt: datetime
) -> bytes:
    """Sammel-PDF der Briefe. Beim ersten Druck entsteht die Rechnung – mit dem Drucktag als
    Rechnungsdatum und dem aktuellen Stand von Empfänger und Beträgen. Erneutes Drucken (z. B.
    nach einem Papierstau) verwendet dieselbe Rechnung."""
    heute = jetzt.astimezone(ZEITZONE).date()
    briefe: list[bytes] = []
    for va in vas:
        if va.weg != Versandweg.POST or va.status != VersandStatus.GEPLANT:
            raise FachlicherFehler(f"{va.rechnungsnummer} ist kein offener Brief.")
        auftrag = va.auftrag
        if va.rechnung is None:
            stammdaten = db.get(Stammdaten, auftrag.mandant_id)
            wirksam, weg = empfaenger_und_weg(auftrag)
            if weg != Versandweg.POST:
                raise FachlicherFehler(
                    f"{va.rechnungsnummer}: Der Empfänger hat inzwischen eine E-Mail-Adresse – "
                    "bitte den Versand abbrechen und neu freigeben."
                )
            rechnung = rechnung_entwurf(auftrag, stammdaten, heute)
            if (
                rechnung.nummer != va.rechnungsnummer
            ):  # pragma: no cover – Freigabe sperrt den Auftrag
                raise FachlicherFehler(f"Rechnungsnummer {va.rechnungsnummer} ist nicht mehr frei.")
            auftrag.rechnungen.append(rechnung)
            va.rechnung = rechnung
            va.betreff, va.text = texte(wirksam, rechnung, weg)
            protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} beim Drucken erstellt")
        if va.gedruckt_am is None:
            va.gedruckt_am = jetzt
            protokolliere(auftrag, benutzer, f"Brief mit Rechnung {va.rechnungsnummer} gedruckt")
        briefe.append(brief_pdf(va.rechnung, va.text))
    return zusammenfuegen(briefe)


def abbrechen(db: Session, va: Versandauftrag, benutzer: Benutzer, heute: date) -> None:
    if va.status not in (VersandStatus.GEPLANT, VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR):
        raise FachlicherFehler("Dieser Versand lässt sich nicht mehr abbrechen.")
    auftrag = va.auftrag
    db.execute(delete(VersandFaellig).where(VersandFaellig.versandauftrag_id == va.id))
    va.status = VersandStatus.ABGEBROCHEN

    if not va.rechnung_bei_freigabe_erstellt:
        auftrag.status = naechster_status(auftrag.status, Aktion.VERSAND_ABBRECHEN)
        protokolliere(auftrag, benutzer, f"Versand der Rechnung {va.rechnungsnummer} abgebrochen")
        return

    auftrag.status = naechster_status(auftrag.status, Aktion.VERSAND_ABBRECHEN_VERWERFEN)
    rechnung = va.rechnung
    if rechnung is None:
        protokolliere(auftrag, benutzer, "Versand abgebrochen (Brief war noch nicht gedruckt)")
        return
    # Nie versendet = nie ausgestellt: verwerfen statt stornieren, die Nummer wird wieder frei.
    va.rechnung = None
    auftrag.rechnungen.remove(rechnung)
    db.delete(rechnung)
    protokolliere(
        auftrag,
        benutzer,
        f"Versand abgebrochen, Rechnung {rechnung.nummer} vor dem Versand verworfen",
    )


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
        va.auftrag, benutzer, f"Versand der Rechnung {va.rechnungsnummer} wird erneut versucht"
    )


def versendet_pdf(va: Versandauftrag) -> bytes:
    """Was hinausgeht: Rechnung (E-Mail) bzw. Begleitschreiben + Rechnung (Brief)."""
    if va.rechnung is None:
        raise FachlicherFehler("Der Brief wurde noch nicht gedruckt.")
    if va.weg == Versandweg.POST:
        return brief_pdf(va.rechnung, va.text)
    return rechnung_pdf(va.rechnung)


def entwurf_pdf(va: Versandauftrag, stammdaten: Stammdaten | None, heute: date) -> bytes:
    """Brief vor dem ersten Druck – so, wie er heute gedruckt würde (mit Wasserzeichen)."""
    entwurf = rechnung_entwurf(va.auftrag, stammdaten, heute)
    wirksam, weg = empfaenger_und_weg(va.auftrag)
    _, text = texte(wirksam, entwurf, weg)
    return brief_pdf(entwurf, text, entwurf=True)


def als_versendet_erfassen(
    db: Session,
    va: Versandauftrag,
    benutzer: Benutzer | None,
    jetzt: datetime,
    *,
    message_id: str | None = None,
    pdf: bytes | None = None,
) -> None:
    """Abschluss eines Versands – automatisch durch den Worker oder von Hand (Brief, Klärung)."""
    if va.status not in OFFENE_STATUS:
        raise FachlicherFehler("Dieser Versand ist bereits abgeschlossen.")
    rechnung = va.rechnung
    if rechnung is None or (va.weg == Versandweg.POST and va.gedruckt_am is None):
        raise FachlicherFehler(f"{va.rechnungsnummer}: Bitte den Brief zuerst drucken.")
    auftrag = va.auftrag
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
