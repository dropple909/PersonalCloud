"""Routes publiques d'état et d'informations non sensibles."""

from typing import Annotated
import sqlite3

from fastapi import APIRouter, Depends

from app.api.dependencies import get_database
from app.admin.service import AdminService


router = APIRouter(tags=["system"])
Database = Annotated[sqlite3.Connection, Depends(get_database)]


@router.get("/health")
def health_check(connection: Database) -> dict[str, str]:
    """Vérifie que l'API et SQLite peuvent répondre sans livrer de détail privé."""
    connection.execute("SELECT 1").fetchone()
    return {"status": "ok"}


@router.get("/info")
def get_info(connection: Database) -> dict[str, str]:
    """Retourne l'identité publique et le seul réglage d'inscription public."""
    return {
        "name": "Personal Cloud API",
        "version": "0.1.0-alpha.1",
        "signup_mode": AdminService.get_signup_mode(connection),
    }