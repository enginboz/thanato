import pytest

from thanato.domain.anlage import MAX_GROESSE, art_erkennen, dateiname, pruefe_groesse
from thanato.domain.fehler import FachlicherFehler


@pytest.mark.parametrize(
    ("inhalt", "art"),
    [
        (b"%PDF-1.7\n...", "pdf"),
        (b"\x89PNG\r\n\x1a\n....", "png"),
        (b"\xff\xd8\xff\xe0....", "jpeg"),
        (b"GIF89a....", "gif"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "webp"),
        (b"Received: from mail.example.org\r\nSubject: Absage", "datei"),  # .eml
        (b"<svg onload=alert(1)>", "datei"),
        (b"<html><script>", "datei"),
    ],
)
def test_art_am_inhalt(inhalt: bytes, art: str) -> None:
    assert art_erkennen(inhalt) == art


def test_groesse() -> None:
    pruefe_groesse(1)
    pruefe_groesse(MAX_GROESSE)
    for falsch in (0, MAX_GROESSE + 1):
        with pytest.raises(FachlicherFehler):
            pruefe_groesse(falsch)


@pytest.mark.parametrize(
    ("roh", "name"),
    [
        ("Schreiben Betreuerin.pdf", "Schreiben Betreuerin.pdf"),
        ("C:\\\\Users\\\\x\\\\Absage.eml", "Absage.eml"),
        ("../../etc/passwd", "passwd"),
        ("Zeile\nUmbruch\t.pdf", "ZeileUmbruch.pdf"),
        ("   ", "Anlage"),
        ("a" * 300 + ".pdf", "a" * 251 + ".pdf"),
    ],
)
def test_dateiname(roh: str, name: str) -> None:
    assert dateiname(roh) == name
