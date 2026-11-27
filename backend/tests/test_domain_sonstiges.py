from datetime import date
from decimal import Decimal

import pytest

from thanato.domain.anschrift import (
    Adresse,
    Geschlecht,
    anschrift_organisation,
    anschrift_person,
    bezeichnung_verstorbene,
    rechnungsnummer,
)
from thanato.domain.fehler import FachlicherFehler
from thanato.domain.feiertage import ist_feiertag
from thanato.domain.geld import formatiere_euro
from thanato.domain.status import Aktion, AuftragStatus, erlaubte_aktionen, naechster_status

ADRESSE = Adresse("Hauptstraße", "4a", "80331", "München")


def test_statusmaschine_normaler_ablauf_mit_versand() -> None:
    status = AuftragStatus.ERFASST
    for aktion, erwartet in [
        (Aktion.RECHNUNG_FREIGEBEN, AuftragStatus.FREIGEGEBEN),
        (Aktion.ALS_VERSENDET_ERFASSEN, AuftragStatus.VERSENDET),
        (Aktion.ZAHLUNG_ERFASSEN, AuftragStatus.BEZAHLT),
    ]:
        status = naechster_status(status, aktion)
        assert status == erwartet


def test_manuelle_rechnung_ohne_versand_bleibt_moeglich() -> None:
    status = naechster_status(AuftragStatus.ERFASST, Aktion.RECHNUNG_ERSTELLEN)
    assert naechster_status(status, Aktion.ZAHLUNG_ERFASSEN) == AuftragStatus.BEZAHLT


@pytest.mark.parametrize(
    ("aktion", "ziel"),
    [
        (Aktion.VERSAND_ABBRECHEN, AuftragStatus.ABGERECHNET),
        (Aktion.VERSAND_ABBRECHEN_VERWERFEN, AuftragStatus.ERFASST),
    ],
)
def test_versand_abbrechen(aktion: Aktion, ziel: AuftragStatus) -> None:
    assert naechster_status(AuftragStatus.FREIGEGEBEN, aktion) == ziel


@pytest.mark.parametrize(
    ("status", "aktion"),
    [
        (AuftragStatus.ERFASST, Aktion.ZAHLUNG_ERFASSEN),
        (AuftragStatus.ABGERECHNET, Aktion.RECHNUNG_ERSTELLEN),
        (AuftragStatus.FREIGEGEBEN, Aktion.ZAHLUNG_ERFASSEN),  # erst versenden oder abbrechen
        (AuftragStatus.FREIGEGEBEN, Aktion.RECHNUNG_STORNIEREN),  # dafür gibt es „abbrechen“
        (AuftragStatus.BEZAHLT, Aktion.RECHNUNG_STORNIEREN),
    ],
)
def test_unerlaubte_uebergaenge(status: AuftragStatus, aktion: Aktion) -> None:
    with pytest.raises(FachlicherFehler, match="nicht möglich"):
        naechster_status(status, aktion)


def test_erlaubte_aktionen() -> None:
    assert erlaubte_aktionen(AuftragStatus.BEZAHLT) == []
    assert set(erlaubte_aktionen(AuftragStatus.ERFASST)) == {
        Aktion.RECHNUNG_ERSTELLEN,
        Aktion.RECHNUNG_FREIGEBEN,
    }


def test_anschrift_person() -> None:
    assert anschrift_person("Anna", "Müller", ADRESSE, None) == [
        "Anna Müller", "Hauptstraße 4a", "80331 München",
    ]  # fmt: skip
    assert anschrift_person(None, "Müller", None, "a@example.org") == ["Müller", "a@example.org"]
    assert anschrift_person("Anna", "Müller", None, None)[-1] == "Adresse unbekannt"


def test_anschrift_organisation_mit_weiterleitung() -> None:
    zeilen = anschrift_organisation(
        "Bestattungen Beispiel", ADRESSE, None, "Zur Weiterleitung an die Angehörigen"
    )
    assert zeilen[0] == "Zur Weiterleitung an die Angehörigen"
    assert zeilen[1] == "Bestattungen Beispiel"


def test_bezeichnung_verstorbene() -> None:
    assert bezeichnung_verstorbene(Geschlecht.MAENNLICH) == "Verstorbener"
    assert bezeichnung_verstorbene(Geschlecht.WEIBLICH) == "Verstorbene"
    assert bezeichnung_verstorbene(Geschlecht.UNBEKANNT) == "Verstorbene Person"


def test_rechnungsnummer() -> None:
    assert rechnungsnummer(42, 1) == "LS-0042"
    assert rechnungsnummer(1047, 2) == "LS-1047-2"


def test_feiertage_bayern() -> None:
    assert ist_feiertag(date(2026, 1, 6), "BY")  # Heilige Drei Könige
    assert not ist_feiertag(date(2026, 1, 6), "NW")
    assert not ist_feiertag(date(2026, 3, 10), "BY")


def test_euro_format() -> None:
    assert formatiere_euro(Decimal("1234.5")) == "1.234,50"
    assert formatiere_euro(Decimal("0.005")) == "0,01"
