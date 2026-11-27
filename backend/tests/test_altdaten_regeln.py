from datetime import date

import pytest

from thanato.altdaten.regeln import (
    AlteRechnung,
    Betreuung,
    InstitutModus,
    Weg,
    Ziel,
    als_betreuung,
    auftragsziel,
    bereinigt,
    institut_modus,
    rechnungsplan,
    versandweg,
    zahlungsdatum,
)


def test_bereinigt() -> None:
    assert bereinigt("Bestattungen  Beispiel   GmbH ") == "Bestattungen Beispiel GmbH"
    assert bereinigt("   ") is None
    assert bereinigt(None) is None


@pytest.mark.parametrize(
    ("name", "erwartet"),
    [
        ("Vorbild, Petra", Betreuung("Petra", "Vorbild")),
        ("Muster-Exner, Anna Maria", Betreuung("Anna Maria", "Muster-Exner")),
        ("Anna Beispiel Betreuung", Betreuung(None, "Anna Beispiel Betreuung")),
        ("Bezirk Musterland, z.Hd. Frau Beispiel", None),
        ("Polizeiinspektion Musterstadt", None),
        ("Gemeinde Musterdorf", None),
        ("Seniorenheim Beispiel", None),
        ("Nur Ein Name", None),
    ],
)
def test_betreuung_erkennen(name: str, erwartet: Betreuung | None) -> None:
    assert als_betreuung(name) == erwartet


@pytest.mark.parametrize(
    ("anschreibbar", "modus", "erwartet"),
    [
        (False, "INSTITUT", InstitutModus.AN_ANGEHOERIGE),
        (False, "ANGEHOERIGE", InstitutModus.AN_ANGEHOERIGE),
        (True, "INSTITUT", InstitutModus.DIREKT),
        (None, "INSTITUT", InstitutModus.DIREKT),
        (True, "INSTITUT_WEITERLEITUNG", InstitutModus.WEITERLEITUNG),
        (True, "ANGEHOERIGE", InstitutModus.WEITERLEITUNG),
    ],
)
def test_institut_modus(anschreibbar: bool | None, modus: str, erwartet: InstitutModus) -> None:
    assert institut_modus(anschreibbar, modus) == erwartet


def test_zahlungsdatum_aus_dem_verlauf() -> None:
    verlauf = [
        "TB-Auftrag angelegt",
        "Zahlungseingang quittiert: 179.50 € am 03.02.2026 von Beispiel.",
        "Zahlungseingang quittiert: 20.00 € am 18.11.2026 von Beispiel.",
    ]
    assert zahlungsdatum(verlauf) == date(2026, 11, 18)
    assert zahlungsdatum(["TB-Auftrag angelegt"]) is None


def test_versandweg_je_version() -> None:
    verlauf = [
        "Rechnung Version 1 verschickt an Bestattungsinstitut (info@example.org)",
        "Rechnung v2 für Postversand erstellt",
        "Postalischer Versand an Angehörigen",
    ]
    assert versandweg(verlauf, 1) == Weg.EMAIL
    assert versandweg(verlauf, 2) == Weg.POST
    assert versandweg(["Postalischer Versand"], 3) == Weg.POST
    assert versandweg([], 1) == Weg.EMAIL


def _r(
    id: int, version: int, status: str, art: str = "ERSTRECHNUNG", versendet: bool = True
) -> AlteRechnung:
    return AlteRechnung(id, version, art, status, versendet)


def test_plan_bezahlt_mit_stornierter_vorversion() -> None:
    plan = rechnungsplan(869, [_r(1, 1, "PAID"), _r(2, 2, "CANCELED")])
    assert plan.gueltig is not None
    assert (plan.gueltig.rechnung_id, plan.gueltig.nummer, plan.gueltig.ziel) == (
        1,
        "LS-0869",
        Ziel.BEZAHLT,
    )
    assert [(s.rechnung_id, s.nummer) for s in plan.storniert] == [(2, "LS-0869-2")]


def test_plan_ueberholte_version_wird_storniert() -> None:
    """Version 1 ging an ein Institut, das sie abgelehnt hat; Version 2 wurde bezahlt."""
    plan = rechnungsplan(1337, [_r(1, 1, "SENT"), _r(2, 2, "PAID")])
    assert plan.gueltig is not None and plan.gueltig.nummer == "LS-1337"
    assert [s.nummer for s in plan.storniert] == ["LS-1337-1"]


def test_plan_bezahlte_mahnung() -> None:
    plan = rechnungsplan(
        1194, [_r(1, 1, "CANCELED"), _r(2, 2, "CANCELED"), _r(3, 3, "PAID", art="MAHNUNG")]
    )
    assert plan.gueltig is not None
    assert (plan.gueltig.rechnung_id, plan.gueltig.ziel) == (2, Ziel.BEZAHLT)
    assert [s.nummer for s in plan.storniert] == ["LS-1194-1"]
    assert plan.mahnungen == [3]


def test_plan_nie_versendete_werden_verworfen() -> None:
    plan = rechnungsplan(836, [_r(1, 1, "CANCELED"), _r(2, 2, "CREATED", versendet=False)])
    assert plan.gueltig is None
    assert plan.verworfen == [2]
    assert [s.nummer for s in plan.storniert] == ["LS-0836-1"]

    nur_storniert = rechnungsplan(5, [_r(1, 1, "CANCELED", versendet=False)])
    assert (nur_storniert.gueltig, nur_storniert.storniert, nur_storniert.verworfen) == (
        None,
        [],
        [1],
    )


def test_plan_offen() -> None:
    plan = rechnungsplan(1182, [_r(1, 1, "CANCELED"), _r(2, 2, "SENT")])
    assert plan.gueltig is not None
    assert (plan.gueltig.nummer, plan.gueltig.ziel) == ("LS-1182", Ziel.OFFEN)


@pytest.mark.parametrize(
    ("alt", "gueltig", "stelle", "erwartet"),
    [
        ("DONE", Ziel.BEZAHLT, False, ("bezahlt", False, None)),
        ("SENT", Ziel.OFFEN, False, ("versendet", False, None)),
        ("SENT", Ziel.OFFEN, True, ("versendet", True, None)),  # an eine Behörde
        ("WAIT", Ziel.OFFEN, False, ("versendet", True, date(2026, 2, 28))),
        ("WAIT", None, False, ("erfasst", False, date(2026, 2, 28))),
        ("TODO", None, False, ("erfasst", False, None)),
    ],
)
def test_auftragsziel(
    alt: str, gueltig: Ziel | None, stelle: bool, erwartet: tuple[str, bool, date | None]
) -> None:
    z = auftragsziel(alt, gueltig, date(2026, 2, 28), stelle)
    assert (z.status, z.mahnpause, z.wiedervorlage) == erwartet
