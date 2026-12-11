"""Vérification de permissions avec refus par défaut."""

from __future__ import annotations

import sqlite3


def has_permission(
    connection: sqlite3.Connection,
    user_id: int,
    permission: str,
) -> bool:
    """Retourne vrai pour un administrateur ou une capacité accordée explicitement."""
    user = connection.execute(
        "SELECT is_admin, is_active FROM users WHERE id = ? AND deleted_at IS NULL",
        (user_id,),
    ).fetchone()
    if user is None or not user["is_active"]:
        return False
    if user["is_admin"]:
        return True

    grant = connection.execute(
        "SELECT granted FROM permissions WHERE user_id = ? AND permission = ?",
        (user_id, permission),
    ).fetchone()
    return grant is not None and bool(grant["granted"])


def set_permission(
    connection: sqlite3.Connection,
    user_id: int,
    permission: str,
    granted: bool,
) -> None:
    """Ajoute ou met à jour une capacité; l'appelant doit déjà être autorisé."""
    with connection:
        connection.execute(
            """
            INSERT INTO permissions (user_id, permission, granted, created_at)
            VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            ON CONFLICT(user_id, permission) DO UPDATE SET granted = excluded.granted
            """,
            (user_id, permission, int(granted)),
        )