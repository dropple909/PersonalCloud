"""Dépendances partagées des routes API."""

from __future__ import annotations

from collections.abc import Generator
import sqlite3

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings
from app.database.connection import connect
from app.auth.sessions import find_session
from app.storage.service import LocalStorage


def get_settings(request: Request) -> Settings:
    """Lit la configuration attachée à l'application en cours."""
    return request.app.state.settings


def get_storage(request: Request) -> LocalStorage:
    """Retourne l'instance partagée qui sérialise les modifications disque."""
    return request.app.state.storage


def get_database(request: Request) -> Generator[sqlite3.Connection, None, None]:
    """Fournit une connexion par requête et la ferme systématiquement ensuite."""
    connection = connect(request.app.state.settings.database_path)
    try:
        yield connection
    finally:
        connection.close()


def get_optional_session(
    request: Request,
    connection: sqlite3.Connection = Depends(get_database),
) -> sqlite3.Row | None:
    """Lit le cookie de session et renvoie None s'il est absent ou invalide."""
    settings: Settings = request.app.state.settings
    token = request.cookies.get(settings.session_cookie_name)
    return find_session(connection, token)


def get_current_session(
    session: sqlite3.Row | None = Depends(get_optional_session),
) -> sqlite3.Row:
    """Exige une session active pour les routes privées."""
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification requise.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    return session


def get_current_admin(
    session: sqlite3.Row = Depends(get_current_session),
) -> sqlite3.Row:
    """Exige un compte administrateur actif, sans faire confiance au frontend."""
    if not session["is_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès administrateur requis.",
        )
    return session