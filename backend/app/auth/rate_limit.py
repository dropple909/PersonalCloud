"""Limitation persistante des essais de connexion sans stocker IP ou identifiant brut."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone


MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
LOCKOUT_SECONDS = 15 * 60


class RateLimitExceeded(Exception):
    """Le client a dépassé le nombre d'essais de connexion autorisés."""

    def __init__(self, retry_after_seconds: int):
        super().__init__("Trop de tentatives de connexion. Réessayez plus tard.")
        self.retry_after_seconds = max(1, retry_after_seconds)


def _timestamp(value: datetime) -> str:
    """Formate toutes les dates UTC au même format pour comparaison lexicale SQL."""
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _key_hashes(remote_host: str | None, username: str) -> tuple[str, str]:
    """Construit un seau par IP et un seau par paire IP/nom sans garder leur valeur."""
    host = remote_host or "unknown-client"
    normalized_username = username.strip().casefold()
    ip_hash = hashlib.sha256(f"ip:{host}".encode("utf-8")).hexdigest()
    pair_hash = hashlib.sha256(
        f"pair:{host}:{normalized_username}".encode("utf-8")
    ).hexdigest()
    return ip_hash, pair_hash


def ensure_login_allowed(
    connection: sqlite3.Connection,
    remote_host: str | None,
    username: str,
    *,
    now: datetime | None = None,
) -> None:
    """Refuse l'essai si l'adresse ou la paire adresse/compte est bloquée."""
    current_time = now or datetime.now(timezone.utc)
    current_value = _timestamp(current_time)
    key_hashes = _key_hashes(remote_host, username)
    placeholders = ",".join("?" for _ in key_hashes)
    rows = connection.execute(
        f"SELECT blocked_until FROM login_rate_limits "
        f"WHERE key_hash IN ({placeholders}) AND blocked_until > ?",
        (*key_hashes, current_value),
    ).fetchall()
    if rows:
        latest_block = max(datetime.fromisoformat(row["blocked_until"]) for row in rows)
        retry_after = int((latest_block - current_time).total_seconds()) + 1
        raise RateLimitExceeded(retry_after)


def record_login_failure(
    connection: sqlite3.Connection,
    remote_host: str | None,
    username: str,
    *,
    now: datetime | None = None,
) -> None:
    """Incrémente les compteurs d'échec et pose un blocage temporaire au seuil."""
    current_time = now or datetime.now(timezone.utc)
    current_value = _timestamp(current_time)
    window_start = _timestamp(current_time - timedelta(seconds=WINDOW_SECONDS))
    key_hashes = _key_hashes(remote_host, username)

    with connection:
        for key_hash in key_hashes:
            row = connection.execute(
                "SELECT failure_count, window_started_at FROM login_rate_limits WHERE key_hash = ?",
                (key_hash,),
            ).fetchone()
            if row is None or row["window_started_at"] < window_start:
                failure_count = 1
                started_at = current_value
            else:
                failure_count = row["failure_count"] + 1
                started_at = row["window_started_at"]

            blocked_until = (
                _timestamp(current_time + timedelta(seconds=LOCKOUT_SECONDS))
                if failure_count >= MAX_FAILURES
                else None
            )
            connection.execute(
                """
                INSERT INTO login_rate_limits (key_hash, failure_count, window_started_at, blocked_until)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key_hash) DO UPDATE SET
                    failure_count = excluded.failure_count,
                    window_started_at = excluded.window_started_at,
                    blocked_until = excluded.blocked_until
                """,
                (key_hash, failure_count, started_at, blocked_until),
            )


def clear_login_failures(
    connection: sqlite3.Connection,
    remote_host: str | None,
    username: str,
) -> None:
    """Réinitialise les seaux IP et paire après une authentification réussie."""
    key_hashes = _key_hashes(remote_host, username)
    placeholders = ",".join("?" for _ in key_hashes)
    with connection:
        connection.execute(
            f"DELETE FROM login_rate_limits WHERE key_hash IN ({placeholders})",
            key_hashes,
        )
