"""IBAN-Prüfung nach ISO 13616 (Prüfziffer Modulo 97)."""

import re

_LAENGEN = {"DE": 22, "AT": 20, "CH": 21, "LU": 20, "NL": 18, "BE": 16, "FR": 27, "IT": 27}
_FORMAT = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$")


def normalisiere_iban(iban: str) -> str:
    return re.sub(r"\s+", "", iban).upper()


def ist_gueltige_iban(iban: str) -> bool:
    iban = normalisiere_iban(iban)
    if not _FORMAT.match(iban):
        return False
    erwartete_laenge = _LAENGEN.get(iban[:2])
    if erwartete_laenge is not None and len(iban) != erwartete_laenge:
        return False
    umgestellt = iban[4:] + iban[:4]
    als_zahl = "".join(str(int(c, 36)) for c in umgestellt)
    return int(als_zahl) % 97 == 1


def formatiere_iban(iban: str) -> str:
    """'DE89370400440532013000' → 'DE89 3704 0044 0532 0130 00'"""
    iban = normalisiere_iban(iban)
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))
