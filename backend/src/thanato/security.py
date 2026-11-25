import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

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
