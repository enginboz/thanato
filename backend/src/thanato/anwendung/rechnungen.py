"""Rechnungen erstellen, bezahlen, stornieren. Committet nicht – das übernimmt die API-Schicht."""

from datetime import date
from decimal import Decimal
from typing import Any

from thanato.anwendung.auftraege import protokolliere, wiedervorlage_setzen
from thanato.anwendung.empfaenger import pruefe_beauftragung, wirksamer_empfaenger
from thanato.domain.anschrift import Geschlecht, bezeichnung_verstorbene, rechnungsnummer
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.feiertage import ist_feiertag
from thanato.domain.gebuehren import (
    Gebuehrenordnung,
    Leistungsfall,
    Position,
    berechne_positionen,
    gebuehrenordnung_fuer,
    summe,
)
from thanato.domain.geld import formatiere_euro
from thanato.domain.iban import formatiere_iban
from thanato.domain.status import Aktion, naechster_status
from thanato.models import (
    Auftrag,
    Benutzer,
    Rechnung,
    Rechnungsposition,
    RechnungStatus,
    Stammdaten,
)


def berechne(
    auftrag: Auftrag, stammdaten: Stammdaten, fahrtkosten_abweichend: Decimal | None = None
) -> tuple[Gebuehrenordnung, list[Position]]:
    if auftrag.fahrstrecke_km is None:
        raise FachlicherFehler("Die Fahrstrecke fehlt noch. Bitte berechnen oder eintragen.")
    fall = Leistungsfall(
        datum=auftrag.datum,
        uhrzeit=auftrag.uhrzeit,
        fahrstrecke_km=auftrag.fahrstrecke_km,
        besondere_umstaende=auftrag.besondere_umstaende,
        ist_feiertag=ist_feiertag(auftrag.datum, stammdaten.bundesland),
    )
    ordnung = gebuehrenordnung_fuer(auftrag.datum)
    return ordnung, berechne_positionen(fall, ordnung, fahrtkosten_abweichend)


def empfaenger(auftrag: Auftrag) -> tuple[list[str], str | None]:
    """Anschriftzeilen und E-Mail-Adresse des wirksamen Rechnungsempfängers."""
    wirksam = wirksamer_empfaenger(auftrag)
    if wirksam is None:
        raise FachlicherFehler(
            "Es gibt noch keinen Rechnungsempfänger: Bitte ein Institut zuordnen, das Rechnungen "
            "annimmt, eine Angehörige mit E-Mail- oder Postanschrift erfassen oder den Empfänger "
            "von Hand wählen."
        )
    return wirksam.anschrift(), wirksam.email


def praxis_schnappschuss(s: Stammdaten) -> dict[str, Any]:
    return {
        "praxisname": s.praxisname,
        "berufsbezeichnung": s.berufsbezeichnung,
        "zusatz": s.zusatz,
        "adresse": f"{s.strasse} {s.hausnummer}, {s.plz} {s.ort}",
        "telefon": s.telefon,
        "email": s.email,
        "iban": formatiere_iban(s.iban),
        "kontoinhaber": s.kontoinhaber or s.praxisname,
        "bic": s.bic,
        "steuernummer": s.steuernummer,
    }


def leistung_schnappschuss(a: Auftrag) -> dict[str, Any]:
    return {
        "auftragsnummer": a.nummer,
        "datum": a.datum.isoformat(),
        "uhrzeit": a.uhrzeit.strftime("%H:%M"),
        "fahrstrecke_km": a.fahrstrecke_km,
        "verstorbene_bezeichnung": bezeichnung_verstorbene(Geschlecht(a.verstorbene_geschlecht)),
        "verstorbene_name": f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
        "verstorbene_geburtsdatum": a.verstorbene_geburtsdatum.isoformat(),
    }


def rechnung_entwurf(
    auftrag: Auftrag,
    stammdaten: Stammdaten | None,
    rechnungsdatum: date,
    fahrtkosten_abweichend: Decimal | None = None,
) -> Rechnung:
    """Baut eine Rechnung, ohne sie dem Auftrag hinzuzufügen – für Vorschau und Erstellung."""
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen.")
    if rechnungsdatum < auftrag.datum:
        raise FachlicherFehler("Das Rechnungsdatum liegt vor dem Tag der Leichenschau.")
    zeilen, email = empfaenger(auftrag)
    ordnung, positionen = berechne(auftrag, stammdaten, fahrtkosten_abweichend)
    version = max((r.version for r in auftrag.rechnungen), default=0) + 1
    return Rechnung(
        version=version,
        nummer=rechnungsnummer(auftrag.nummer, version),
        rechnungsdatum=rechnungsdatum,
        gebuehrenordnung=ordnung.kennung,
        summe=summe(positionen),
        status=RechnungStatus.OFFEN,
        empfaenger_zeilen=zeilen,
        empfaenger_email=email,
        praxis=praxis_schnappschuss(stammdaten),
        leistung=leistung_schnappschuss(auftrag),
        positionen=[
            Rechnungsposition(
                reihenfolge=i, kurz=p.kurz, beschreibung=p.beschreibung, betrag=p.betrag
            )
            for i, p in enumerate(positionen, start=1)
        ],
    )


def erstelle_rechnung(
    auftrag: Auftrag,
    stammdaten: Stammdaten | None,
    benutzer: Benutzer,
    rechnungsdatum: date,
    fahrtkosten_abweichend: Decimal | None = None,
) -> Rechnung:
    neuer_status = naechster_status(auftrag.status, Aktion.RECHNUNG_ERSTELLEN)
    pruefe_beauftragung(auftrag)
    rechnung = rechnung_entwurf(auftrag, stammdaten, rechnungsdatum, fahrtkosten_abweichend)
    auftrag.rechnungen.append(rechnung)
    auftrag.status = neuer_status
    protokolliere(
        auftrag,
        benutzer,
        f"Rechnung {rechnung.nummer} erstellt ({formatiere_euro(rechnung.summe)} €)",
    )
    return rechnung


def gueltige_rechnung(auftrag: Auftrag) -> Rechnung | None:
    return next(
        (r for r in reversed(auftrag.rechnungen) if r.status != RechnungStatus.STORNIERT), None
    )


def markiere_bezahlt(rechnung: Rechnung, benutzer: Benutzer | None, am: date) -> None:
    # Auch ausgebuchte Rechnungen: Zahlt doch noch jemand, wird das erfasst.
    if rechnung.status not in (RechnungStatus.OFFEN, RechnungStatus.AUSGEBUCHT):
        raise FachlicherFehler(f"Rechnung {rechnung.nummer} ist nicht offen.")
    auftrag = rechnung.auftrag
    auftrag.status = naechster_status(auftrag.status, Aktion.ZAHLUNG_ERFASSEN)
    rechnung.status = RechnungStatus.BEZAHLT
    rechnung.bezahlt_am = am
    protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} bezahlt am {am:%d.%m.%Y}")
    if auftrag.wiedervorlage_am is not None:
        # Mit dem Zahlungseingang ist der Fall erledigt – nachzufragen gibt es nichts mehr.
        wiedervorlage_setzen(auftrag, benutzer, None, "Zahlung eingegangen", am)


def rechnung_stornieren(rechnung: Rechnung, grund: str, am: date) -> None:
    """Nur die Rechnung – den Statuswechsel des Auftrags verantwortet der Aufrufer."""
    if rechnung.status != RechnungStatus.OFFEN:
        raise FachlicherFehler("Nur offene Rechnungen können storniert werden.")
    rechnung.status = RechnungStatus.STORNIERT
    rechnung.storniert_am = am
    rechnung.storno_grund = grund


def storniere(rechnung: Rechnung, benutzer: Benutzer, grund: str, am: date) -> None:
    auftrag = rechnung.auftrag
    neuer_status = naechster_status(auftrag.status, Aktion.RECHNUNG_STORNIEREN)
    rechnung_stornieren(rechnung, grund, am)
    auftrag.status = neuer_status
    protokolliere(auftrag, benutzer, f"Rechnung {rechnung.nummer} storniert: {grund}")
