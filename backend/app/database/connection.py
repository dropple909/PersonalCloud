"""Création de connexions SQLite configurées pour une requête à la fois."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(database_path: Path) -> sqlite3.Connection:
    """Ouvre SQLite avec clés étrangères, résultats nommés et attente courte."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    # FastAPI peut reprendre une dépendance yield dans un autre thread pour la fermer.
    # Chaque connexion reste limitée à une requête; aucune connexion n'est partagée.
    connection = sqlite3.connect(database_path, timeout=5, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection