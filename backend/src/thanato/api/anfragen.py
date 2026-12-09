import uuid
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import Field

from thanato.anwendung.anfragen import (
    anfrage_senden,
    bestaetigungen_erfassen,
    geplante,
    offene_faelle,
)
from thanato.anwendung.worker import mailer_fuer
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.organisationen import lade_organisation
from thanato.api.schemas import Meldung, Modell, OptText
from thanato.domain import zeit
from thanato.domain.fehler import FachlicherFehler
from thanato.models import Auftrag, Beauftragung, Stammdaten

router = APIRouter(prefix="/anfragen", tags=["anfragen"])


class AnfrageFall(Modell):
    auftrag_id: uuid.UUID
    nummer: int
    datum: date
    verstorbene: str
    geburtsdatum: date
    beauftragung: Beauftragung
    ab: date = Field(description="Ab wann die Anfrage sinnvoll ist")
    faellig: bool
    wiedervorlage_am: date | None
    geplant_fuer: datetime | None = Field(description="Automatische Anfrage um diese Zeit")
    fehler: str | None = Field(description="Warum die automatische Anfrage noch nicht hinaus ist")


class AnfrageInstitut(Modell):
    institut_id: uuid.UUID
    name: str
    email: str | None
    faelle: list[AnfrageFall]


class AnfrageEingabe(Modell):
    institut_id: uuid.UUID
    auftrag_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


@router.get("")
def liste(benutzer: AktuellerBenutzer, db: DbSession) -> list[AnfrageInstitut]:
    """Fälle mit offener oder laufender Anfrage, nach Institut gruppiert."""
    gruppen: dict[uuid.UUID, AnfrageInstitut] = {}
    plan = geplante(db)
    for f in offene_faelle(db, db.get(Stammdaten, benutzer.mandant_id), zeit.heute()):
        a, inst = f.auftrag, f.auftrag.bestattungsinstitut
        if inst is None:
            continue
        gruppe = gruppen.setdefault(
            inst.id,
            AnfrageInstitut(institut_id=inst.id, name=inst.name, email=inst.email, faelle=[]),
        )
        gruppe.faelle.append(
            AnfrageFall(
                auftrag_id=a.id,
                nummer=a.nummer,
                datum=a.datum,
                verstorbene=f"{a.verstorbene_nachname}, {a.verstorbene_vorname}",
                geburtsdatum=a.verstorbene_geburtsdatum,
                beauftragung=a.beauftragung,
                ab=f.ab,
                faellig=f.faellig,
                wiedervorlage_am=a.wiedervorlage_am,
                geplant_fuer=plan[a.id].faellig_ab if a.id in plan else None,
                fehler=plan[a.id].fehler if a.id in plan else None,
            )
        )
    return sorted(gruppen.values(), key=lambda g: g.name)


class BestaetigungEingabe(Modell):
    institut_id: uuid.UUID
    auftrag_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    notiz: OptText = Field(default=None, max_length=500)


@router.post("/bestaetigungen", responses={409: {"model": Meldung}})
def bestaetigen(
    eingabe: BestaetigungEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> Meldung:
    """Mehrere angefragte Fälle eines Instituts als bestätigt erfassen (eine Antwort-Mail)."""
    institut = lade_organisation(db, eingabe.institut_id)
    auftraege = []
    for aid in eingabe.auftrag_ids:
        a = db.get(Auftrag, aid)
        if a is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Auftrag nicht gefunden")
        auftraege.append(a)
    try:
        bestaetigungen_erfassen(institut, auftraege, benutzer, eingabe.notiz, zeit.heute())
    except FachlicherFehler as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    n = len(auftraege)
    return Meldung(detail=f"{n} {'Fall' if n == 1 else 'Fälle'} als bestätigt erfasst.")


@router.post("", responses={409: {"model": Meldung}})
def senden(eingabe: AnfrageEingabe, benutzer: AktuellerBenutzer, db: DbSession) -> Meldung:
    """Eine Anfrage-Mail an das Institut mit allen ausgewählten Fällen – sofort."""
    institut = lade_organisation(db, eingabe.institut_id)
    auftraege = []
    for aid in eingabe.auftrag_ids:
        a = db.get(Auftrag, aid)
        if a is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Auftrag nicht gefunden")
        auftraege.append(a)
    try:
        mailer, absender = mailer_fuer(db, benutzer.mandant_id)
        anfrage_senden(
            db,
            institut,
            auftraege,
            stammdaten=db.get(Stammdaten, benutzer.mandant_id),
            mailer=mailer,
            absender=absender,
            benutzer=benutzer,
            heute=zeit.heute(),
        )
    except FachlicherFehler as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except Exception as e:  # Versand gescheitert: nichts wurde geändert
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"Versand fehlgeschlagen: {e}") from e
    db.commit()
    n = len(auftraege)
    return Meldung(
        detail=f"Anfrage zu {n} {'Fall' if n == 1 else 'Fällen'} an {institut.email} gesendet."
    )
