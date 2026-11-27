"""Abgleich eines Kontoauszugs (CSV der Bank) mit den offenen Rechnungen.

Format: `Datum;Name;Verwendungszweck;Auftragsart;Betrag (EUR);Saldo (EUR)`, Semikolon, Felder in
Anführungszeichen dürfen Zeilenumbrüche enthalten, Kodierung meist Windows-1252, Beträge deutsch
(„2.151,05“). Berücksichtigt werden nur Gutschriften (positiver Betrag).

Zuordnung je Gutschrift:
- **sicher:** Im Verwendungszweck stehen Rechnungsnummern, und der Betrag entspricht ihrer Summe
  (mehrere Nummern = Sammelzahlung).
- **vermutlich:** Nummern gefunden, aber der Betrag weicht ab – oder keine Nummer, aber genau eine
  offene Rechnung über genau diesen Betrag.
- **keine:** alles andere (andere Einnahmen, schon bezahlte Rechnungen, mehrdeutige Beträge).
"""

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from thanato.domain.anschrift import rechnungsnummer
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.geld import formatiere_euro

SPALTEN = ("Datum", "Name", "Verwendungszweck", "Auftragsart", "Betrag (EUR)", "Saldo (EUR)")


@dataclass(frozen=True)
class Bankzeile:
    datum: date
    name: str
    zweck: str
    art: str
    betrag: Decimal
    saldo: Decimal | None

    @property
    def schluessel(self) -> str:
        """Fingerabdruck – derselbe Umsatz in einem späteren Auszug ergibt denselben Wert."""
        roh = "|".join(
            [self.datum.isoformat(), self.name, self.zweck, str(self.betrag), str(self.saldo)]
        )
        return hashlib.sha256(roh.encode()).hexdigest()


def _betrag(text: str) -> Decimal:
    try:
        return Decimal(text.strip().replace(".", "").replace(",", "."))
    except InvalidOperation as e:
        raise FachlicherFehler(f"Unbekannter Betrag „{text}“ im Kontoauszug.") from e


def _text(roh: bytes) -> str:
    try:
        return roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        return roh.decode("cp1252")


def lese_csv(roh: bytes) -> list[Bankzeile]:
    """Alle Gutschriften des Auszugs. Wirft bei unbekanntem Format eine verständliche Meldung."""
    leser = csv.reader(io.StringIO(_text(roh), newline=""), delimiter=";", quotechar='"')
    kopf = next(leser, None)
    if kopf is None or tuple(k.strip() for k in kopf[: len(SPALTEN)]) != SPALTEN:
        raise FachlicherFehler(
            "Unbekanntes Format – erwartet wird der CSV-Export der Bank mit den Spalten "
            + "; ".join(SPALTEN)
            + "."
        )
    zeilen: list[Bankzeile] = []
    for werte in leser:
        if not any(w.strip() for w in werte):
            continue
        if len(werte) < len(SPALTEN):
            raise FachlicherFehler(f"Unvollständige Zeile im Kontoauszug: {';'.join(werte)[:60]}")
        try:
            datum = datetime.strptime(werte[0].strip(), "%d.%m.%Y").date()
        except ValueError as e:
            raise FachlicherFehler(f"Unbekanntes Datum „{werte[0]}“ im Kontoauszug.") from e
        betrag = _betrag(werte[4])
        if betrag <= 0:
            continue
        zeilen.append(
            Bankzeile(
                datum=datum,
                name=" ".join(werte[1].split()),
                zweck=" ".join(werte[2].split()),
                art=werte[3].strip(),
                betrag=betrag,
                saldo=_betrag(werte[5]) if werte[5].strip() else None,
            )
        )
    return zeilen


_NUMMER = re.compile(r"(?<![A-Za-z])LS[\s-]*0*(\d{2,6})(?:-(\d{1,2})(?!\d|\.\d))?", re.IGNORECASE)


def rechnungsnummern(zweck: str) -> list[str]:
    """Rechnungsnummern im Verwendungszweck, normalisiert (`LS 869` → `LS-0869`, `LS1337` →
    `LS-1337`, `LS-0612-2` bleibt). Ein Datum nach der Nummer („LS-1377- 21.10.26“) zählt nicht."""
    gefunden: list[str] = []
    for m in _NUMMER.finditer(zweck):
        nummer = rechnungsnummer(int(m.group(1)), int(m.group(2)) if m.group(2) else 1)
        if nummer not in gefunden:
            gefunden.append(nummer)
    return gefunden


@dataclass(frozen=True)
class Offen:
    rechnung_id: str
    nummer: str
    auftragsnummer: int
    summe: Decimal


class Treffer(StrEnum):
    SICHER = "sicher"
    VERMUTLICH = "vermutlich"
    KEINE = "keine"


@dataclass(frozen=True)
class Vorschlag:
    treffer: Treffer
    rechnungen: list[Offen] = field(default_factory=list)
    hinweis: str | None = None


def _auftragsnummer(nummer: str) -> int:
    return int(nummer.split("-")[1])


def zuordnen(zeile: Bankzeile, offene: list[Offen]) -> Vorschlag:
    nummern = rechnungsnummern(zeile.zweck)
    if nummern:
        gefunden: list[Offen] = []
        nicht_offen: list[str] = []
        for n in nummern:
            # Genau diese Nummer – sonst die offene Rechnung desselben Auftrags (nach Storno und
            # Neuausstellung zahlt jemand auf die alte Nummer)
            treffer = next((o for o in offene if o.nummer == n), None) or next(
                (o for o in offene if o.auftragsnummer == _auftragsnummer(n)), None
            )
            if treffer is None:
                nicht_offen.append(n)
            elif treffer not in gefunden:
                gefunden.append(treffer)
        if not gefunden:
            return Vorschlag(
                Treffer.KEINE, hinweis=f"{', '.join(nicht_offen)}: keine offene Rechnung"
            )
        summe = sum((o.summe for o in gefunden), Decimal("0"))
        hinweise = []
        if nicht_offen:
            hinweise.append(f"{', '.join(nicht_offen)}: keine offene Rechnung")
        if summe != zeile.betrag:
            hinweise.append(f"Betrag weicht von der Rechnungssumme ({formatiere_euro(summe)} €) ab")
        if hinweise:
            return Vorschlag(Treffer.VERMUTLICH, gefunden, "; ".join(hinweise))
        return Vorschlag(Treffer.SICHER, gefunden)

    gleicher_betrag = [o for o in offene if o.summe == zeile.betrag]
    if len(gleicher_betrag) == 1:
        return Vorschlag(
            Treffer.VERMUTLICH, gleicher_betrag, "Keine Rechnungsnummer – nur der Betrag passt"
        )
    if len(gleicher_betrag) > 1:
        return Vorschlag(
            Treffer.KEINE,
            hinweis=f"Keine Rechnungsnummer, {len(gleicher_betrag)} offene Rechnungen über diesen "
            "Betrag",
        )
    return Vorschlag(Treffer.KEINE)
