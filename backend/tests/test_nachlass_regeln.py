"""Rechnung an den Nachlass (Erben unbekannt) – reine Regeln."""

from datetime import date

from thanato.domain import nachlass
from thanato.domain.anschrift import Adresse

FALL = nachlass.Fall(
    verstorbene="Karl Exempel",
    geburtsdatum=date(1941, 3, 14),
    leichenschau=date(2025, 10, 31),
    wohnhaft="Musterstraße 1, 80331 München",
)


def test_anschrift_lautet_auf_den_nachlass() -> None:
    zeilen = nachlass.anschrift(
        FALL,
        "Amtsgericht München – Nachlassgericht",
        Adresse("Infanteriestraße", "5", "80097", "München"),
    )
    assert zeilen == [
        "Nachlass Karl Exempel (Erben unbekannt)",
        "c/o Amtsgericht München – Nachlassgericht",
        "Infanteriestraße 5",
        "80097 München",
    ]
    assert nachlass.ist_anschrift(zeilen)
    assert not nachlass.ist_anschrift(["Anna Beispiel", "Ahornweg 3", "80335 München"])
    assert not nachlass.ist_anschrift([])


def test_anschreiben() -> None:
    betreff, text = nachlass.anschreiben(FALL, "LS-1049", "210,84", "Dr. med. Erika Musterfrau")
    assert betreff == "Nachlass Karl Exempel, geb. 14.03.1941 – Bitte um Mitteilung der Erben"
    assert text == (
        "Sehr geehrte Damen und Herren,\n\n"
        "am 31.10.2025 führte ich bei Karl Exempel, geboren am 14.03.1941, zuletzt wohnhaft in "
        "Musterstraße 1, 80331 München, die ärztliche Leichenschau durch. Die Kosten der "
        "Leichenschau tragen die Erben bzw. die Bestattungspflichtigen; sie sind mir nicht "
        "bekannt.\n\n"
        "Ich bitte Sie daher, mir Namen und Anschriften der Erben mitzuteilen. Als Nachweis meines "
        "berechtigten Interesses füge ich meine Rechnung LS-1049 über 210,84 € bei. Alternativ "
        "bitte ich Sie, die Rechnung an die Erben bzw. einen Nachlasspfleger weiterzuleiten.\n\n"
        "Vielen Dank und freundliche Grüße\nDr. med. Erika Musterfrau"
    )


def test_anschreiben_ohne_bekannte_wohnanschrift() -> None:
    ohne = nachlass.Fall(FALL.verstorbene, FALL.geburtsdatum, FALL.leichenschau, None)
    _, text = nachlass.anschreiben(ohne, "LS-1049", "210,84", "Praxis")
    assert "geboren am 14.03.1941, die ärztliche Leichenschau durch" in text


def test_wiedervorlage_nach_drei_monaten() -> None:
    assert nachlass.wiedervorlage_am(date(2026, 12, 11)) == date(2027, 3, 11)
    assert nachlass.wiedervorlage_am(date(2026, 11, 30)) == date(2027, 2, 28)  # Monatsende
    assert nachlass.wiedervorlage_am(date(2027, 11, 30)) == date(2028, 2, 29)  # Schaltjahr
    assert nachlass.wiedervorlage_am(date(2026, 5, 31)) == date(2026, 8, 31)


def test_notiz_wird_erkannt() -> None:
    notiz = nachlass.notiz("Amtsgericht München – Nachlassgericht")
    assert notiz == "Antwort von Amtsgericht München – Nachlassgericht zu den Erben abwarten"
    assert nachlass.wartet(notiz)
    assert not nachlass.wartet("Rückruf Sohn")
    assert not nachlass.wartet(None)
