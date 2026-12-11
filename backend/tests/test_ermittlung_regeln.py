"""Mailtext der Anfrage zum beauftragten Bestattungsinstitut (domain/ermittlung.py)."""

from datetime import date

from thanato.domain.ermittlung import Verstorbene, ermittlung_mail, notiz, wartet

PERSON = Verstorbene("Hans", "Beispiel", date(1941, 3, 14))


def test_text_wie_bisher() -> None:
    mail = ermittlung_mail(
        date(2026, 10, 2), PERSON, "Kastanienring 55, 80331 München", None, "Dr. Erika Musterfrau"
    )
    assert mail.betreff == (
        "Anfrage: zuständiges Bestattungsinstitut (Leichenschau vom 02.10.2026)"
    )
    assert mail.text == (
        "Sehr geehrte Damen und Herren,\n\n"
        "am 02.10.2026 führte ich eine Leichenschau bei Hans Beispiel (* 14.03.1941) durch. "
        "Einsatzort: Kastanienring 55, 80331 München.\n\n"
        "Könnten Sie mir bitte das zuständige Bestattungsinstitut mitteilen?\n\n"
        "Vielen Dank und freundliche Grüße\nDr. Erika Musterfrau"
    )


def test_abweichende_meldeadresse_und_html() -> None:
    mail = ermittlung_mail(
        date(2026, 10, 2), PERSON, "Klinik <A>, 80331 München", "Ahornweg 3, 80335 München", "X"
    )
    assert "Einsatzort: Klinik <A>, 80331 München; Meldeadresse: Ahornweg 3" in mail.text
    assert "Klinik &lt;A&gt;" in mail.html and "<A>" not in mail.html


def test_wartet_auf_antwort() -> None:
    assert wartet(notiz("Städtische Friedhöfe München"))
    assert not wartet("Antwort von Denk zur Beauftragung abwarten")
    assert not wartet(None)
