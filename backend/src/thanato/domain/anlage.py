"""Anlagen: Dateien zum Auftrag.

Im Browser geöffnet werden nur Dateien, die sich am Inhalt eindeutig als PDF oder Rasterbild
erkennen lassen – nicht an Endung oder angegebenem Typ, die sich beliebig setzen lassen. Alles
andere (E-Mails als .eml, Office-Dateien, SVG, HTML …) wird nur heruntergeladen, damit keine
fremden Inhalte im Fenster der Anwendung ausgeführt werden.
"""

import re
import unicodedata

from thanato.domain.fehler import FachlicherFehler

MAX_GROESSE = 20 * 1024 * 1024

MEDIENTYP = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}


def art_erkennen(inhalt: bytes) -> str:
    if inhalt.startswith(b"%PDF-"):
        return "pdf"
    if inhalt.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if inhalt.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if inhalt[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if inhalt[:4] == b"RIFF" and inhalt[8:12] == b"WEBP":
        return "webp"
    return "datei"


def pruefe_groesse(groesse: int) -> None:
    if groesse == 0:
        raise FachlicherFehler("Die Datei ist leer.")
    if groesse > MAX_GROESSE:
        raise FachlicherFehler("Die Datei ist zu groß (höchstens 20 MB).")


def dateiname(roh: str) -> str:
    """Nur der Name ohne Pfad, ohne Steuerzeichen, höchstens 255 Zeichen."""
    name = re.split(r"[\\\\/]", roh)[-1]
    name = "".join(
        z for z in unicodedata.normalize("NFC", name) if unicodedata.category(z)[0] != "C"
    )
    name = " ".join(name.split()).strip(". ")
    if not name:
        return "Anlage"
    if len(name) > 255:
        stamm, punkt, endung = name.rpartition(".")
        name = (
            (stamm[: 254 - len(endung)] + "." + endung)
            if punkt and len(endung) < 20
            else name[:255]
        )
    return name
