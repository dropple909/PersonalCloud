"""Fixtures de test avec base et dossiers temporaires, isolés des données réelles."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database.bootstrap import initialize_database
from app.database.connection import connect
from app.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Dirige toutes les écritures d'un test vers son propre dossier temporaire."""
    return Settings(
        database_path=tmp_path / "database" / "test.db",
        users_path=tmp_path / "users",
        migrations_path=PROJECT_ROOT / "database" / "migrations",
        shared_path=tmp_path / "shared" / "public",
        max_upload_size_bytes=1024 * 1024,
        session_ttl_seconds=900,
        session_cookie_secure=False,
    )


@pytest.fixture
def database(settings: Settings):
    """Initialise SQLite et ferme toujours la connexion après le test."""
    initialize_database(settings)
    connection = connect(settings.database_path)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def client(settings: Settings):
    """Démarre l'application en contexte de test et déclenche son lifespan."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client