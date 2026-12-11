"""Empreintes de mots de passe Argon2id et vérification sûre."""

from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


PASSWORD_HASHER = PasswordHasher()
# Un hash aléatoire permet un travail Argon2 similaire pour un identifiant inconnu.
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    """Retourne un hash Argon2id salé; le mot de passe n'est jamais persisté."""
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Compare un mot de passe au hash et traite un hash invalide comme un échec."""
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False