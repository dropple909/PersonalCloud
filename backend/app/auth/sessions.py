"""Création, validation et révocation des sessions opaques."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from app.users.service import utc_timestamp, write_audit


def _hash_token(token: str) -> str:
    """Transforme le jeton aléatoire en empreinte stockable dans SQLite."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(
    connection: sqlite3.Connection,
    user_id: int,
    ttl_seconds: int,
) -> tuple[str, str]:
    """Crée un jeton secret, n'enregistre que son hash et retourne sa date d'expiration."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(seconds=ttl_seconds)).isoformat(timespec="seconds")
    with connection:
        connection.execute(
            """
            INSERT INTO sessions (user_id, token_hash, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, _hash_token(token), now.isoformat(timespec="seconds"), expires_at),
        )
        connection.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (now.isoformat(timespec="seconds"), user_id),
        )
        write_audit(connection, "auth.login_succeeded", user_id, user_id)
    return token, expires_at


def cleanup_sessions(connection: sqlite3.Connection) -> int:
    """Révoque les jetons expirés ou anciens pour limiter les données temporaires."""
    now = utc_timestamp()
    with connection:
        cursor = connection.execute(
            """
            UPDATE sessions
            SET revoked_at = ?
            WHERE revoked_at IS NULL AND expires_at <= ?
            """,
            (now, now),
        )
    return cursor.rowcount


def find_session(
    connection: sqlite3.Connection,
    token: str | None,
) -> sqlite3.Row | None:
    """Retourne une session valide dont le compte est encore actif."""
    if not token:
        return None
    now = utc_timestamp()
    return connection.execute(
        """
        SELECT users.id, users.username, users.display_name, users.is_admin,
               users.is_active, users.created_at, users.updated_at, users.last_login_at,
               sessions.id AS session_id, sessions.expires_at
        FROM sessions
        JOIN users ON users.id = sessions.user_id
        WHERE sessions.token_hash = ? AND sessions.revoked_at IS NULL
          AND sessions.expires_at > ? AND users.is_active = 1
          AND users.deleted_at IS NULL
        """,
        (_hash_token(token), now),
    ).fetchone()


def revoke_session(connection: sqlite3.Connection, token: str | None) -> None:
    """Révoque un jeton s'il existe; une répétition n'a pas d'effet secondaire."""
    if not token:
        return
    session = connection.execute(
        "SELECT user_id FROM sessions WHERE token_hash = ? AND revoked_at IS NULL",
        (_hash_token(token),),
    ).fetchone()
    if session is None:
        return
    with connection:
        connection.execute(
            "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
            (utc_timestamp(), _hash_token(token)),
        )
        write_audit(connection, "auth.logout", session["user_id"], session["user_id"])