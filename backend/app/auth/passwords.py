"""Wachtwoord-hashing met Argon2id en timing-safe verificatie."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()
# Dummy-hash om bij onbekende gebruikersnamen vergelijkbare rekentijd te gebruiken.
_DUMMY_HASH: str = _hasher.hash("dummy-timing-shield-password")


def hash_password(plain: str) -> str:
    """Hash een platte-tekst wachtwoord met Argon2id."""
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verifieer een wachtwoord tegen een Argon2-hash."""
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, InvalidHashError):
        return False


def burn_dummy_verify(plain: str) -> None:
    """Voer een dummy Argon2-verificatie uit om user-enumeration via timing te beperken."""
    verify_password(plain, _DUMMY_HASH)
