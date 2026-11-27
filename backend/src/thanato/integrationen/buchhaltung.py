"""Buchhaltung (Port + Adapter, ADR 0001): Zahlungseingänge in Actual Budget buchen."""

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from thanato.domain.buchung import Teilbetrag

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Buchung:
    kennung: str
    """Eindeutig je Zahlung – verhindert Doppelbuchungen bei Wiederholungen."""
    datum: date
    konto: str
    empfaenger: str
    vermerk: str
    teile: list[Teilbetrag]


class BuchungFehler(Exception):
    """Verständliche Meldung für die Praxis, z. B. eine fehlende Kategorie."""


class Buchhaltung(Protocol):
    def buchen(self, buchung: Buchung) -> None:
        """Bucht – oder tut nichts, wenn es unter dieser Kennung schon eine Buchung gibt."""
        ...

    def pruefen(self, konto: str, kategorien: list[str]) -> list[str]:
        """Probleme mit Zugang, Konto oder Kategorien; leer = alles in Ordnung."""
        ...


@dataclass
class FakeBuchhaltung:
    """Für Tests und die öffentliche Demo: merkt sich Buchungen, statt sie zu verschicken."""

    gebucht: list[Buchung] = field(default_factory=list)
    vorhandene_kategorien: set[str] | None = None  # None = alle vorhanden
    fehler: Exception | None = None

    def _fehlende(self, kategorien: list[str]) -> list[str]:
        if self.vorhandene_kategorien is None:
            return []
        return [k for k in kategorien if k not in self.vorhandene_kategorien]

    def buchen(self, buchung: Buchung) -> None:
        if self.fehler:
            raise self.fehler
        if fehlend := self._fehlende([t.kategorie for t in buchung.teile]):
            raise BuchungFehler(f"Kategorie „{fehlend[0]}“ gibt es in Actual noch nicht.")
        if any(b.kennung == buchung.kennung for b in self.gebucht):
            return
        self.gebucht.append(buchung)

    def pruefen(self, konto: str, kategorien: list[str]) -> list[str]:
        return [f"Kategorie „{k}“ fehlt." for k in self._fehlende(kategorien)]


class ActualBuchhaltung:
    """Actual Budget über `actualpy`: lädt die Budget-Datei, bucht, synchronisiert."""

    def __init__(
        self, server_url: str, passwort: str, datei: str, datei_passwort: str | None = None
    ) -> None:
        self.server_url, self.passwort = server_url, passwort
        self.datei, self.datei_passwort = datei, datei_passwort

    def _verbindung(self) -> Any:
        from actual import Actual  # erst hier: die Bibliothek ist groß und nur im Worker nötig

        try:
            return Actual(
                base_url=self.server_url,
                password=self.passwort,
                file=self.datei,
                encryption_password=self.datei_passwort,
            )
        except Exception as e:
            raise BuchungFehler(f"Anmeldung bei Actual fehlgeschlagen: {e}") from e

    def buchen(self, buchung: Buchung) -> None:
        from actual.database import Transactions
        from actual.queries import create_splits, create_transaction, get_account, get_category
        from sqlmodel import select

        with self._verbindung() as actual:
            s = actual.session
            vorhanden = s.exec(
                select(Transactions).where(
                    Transactions.financial_id == buchung.kennung,
                    Transactions.tombstone == 0,
                )
            ).first()
            if vorhanden is not None:
                logger.info("Buchung %s gibt es in Actual schon", buchung.kennung)
                return
            konto = get_account(s, buchung.konto)
            if konto is None:
                raise BuchungFehler(f"Konto „{buchung.konto}“ gibt es in Actual nicht.")
            # Nicht über create_transaction auflösen lassen – das legt fehlende Kategorien an.
            kategorien = {}
            for t in buchung.teile:
                kategorie = get_category(s, t.kategorie)
                if kategorie is None:
                    raise BuchungFehler(f"Kategorie „{t.kategorie}“ gibt es in Actual noch nicht.")
                kategorien[t.kategorie] = kategorie

            if len(buchung.teile) == 1:
                [t] = buchung.teile
                create_transaction(
                    s,
                    buchung.datum,
                    konto,
                    buchung.empfaenger,
                    notes=buchung.vermerk,
                    category=kategorien[t.kategorie],
                    amount=t.betrag,
                    imported_id=buchung.kennung,
                )
            else:
                teile = [
                    create_transaction(
                        s,
                        buchung.datum,
                        konto,
                        buchung.empfaenger,
                        category=kategorien[t.kategorie],
                        amount=t.betrag,
                    )
                    for t in buchung.teile
                ]
                gesamt = create_splits(s, teile, notes=buchung.vermerk)
                gesamt.financial_id = buchung.kennung
            actual.commit()

    def pruefen(self, konto: str, kategorien: list[str]) -> list[str]:
        from actual.queries import get_account, get_category

        probleme: list[str] = []
        with self._verbindung() as actual:
            s = actual.session
            if get_account(s, konto) is None:
                probleme.append(f"Konto „{konto}“ gibt es in Actual nicht.")
            probleme += [
                f"Kategorie „{k}“ gibt es in Actual noch nicht."
                for k in kategorien
                if get_category(s, k) is None
            ]
        return probleme
