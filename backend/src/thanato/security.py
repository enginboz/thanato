import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

_hasher = PasswordHasher()
# Wird bei unbekannter E-Mail geprüft, damit die Antwortzeit nicht verrät, ob es den Account gibt.
_DUMMY_HASH = _hasher.hash("dummy-passwort-fuer-gleiche-laufzeit")


def hash_passwort(passwort: str) -> str:
    return _hasher.hash(passwort)


def pruefe_passwort(passwort_hash: str | None, passwort: str) -> bool:
    try:
        return _hasher.verify(passwort_hash or _DUMMY_HASH, passwort) and passwort_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def neues_sitzungstoken() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _fernet() -> Fernet:
    from thanato.config import get_settings

    schluessel = get_settings().geheimschluessel
    if schluessel is None:
        raise RuntimeError("THANATO_GEHEIMSCHLUESSEL fehlt – nötig für gespeicherte Zugangsdaten")
    return Fernet(schluessel.get_secret_value().encode())


def verschluesseln(klartext: str) -> str:
    return _fernet().encrypt(klartext.encode()).decode()


def entschluesseln(geheimtext: str) -> str:
    try:
        return _fernet().decrypt(geheimtext.encode()).decode()
    except InvalidToken as e:
        raise RuntimeError(
            "Gespeichertes Passwort lässt sich nicht entschlüsseln – wurde der Schlüssel geändert?"
        ) from e


def neuer_geheimschluessel() -> str:
    return Fernet.generate_key().decode()
