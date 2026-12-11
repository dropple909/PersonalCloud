"""Requêtes SQL de comptes séparées des règles métier."""

from __future__ import annotations

import sqlite3


PUBLIC_USER_FIELDS = (
    "id, username, display_name, is_admin, is_active, approval_status, "
    "created_at, updated_at, last_login_at"
)


def find_by_username(connection: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    """Recherche un compte actif par identifiant, sans retourner son hash."""
    return connection.execute(
        f"SELECT {PUBLIC_USER_FIELDS}, password_hash FROM users "
        "WHERE username = ? AND deleted_at IS NULL",
        (username,),
    ).fetchone()


def find_by_id(connection: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    """Recherche un compte non supprimé à partir de sa clé interne."""
    return connection.execute(
        f"SELECT {PUBLIC_USER_FIELDS} FROM users "
        "WHERE id = ? AND deleted_at IS NULL",
        (user_id,),
    ).fetchone()


def username_exists(connection: sqlite3.Connection, username: str) -> bool:
    """Indique si un identifiant a déjà été utilisé, même par un compte archivé."""
    return connection.execute(
        "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE",
        (username,),
    ).fetchone() is not None