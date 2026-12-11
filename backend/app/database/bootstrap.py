"""Préparation de la base locale avant de servir des requêtes."""

from __future__ import annotations

from app.core.config import Settings
from app.database.connection import connect
from app.database.migrations import apply_migrations


def initialize_database(settings: Settings) -> list[str]:
    """Crée le dossier de comptes, applique les migrations et ferme SQLite."""
    settings.users_path.mkdir(parents=True, exist_ok=True)
    settings.shared_path.mkdir(parents=True, exist_ok=True)
    connection = connect(settings.database_path)
    try:
        return apply_migrations(connection, settings.migrations_path)
    finally:
        connection.close()