from datetime import date

import pytest

from thanato.domain.anfrage import Fall, anfragbar_ab, anfrage_mail, pruefe_freigabe
from thanato.domain.fehler import FachlicherFehler

FALL = Fall(date(2026, 11, 20), "Muster, Hans", date(1940, 1, 1), "Hauptstraße 1, 80331 München")


def test_anfragbar_nach_werktagen() -> None:
    assert anfragbar_ab(date(2026, 11, 20), 2, "BY") == date(2026, 11, 24)  # Fr → Di
    assert anfragbar_ab(date(2026, 12, 23), 2, "BY") == date(2026, 12, 28)  # über Weihnachten


def test_freigabe_an_das_institut_erst_nach_bestaetigung() -> None:
    for offen in ("offen", "angefragt"):
        with pytest.raises(FachlicherFehler, match="Beauftragung von Lindner"):
            pruefe_freigabe(offen, True, "Lindner")
    pruefe_freigabe("bestaetigt", True, "Lindner")
    pruefe_freigabe("nicht_erfragen", True, "Lindner")
    pruefe_freigabe("offen", False, "Lindner")  # Rechnung geht an die Angehörigen


def test_mail_einzahl_und_mehrzahl() -> None:
    eins = anfrage_mail([FALL], "Dr. Erika Musterfrau\nPraxisweg 1")
    assert eins.betreff == "Anfrage zur Beauftragung – Leichenschau"
    assert "eine Leichenschau bei der folgenden Person" in eins.text
    assert "20.11.2026 · Muster, Hans · 01.01.1940 · Hauptstraße 1, 80331 München" in eins.text
    assert eins.text.endswith("Dr. Erika Musterfrau\nPraxisweg 1")

    zwei = anfrage_mail([FALL, FALL], "Praxis")
    assert zwei.betreff.endswith("Leichenschauen")
    assert "für diese Todesfälle beauftragt" in zwei.text
    assert zwei.html.count("<tr>") == 3  # Kopf + 2 Fälle


def test_html_ist_maskiert() -> None:
    boese = Fall(date(2026, 1, 1), "<script>x</script>", date(1940, 1, 1), "A & B")
    mail = anfrage_mail([boese], "Praxis <Test>")
    assert "<script>" not in mail.html
    assert "&lt;script&gt;" in mail.html and "A &amp; B" in mail.html


def test_ohne_faelle() -> None:
    with pytest.raises(FachlicherFehler):
        anfrage_mail([], "Praxis")
