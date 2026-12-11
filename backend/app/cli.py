"""Commandes locales d'installation et de création du premier administrateur."""

from __future__ import annotations

import argparse
from getpass import getpass
import sqlite3

from app.core.config import Settings
from app.database.bootstrap import initialize_database
from app.database.connection import connect
from app.users.service import UserInputError, UserService, UserPermissionError


def create_initial_admin(settings: Settings, username: str, password: str) -> None:
    """Crée le premier administrateur seulement si aucun compte n'existe."""
    initialize_database(settings)
    connection = connect(settings.database_path)
    try:
        existing_users = connection.execute(
            "SELECT COUNT(*) FROM users WHERE deleted_at IS NULL"
        ).fetchone()[0]
        if existing_users:
            raise UserPermissionError(
                "La configuration initiale est déjà terminée; aucun compte n'a été créé."
            )
        UserService(settings.users_path).create_user(
            connection,
            username=username,
            display_name=username,
            password=password,
            is_admin=True,
        )
    finally:
        connection.close()


def main() -> int:
    """Affiche une invite masquée et transmet le secret uniquement en mémoire."""
    parser = argparse.ArgumentParser(description="Configuration locale de Personal Cloud")
    parser.add_argument(
        "command",
        choices=("create-admin",),
        help="Créer le premier compte administrateur",
    )
    parser.parse_args()
    username = input("Identifiant administrateur : ").strip()
    password = getpass("Mot de passe (12 caractères minimum) : ")
    confirmation = getpass("Confirmer le mot de passe : ")
    if password != confirmation:
        parser.error("Les mots de passe ne correspondent pas.")

    settings = Settings.from_environment()
    try:
        create_initial_admin(settings, username, password)
    except (UserInputError, UserPermissionError, sqlite3.Error, OSError, ValueError) as error:
        parser.error(str(error))
    print("Le compte administrateur initial a été créé.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())