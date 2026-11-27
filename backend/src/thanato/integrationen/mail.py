"""E-Mail-Versand (Port + Adapter, ADR 0001/0006)."""

import logging
import smtplib
import ssl
import threading
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Protocol

from thanato.models import TlsModus

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Nachricht:
    absender: str
    empfaenger: str
    betreff: str
    text: str
    anhaenge: list[tuple[str, bytes]] = field(default_factory=list)  # (Dateiname, PDF)
    html: str | None = None
    """Optionaler HTML-Teil (z. B. eine Tabelle); `text` bleibt die Fassung für Textprogramme."""


class Mailer(Protocol):
    def senden(self, nachricht: Nachricht) -> str:
        """Verschickt die Nachricht und gibt ihre Message-ID zurück. Wirft bei Fehlern."""
        ...


def _email(nachricht: Nachricht) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = nachricht.absender
    msg["To"] = nachricht.empfaenger
    msg["Subject"] = nachricht.betreff
    msg["Message-ID"] = make_msgid(domain=nachricht.absender.rsplit("@", 1)[-1])
    msg.set_content(nachricht.text)
    if nachricht.html:
        msg.add_alternative(nachricht.html, subtype="html")
    for name, inhalt in nachricht.anhaenge:
        msg.add_attachment(inhalt, maintype="application", subtype="pdf", filename=name)
    return msg


class SmtpMailer:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        tls: TlsModus,
        zertifikat_pruefen: bool,
        benutzer: str,
        passwort: str,
        timeout: float = 30.0,
    ) -> None:
        self._host, self._port, self._tls = host, port, tls
        self._benutzer, self._passwort, self._timeout = benutzer, passwort, timeout
        self._kontext = ssl.create_default_context()
        if not zertifikat_pruefen:
            # Nur für lokale Brücken mit selbstsigniertem Zertifikat (z. B. Proton Mail Bridge)
            self._kontext.check_hostname = False
            self._kontext.verify_mode = ssl.CERT_NONE

    def senden(self, nachricht: Nachricht) -> str:
        msg = _email(nachricht)
        if self._tls == TlsModus.SSL:
            verbindung: smtplib.SMTP = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout, context=self._kontext
            )
        else:
            verbindung = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with verbindung as smtp:
            if self._tls == TlsModus.STARTTLS:
                smtp.starttls(context=self._kontext)
            smtp.login(self._benutzer, self._passwort)
            smtp.send_message(msg)
        return str(msg["Message-ID"])


class FakeMailer:
    """Verschickt nichts: merkt sich Nachrichten (Tests) und protokolliert sie (Entwicklung)."""

    def __init__(self) -> None:
        self.gesendet: list[Nachricht] = []
        self._sperre = threading.Lock()

    def senden(self, nachricht: Nachricht) -> str:
        with self._sperre:
            self.gesendet.append(nachricht)
        # Empfänger bewusst nicht im Log (personenbezogen)
        logger.info(
            "Fake-Mailversand: „%s“ mit %d Anhang/Anhängen",
            nachricht.betreff,
            len(nachricht.anhaenge),
        )
        return f"<fake-{len(self.gesendet)}@thanato.local>"
