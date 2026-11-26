from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import text

from thanato.api.deps import AktuellerBenutzer, DbSession, Pruefer
from thanato.api.schemas import Adresse, Modell
from thanato.domain.adresspruefung import PruefStatus
from thanato.domain.anschrift import Adresse as DomainAdresse

router = APIRouter(prefix="/adressen", tags=["adressen"])


class Pruefantwort(Modell):
    status: PruefStatus
    hinweise: list[str]
    vorschlag: Adresse | None


@router.post("/pruefen")
def pruefen(adresse: Adresse, _b: AktuellerBenutzer, pruefer: Pruefer) -> Pruefantwort:
    """Prüft eine Adresse gegen den Kartendienst. Warnt nur – gespeichert wird unabhängig davon."""
    if pruefer is None:
        return Pruefantwort(status=PruefStatus.NICHT_EINGERICHTET, hinweise=[], vorschlag=None)
    ergebnis = pruefer.pruefe(
        DomainAdresse(adresse.strasse, adresse.hausnummer, adresse.plz, adresse.ort)
    )
    vorschlag = ergebnis.vorschlag
    return Pruefantwort(
        status=ergebnis.status,
        hinweise=ergebnis.hinweise,
        vorschlag=Adresse(
            strasse=vorschlag.strasse,
            hausnummer=vorschlag.hausnummer,
            plz=vorschlag.plz,
            ort=vorschlag.ort,
        )
        if vorschlag
        else None,
    )


class Vorschlag(Modell):
    strasse: str
    hausnummer: str
    plz: str
    ort: str
    bezeichnung: str | None = Field(
        description="Name des Instituts bzw. der Behörde, falls vorhanden"
    )
    anzahl: int = Field(description="Wie oft die Adresse schon vorkam")
    zuletzt: datetime


# Alle Adressen, die in der Praxis schon vorkamen. RLS beschränkt jede Teilabfrage auf den eigenen
# Mandanten. Gleiche Adressen (ohne Rücksicht auf Groß-/Kleinschreibung) werden zusammengefasst;
# angezeigt wird die zuletzt verwendete Schreibweise.
_VORSCHLAEGE = text(r"""
WITH adressen AS (
    SELECT einsatzort_strasse AS s, einsatzort_hausnummer AS h, einsatzort_plz AS p,
           einsatzort_ort AS o, NULL::text AS b, erstellt_am AS z
      FROM auftrag
    UNION ALL
    SELECT melde_strasse, melde_hausnummer, melde_plz, melde_ort, NULL, erstellt_am
      FROM auftrag WHERE meldeadresse_art = 'abweichend'
    UNION ALL
    SELECT strasse, hausnummer, plz, ort, NULL, erstellt_am
      FROM angehoeriger
     WHERE strasse IS NOT NULL AND hausnummer IS NOT NULL AND plz IS NOT NULL AND ort IS NOT NULL
    UNION ALL
    SELECT strasse, hausnummer, plz, ort, name, erstellt_am
      FROM organisation
     WHERE aktiv AND strasse IS NOT NULL AND hausnummer IS NOT NULL
       AND plz IS NOT NULL AND ort IS NOT NULL
)
SELECT (array_agg(s ORDER BY z DESC))[1] AS strasse,
       (array_agg(h ORDER BY z DESC))[1] AS hausnummer,
       (array_agg(p ORDER BY z DESC))[1] AS plz,
       (array_agg(o ORDER BY z DESC))[1] AS ort,
       max(b) AS bezeichnung,
       count(*) AS anzahl,
       max(z) AS zuletzt
  FROM adressen
 GROUP BY lower(trim(s)), lower(trim(h)), trim(p), lower(trim(o))
HAVING bool_or(
           lower(s) LIKE :anfang ESCAPE '\' OR lower(s) LIKE :wort ESCAPE '\'
        OR lower(s) LIKE :bindestrich ESCAPE '\'
        OR lower(coalesce(b, '')) LIKE :anfang ESCAPE '\'
        OR lower(coalesce(b, '')) LIKE :wort ESCAPE '\'
        OR p LIKE :anfang ESCAPE '\'
       )
 ORDER BY count(*) DESC, max(z) DESC
 LIMIT :anzahl
""")


def _like(suche: str) -> str:
    return suche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/vorschlaege")
def vorschlaege(
    _b: AktuellerBenutzer,
    db: DbSession,
    suche: Annotated[str, Query(min_length=1, max_length=100)],
    anzahl: Annotated[int, Query(ge=1, le=20)] = 8,
) -> list[Vorschlag]:
    """Bekannte Adressen, deren Straße oder Bezeichnung mit einem Wort beginnt, das mit `suche`
    anfängt – oder deren PLZ mit `suche` beginnt. Nichts davon verlässt den Server."""
    s = _like(suche.strip().lower())
    if not s:
        return []
    zeilen = db.execute(
        _VORSCHLAEGE,
        {"anfang": f"{s}%", "wort": f"% {s}%", "bindestrich": f"%-{s}%", "anzahl": anzahl},
    ).mappings()
    return [Vorschlag.model_validate(dict(z)) for z in zeilen]
