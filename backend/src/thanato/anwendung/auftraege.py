"""Anwendungslogik rund um Aufträge. Committet nicht – das übernimmt die API-Schicht."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from thanato.domain.anschrift import Adresse
from thanato.domain.fehler import FachlicherFehler
from thanato.integrationen.entfernung import EntfernungNichtErmittelbar, Entfernungsdienst
from thanato.models import Auftrag, Benutzer, Ereignis, FahrstreckeQuelle, Stammdaten


def naechste_auftragsnummer(db: Session) -> int:
    # RLS beschränkt das MAX automatisch auf den eigenen Mandanten.
    return (db.scalar(select(func.max(Auftrag.nummer))) or 0) + 1


def protokolliere(auftrag: Auftrag, benutzer: Benutzer | None, text: str) -> None:
    auftrag.ereignisse.append(Ereignis(benutzer_id=benutzer.id if benutzer else None, text=text))


def einsatzort(auftrag: Auftrag) -> Adresse:
    return Adresse(
        auftrag.einsatzort_strasse,
        auftrag.einsatzort_hausnummer,
        auftrag.einsatzort_plz,
        auftrag.einsatzort_ort,
    )


def praxisadresse(stammdaten: Stammdaten) -> Adresse:
    return Adresse(stammdaten.strasse, stammdaten.hausnummer, stammdaten.plz, stammdaten.ort)


def ermittle_fahrstrecke(
    auftrag: Auftrag,
    stammdaten: Stammdaten | None,
    dienst: Entfernungsdienst | None,
    benutzer: Benutzer | None,
) -> int:
    if dienst is None:
        raise FachlicherFehler(
            "Die automatische Entfernungsberechnung ist nicht eingerichtet. "
            "Bitte die Kilometer manuell eintragen."
        )
    if stammdaten is None:
        raise FachlicherFehler("Bitte zuerst die Praxisdaten hinterlegen (Startadresse).")
    try:
        km = dienst.fahrstrecke_km(praxisadresse(stammdaten), einsatzort(auftrag))
    except EntfernungNichtErmittelbar as e:
        raise FachlicherFehler(f"{e} Bitte die Kilometer manuell eintragen.") from e
    auftrag.fahrstrecke_km = km
    auftrag.fahrstrecke_quelle = FahrstreckeQuelle.BERECHNET
    protokolliere(auftrag, benutzer, f"Fahrstrecke berechnet: {km} km")
    return km
