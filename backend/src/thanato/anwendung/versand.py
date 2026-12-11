"""Freigabe und Versand von Rechnungen (ADR 0006). Committet nicht – das übernimmt der Aufrufer.

E-Mail: Die Freigabe erstellt (falls nötig) die Rechnung – Rechnungsdatum ist der geplante
Versandtag nach der Wartefrist. Der Worker (thanato.anwendung.worker) verschickt sie zum Termin.

Brief: Die Freigabe legt nur die Rechnungsnummer fest und stellt den Brief sofort in die
Druckliste. Die Rechnung entsteht erst beim Drucken – mit dem Drucktag als Rechnungsdatum –, denn
wann gedruckt wird, entscheidet die Praxis. Danach wird der Brief von Hand als versendet erfasst.

Wird ein Versand abgebrochen, bevor etwas hinausging, wird eine durch ihn entstandene Rechnung
verworfen (nicht storniert): Sie wurde nie ausgestellt, ihre Nummer wird wieder frei.

Zahlungserinnerungen und Mahnungen (anwendung.mahnwesen) laufen über denselben Weg: Versandauftrag
mit `mahnstufe`. Sie ändern weder Rechnung noch Auftragsstatus.
"""

from datetime import date, datetime, time

from sqlalchemy import delete
from sqlalchemy.orm import Session

from thanato.anwendung.auftraege import protokolliere, wiedervorlage_setzen
from thanato.anwendung.empfaenger import (
    WirksamerEmpfaenger,
    pruefe_beauftragung,
    wirksamer_empfaenger,
)
from thanato.anwendung.rechnungen import erstelle_rechnung, gueltige_rechnung, rechnung_entwurf
from thanato.anwendung.texte import mahntexte, texte
from thanato.domain import nachlass
from thanato.domain.anschrift import adresse_oder_none, rechnungsnummer
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.mahnwesen import Mahnstufe, frist
from thanato.domain.status import Aktion, AuftragStatus, naechster_status
from thanato.domain.versandtermin import ZEITZONE, pruefe_selbstversand, versandtermin
from thanato.domain.wiedervorlage import Wiedervorlage
from thanato.domain.zahlungsziel import Zustellweg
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
from thanato.pdf import brief_pdf, mahnbrief_pdf, rechnung_dokument, zusammenfuegen

OFFENE_STATUS = (
    VersandStatus.GEPLANT,
    VersandStatus.IN_ARBEIT,
    VersandStatus.FEHLGESCHLAGEN,
    VersandStatus.UNKLAR,
)


def _termin_text(termin: datetime) -> str:
    return termin.astimezone(ZEITZONE).strftime("%d.%m.%Y um %H:%M Uhr")


def bezeichnung(va: Versandauftrag) -> str:
    """„Rechnung LS-1001“ bzw. „Zahlungserinnerung zu LS-1001“ – für Verlauf und Meldungen."""
    if va.mahnstufe is None:
        return f"Rechnung {va.rechnungsnummer}"
    return f"{Mahnstufe(va.mahnstufe).bezeichnung} zu {va.rechnungsnummer}"


def gesendete_mahnungen(rechnung: Rechnung) -> list[Versandauftrag]:
    return sorted(
        (
            v
            for v in rechnung.versandauftraege
            if v.mahnstufe is not None and v.status == VersandStatus.GESENDET
        ),
        key=lambda v: v.mahnstufe or 0,
    )


def mahnschreiben_festlegen(
    va: Versandauftrag,
    rechnung: Rechnung,
    wirksam: WirksamerEmpfaenger,
    versandtag: date,
    frist_tage: int,
) -> None:
    """Frist, Anschrift, Betreff und Text eines Mahnschreibens – bei E-Mails bei der Freigabe,
    bei Briefen (erneut) beim ersten Druck, denn die Frist hängt am Versandtag."""
    if va.mahnstufe is None:
        raise ValueError("Kein Mahnschreiben")
    stufe = Mahnstufe(va.mahnstufe)
    va.frist = frist(versandtag, Zustellweg(va.weg.value), frist_tage)
    va.empfaenger_zeilen = wirksam.anschrift()
    erinnerung = next(
        (m for m in gesendete_mahnungen(rechnung) if m.mahnstufe == Mahnstufe.ZAHLUNGSERINNERUNG),
        None,
    )
    erinnert_am = (
        erinnerung.gesendet_am.astimezone(ZEITZONE).date()
        if erinnerung and erinnerung.gesendet_am
        else None
    )
    va.betreff, va.text = mahntexte(wirksam, rechnung, stufe, va.frist, va.weg, erinnert_am)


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
    pruefe_beauftragung(auftrag)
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
        if va.mahnstufe is not None:
            if va.rechnung is None:  # pragma: no cover – Mahnungen gibt es nur zu Rechnungen
                raise FachlicherFehler("Mahnschreiben ohne Rechnung")
            if va.gedruckt_am is None:
                stammdaten = db.get(Stammdaten, auftrag.mandant_id)
                wirksam, weg = empfaenger_und_weg(auftrag)
                if weg != Versandweg.POST:
                    raise FachlicherFehler(
                        f"{bezeichnung(va)}: Der Empfänger hat inzwischen eine E-Mail-Adresse – "
                        "bitte abbrechen und neu freigeben."
                    )
                frist_tage = stammdaten.mahnfrist_tage if stammdaten else 14
                mahnschreiben_festlegen(va, va.rechnung, wirksam, heute, frist_tage)
                va.gedruckt_am = jetzt
                protokolliere(auftrag, benutzer, f"{bezeichnung(va)} gedruckt")
            briefe.append(mahnbrief_versand_pdf(va))
            continue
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
        briefe.append(begleitbrief_pdf(va.rechnung, va.betreff, va.text))
    return zusammenfuegen(briefe)


def abbrechen(db: Session, va: Versandauftrag, benutzer: Benutzer, heute: date) -> None:
    if va.status not in (VersandStatus.GEPLANT, VersandStatus.FEHLGESCHLAGEN, VersandStatus.UNKLAR):
        raise FachlicherFehler("Dieser Versand lässt sich nicht mehr abbrechen.")
    auftrag = va.auftrag
    db.execute(delete(VersandFaellig).where(VersandFaellig.versandauftrag_id == va.id))
    va.status = VersandStatus.ABGEBROCHEN

    if va.mahnstufe is not None:
        protokolliere(auftrag, benutzer, f"{bezeichnung(va)} abgebrochen")
        return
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
    protokolliere(va.auftrag, benutzer, f"Versand: {bezeichnung(va)} wird erneut versucht")


def mahnbrief_versand_pdf(va: Versandauftrag, *, entwurf: bool = False) -> bytes:
    if va.rechnung is None or va.empfaenger_zeilen is None:  # pragma: no cover
        raise FachlicherFehler("Mahnschreiben unvollständig")
    tag = va.gedruckt_am or va.geplant_fuer
    return mahnbrief_pdf(
        va.rechnung,
        va.text,
        titel=va.betreff,
        datum=tag.astimezone(ZEITZONE).date(),
        empfaenger=va.empfaenger_zeilen,
        entwurf=entwurf,
    )


def versendet_pdf(va: Versandauftrag) -> bytes:
    """Was hinausgeht: Rechnung (E-Mail) bzw. Begleitschreiben + Rechnung (Brief). Bei
    Mahnschreiben per E-Mail steht der Text in der Mail, angehängt ist die Rechnung – bei
    übernommenen Rechnungen das Mahnschreiben samt Original, weil nur das Schreiben die aktuelle
    Bankverbindung trägt."""
    if va.rechnung is None:
        raise FachlicherFehler("Der Brief wurde noch nicht gedruckt.")
    if va.mahnstufe is not None and va.weg == Versandweg.POST:
        return mahnbrief_versand_pdf(va, entwurf=va.gedruckt_am is None)
    if va.mahnstufe is not None and va.rechnung.uebernommen:
        return mahnbrief_versand_pdf(va)
    if va.weg == Versandweg.POST:
        return begleitbrief_pdf(va.rechnung, va.betreff, va.text)
    return rechnung_dokument(va.rechnung)


def entwurf_pdf(va: Versandauftrag, stammdaten: Stammdaten | None, heute: date) -> bytes:
    """Brief vor dem ersten Druck – so, wie er heute gedruckt würde (mit Wasserzeichen)."""
    entwurf = rechnung_entwurf(va.auftrag, stammdaten, heute)
    wirksam, weg = empfaenger_und_weg(va.auftrag)
    betreff, text = texte(wirksam, entwurf, weg)
    return begleitbrief_pdf(entwurf, betreff, text, entwurf=True)


def begleitbrief_pdf(
    rechnung: Rechnung, betreff: str, text: str, *, entwurf: bool = False
) -> bytes:
    """Briefe an den Nachlass (über das Gericht) tragen einen sichtbaren Betreff – die übrigen
    Begleitschreiben bleiben, wie sie sind."""
    sichtbar = betreff if nachlass.ist_anschrift(rechnung.empfaenger_zeilen) else None
    return brief_pdf(rechnung, text, betreff=sichtbar, entwurf=entwurf)


def selbst_verschickt_erfassen(
    auftrag: Auftrag,
    benutzer: Benutzer,
    am: date,
    weg: Versandweg,
    notiz: str | None,
    heute: date,
) -> None:
    """Eine schon erstellte Rechnung hat die Praxis selbst verschickt (z. B. mit eigener E-Mail).
    Thanato sendet nichts: kein Versandauftrag, nur Datum, Weg und PDF an der Rechnung."""
    rechnung = gueltige_rechnung(auftrag)
    if auftrag.status != AuftragStatus.ABGERECHNET or rechnung is None:
        raise FachlicherFehler(
            "Nur eine erstellte, noch nicht freigegebene Rechnung lässt sich als selbst verschickt "
            "erfassen."
        )
    pruefe_beauftragung(auftrag)
    pruefe_selbstversand(am, rechnung.rechnungsdatum, heute)
    rechnung.versendet_am = datetime.combine(am, time(12), tzinfo=ZEITZONE)  # zählt nur der Tag
    rechnung.versandweg = weg
    rechnung.pdf_archiv = rechnung_dokument(rechnung)
    auftrag.status = naechster_status(auftrag.status, Aktion.ALS_VERSENDET_ERFASSEN)
    wie = "per E-Mail" if weg == Versandweg.EMAIL else "per Post"
    protokolliere(
        auftrag,
        benutzer,
        f"Rechnung {rechnung.nummer} selbst verschickt am {am:%d.%m.%Y} {wie}"
        + (f": {notiz}" if notiz else ""),
    )
    _nachlass_wiedervorlage(auftrag, benutzer, am, heute)


def _nachlass_wiedervorlage(
    auftrag: Auftrag, benutzer: Benutzer | None, versandtag: date, heute: date
) -> None:
    """Rechnung an den Nachlass: Statt zu mahnen, nach drei Monaten beim Gericht nachhaken."""
    w = wirksamer_empfaenger(auftrag)
    if w is None or w.nachlassfall is None:
        return
    am = max(nachlass.wiedervorlage_am(versandtag), heute)
    neu = Wiedervorlage(am, nachlass.notiz(w.kontakt_name))
    wiedervorlage_setzen(auftrag, benutzer, neu, None, heute)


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
    ziel = f"per E-Mail an {va.empfaenger_email}" if va.weg == Versandweg.EMAIL else "per Post"
    if va.mahnstufe is not None:
        va.pdf_archiv = pdf if pdf is not None else versendet_pdf(va)
        protokolliere(auftrag, benutzer, f"{bezeichnung(va)} versendet {ziel}")
        return
    rechnung.versendet_am = jetzt
    rechnung.versandweg = va.weg
    rechnung.pdf_archiv = pdf if pdf is not None else versendet_pdf(va)
    auftrag.status = naechster_status(auftrag.status, Aktion.ALS_VERSENDET_ERFASSEN)
    protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} versendet {ziel}")
    heute = jetzt.astimezone(ZEITZONE).date()
    _nachlass_wiedervorlage(auftrag, benutzer, heute, heute)
