from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import EmailStr, Field

from thanato.anwendung.worker import mailer_fuer
from thanato.api.deps import AktuellerBenutzer, DbSession
from thanato.api.schemas import Meldung, Modell, Text
from thanato.config import get_settings
from thanato.domain.fehler import FachlicherFehler
from thanato.integrationen.mail import Nachricht
from thanato.models import MailEinstellungen, TlsModus
from thanato.security import verschluesseln

router = APIRouter(prefix="/einstellungen", tags=["einstellungen"])


class MailEingabe(Modell):
    smtp_host: Text = Field(max_length=255)
    smtp_port: int = Field(ge=1, le=65535)
    tls: TlsModus = TlsModus.STARTTLS
    zertifikat_pruefen: bool = True
    benutzer: Text = Field(max_length=255)
    passwort: str | None = Field(
        default=None, description="Leer lassen, um das gespeicherte Passwort zu behalten"
    )
    absender: EmailStr


class MailDaten(Modell):
    modus: str = Field(description="fake = es wird nichts verschickt; smtp = echter Versand")
    smtp_host: str | None = None
    smtp_port: int | None = None
    tls: TlsModus | None = None
    zertifikat_pruefen: bool | None = None
    benutzer: str | None = None
    absender: str | None = None
    passwort_gesetzt: bool = False


def _daten(e: MailEinstellungen | None) -> MailDaten:
    modus = get_settings().mailversand
    if e is None:
        return MailDaten(modus=modus)
    return MailDaten(
        modus=modus,
        smtp_host=e.smtp_host,
        smtp_port=e.smtp_port,
        tls=e.tls,
        zertifikat_pruefen=e.zertifikat_pruefen,
        benutzer=e.benutzer,
        absender=e.absender,
        passwort_gesetzt=bool(e.passwort_verschluesselt),
    )


@router.get("/mail")
def mail_lesen(benutzer: AktuellerBenutzer, db: DbSession) -> MailDaten:
    return _daten(db.get(MailEinstellungen, benutzer.mandant_id))


@router.put("/mail", responses={409: {"model": Meldung}})
def mail_speichern(eingabe: MailEingabe, benutzer: AktuellerBenutzer, db: DbSession) -> MailDaten:
    e = db.get(MailEinstellungen, benutzer.mandant_id)
    if e is None and not eingabe.passwort:
        raise HTTPException(status.HTTP_409_CONFLICT, "Bitte ein Passwort angeben.")
    if e is None:
        e = MailEinstellungen(mandant_id=benutzer.mandant_id)
        db.add(e)
    for feld in ("smtp_host", "smtp_port", "tls", "zertifikat_pruefen", "benutzer", "absender"):
        setattr(e, feld, getattr(eingabe, feld))
    if eingabe.passwort:
        try:
            e.passwort_verschluesselt = verschluesseln(eingabe.passwort)
        except RuntimeError as fehler:
            raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    db.commit()
    return _daten(e)


@router.post("/mail/test", responses={409: {"model": Meldung}})
def mail_testen(benutzer: AktuellerBenutzer, db: DbSession) -> Meldung:
    """Schickt eine Testmail an die eigene Absenderadresse."""
    try:
        mailer, absender = mailer_fuer(db, benutzer.mandant_id)
        mailer.senden(
            Nachricht(
                absender=absender,
                empfaenger=absender,
                betreff="Thanato: Testmail",
                text=f"Der E-Mail-Versand funktioniert ({date.today():%d.%m.%Y}).",
            )
        )
    except FachlicherFehler as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except Exception as e:  # Verbindungs- oder Anmeldefehler verständlich zurückgeben
        raise HTTPException(status.HTTP_409_CONFLICT, f"Versand fehlgeschlagen: {e}") from e
    hinweis = (
        " (Fake-Modus: es wurde nichts verschickt)" if get_settings().mailversand == "fake" else ""
    )
    return Meldung(detail=f"Testmail an {absender} verschickt{hinweis}.")
