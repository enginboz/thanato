from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import EmailStr, Field

from thanato.anwendung.buchungen import kategorien
from thanato.anwendung.worker import mailer_fuer
from thanato.api.deps import AktuellerBenutzer, BuchhaltungFuerDep, DbSession
from thanato.api.schemas import Meldung, Modell, Text
from thanato.config import get_settings
from thanato.domain import zeit
from thanato.domain.buchung import Anteil, pruefe_anteile
from thanato.domain.fehler import FachlicherFehler
from thanato.integrationen.mail import Nachricht
from thanato.models import ActualEinstellungen, MailEinstellungen, TlsModus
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
                text=f"Der E-Mail-Versand funktioniert ({zeit.heute():%d.%m.%Y}).",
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


# --- Buchhaltung (Actual) ------------------------------------------------------------------


class AnteilDaten(Modell):
    kategorie: Text = Field(max_length=255, description="Mit {jahr} bzw. {jj} für das Jahr")
    prozent: Decimal = Field(gt=0, lt=100, decimal_places=3)


class ActualEingabe(Modell):
    aktiv: bool = True
    server_url: Text = Field(max_length=255, pattern=r"^https?://")
    passwort: str | None = Field(
        default=None, description="Leer lassen, um das gespeicherte Passwort zu behalten"
    )
    datei: Text = Field(max_length=255, description="Name der Budget-Datei")
    datei_passwort: str | None = Field(
        default=None, description="Nur bei verschlüsselter Budget-Datei; leer = unverändert"
    )
    datei_passwort_entfernen: bool = False
    konto: Text = Field(max_length=255)
    empfaenger: Text = Field(default="Leichenschau", max_length=100)
    rest_kategorie: Text = Field(max_length=255)
    aufteilung: list[AnteilDaten] = Field(default_factory=list, max_length=20)


class ActualDaten(Modell):
    eingerichtet: bool
    aktiv: bool = False
    server_url: str | None = None
    datei: str | None = None
    konto: str | None = None
    empfaenger: str | None = None
    rest_kategorie: str | None = None
    aufteilung: list[AnteilDaten] = Field(default_factory=list)
    passwort_gesetzt: bool = False
    datei_passwort_gesetzt: bool = False


def _actual_daten(e: ActualEinstellungen | None) -> ActualDaten:
    if e is None:
        return ActualDaten(eingerichtet=False)
    return ActualDaten(
        eingerichtet=True,
        aktiv=e.aktiv,
        server_url=e.server_url,
        datei=e.datei,
        konto=e.konto,
        empfaenger=e.empfaenger,
        rest_kategorie=e.rest_kategorie,
        aufteilung=[AnteilDaten.model_validate(a) for a in e.aufteilung],
        passwort_gesetzt=bool(e.passwort_verschluesselt),
        datei_passwort_gesetzt=bool(e.datei_passwort_verschluesselt),
    )


@router.get("/actual")
def actual_lesen(benutzer: AktuellerBenutzer, db: DbSession) -> ActualDaten:
    return _actual_daten(db.get(ActualEinstellungen, benutzer.mandant_id))


@router.put("/actual", responses={409: {"model": Meldung}})
def actual_speichern(
    eingabe: ActualEingabe, benutzer: AktuellerBenutzer, db: DbSession
) -> ActualDaten:
    try:
        pruefe_anteile([Anteil(a.kategorie, a.prozent) for a in eingabe.aufteilung])
    except FachlicherFehler as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    e = db.get(ActualEinstellungen, benutzer.mandant_id)
    if e is None and not eingabe.passwort:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Bitte das Passwort des Actual-Servers angeben."
        )
    if e is None:
        e = ActualEinstellungen(mandant_id=benutzer.mandant_id)
        db.add(e)
    for feld in ("aktiv", "server_url", "datei", "konto", "empfaenger", "rest_kategorie"):
        setattr(e, feld, getattr(eingabe, feld))
    e.aufteilung = [
        {"kategorie": a.kategorie, "prozent": str(a.prozent)} for a in eingabe.aufteilung
    ]
    try:
        if eingabe.passwort:
            e.passwort_verschluesselt = verschluesseln(eingabe.passwort)
        if eingabe.datei_passwort_entfernen:
            e.datei_passwort_verschluesselt = None
        elif eingabe.datei_passwort:
            e.datei_passwort_verschluesselt = verschluesseln(eingabe.datei_passwort)
    except RuntimeError as fehler:
        raise HTTPException(status.HTTP_409_CONFLICT, str(fehler)) from fehler
    db.commit()
    return _actual_daten(e)


@router.post("/actual/test", responses={409: {"model": Meldung}})
def actual_testen(benutzer: AktuellerBenutzer, db: DbSession, fuer: BuchhaltungFuerDep) -> Meldung:
    """Prüft Anmeldung, Budget-Datei, Konto und die Kategorien des laufenden Jahres."""
    e = db.get(ActualEinstellungen, benutzer.mandant_id)
    if e is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Actual ist noch nicht eingerichtet.")
    heute = zeit.heute()
    try:
        probleme = fuer(e).pruefen(e.konto, kategorien(e, heute))
    except Exception as fehler:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Verbindung fehlgeschlagen: {fehler}"
        ) from fehler
    if probleme:
        raise HTTPException(status.HTTP_409_CONFLICT, " ".join(probleme))
    return Meldung(
        detail=f"Verbindung in Ordnung: Konto „{e.konto}“ und alle Kategorien für {heute.year} "
        "gibt es in Actual."
    )
