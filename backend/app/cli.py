"""Commandes locales d'installation et de création du premier administrateur."""

from __future__ import annotations

import argparse
from getpass import getpass
import json
import sqlite3
from pathlib import Path

from app.core.config import Settings
from app.database.bootstrap import initialize_database
from app.database.connection import connect
from app.users.service import UserInputError, UserService, UserPermissionError


DEFAULT_ADMIN_USERNAME = "Admin"
DEFAULT_ADMIN_PASSWORD = "AdminServeur"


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


def create_default_admin(settings: Settings) -> bool:
    """Crée les identifiants publics de la première release sans saisie utilisateur."""
    try:
        create_initial_admin(settings, DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        return True
    except UserPermissionError:
        return False


def import_profile_admin(settings: Settings, username: str | None = None) -> str:
    """Importe une fois un profil admin JSON vers SQLite, puis retire son mot de passe clair."""
    initialize_database(settings)
    connection = connect(settings.database_path)
    try:
        existing_users = connection.execute(
            "SELECT COUNT(*) FROM users WHERE deleted_at IS NULL"
        ).fetchone()[0]
    finally:
        connection.close()
    if existing_users:
        raise UserPermissionError(
            "La configuration initiale est déjà terminée; aucun profil n'a été importé."
        )

    settings.users_path.mkdir(parents=True, exist_ok=True)

    if username:
        profile_paths = [settings.users_path / username / "profile.json"]
    else:
        profile_paths = sorted(settings.users_path.glob("*/profile.json"))

    candidates: list[tuple[str, dict[str, object]]] = []
    for profile_path in profile_paths:
        if not profile_path.is_file():
            continue
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise UserInputError(f"Profil invalide : {profile_path.name}.") from error
        if not isinstance(profile, dict):
            raise UserInputError(f"Profil invalide : {profile_path.name}.")
        if profile.get("role") == "admin":
            candidates.append((str(profile_path), profile))

    if len(candidates) != 1:
        raise UserPermissionError("Un seul profil administrateur doit être disponible pour l'import.")

    profile_path_text, profile = candidates[0]
    profile_path = Path(profile_path_text)
    profile_username = profile.get("username")
    profile_password = profile.get("password")
    if not isinstance(profile_username, str) or not isinstance(profile_password, str):
        raise UserInputError("Le profil doit contenir username et password.")

    create_initial_admin(settings, profile_username, profile_password)

    sanitized = dict(profile)
    sanitized.pop("password", None)
    sanitized["username"] = profile_username.strip().casefold()
    sanitized["role"] = "admin"
    sanitized.setdefault("display_name", profile_username.strip().casefold())
    profile_path.write_text(
        json.dumps(sanitized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return sanitized["username"]


def main() -> int:
    """Affiche une invite masquée et transmet le secret uniquement en mémoire."""
    parser = argparse.ArgumentParser(description="Configuration locale de Personal Cloud")
    parser.add_argument(
        "command",
        choices=("create-admin", "create-default-admin", "import-profile"),
        help="Créer le premier compte administrateur",
    )
    parser.add_argument("--username", help="Nom du dossier administrateur pour l'import")
    arguments = parser.parse_args()

    settings = Settings.from_environment()
    if arguments.command == "create-default-admin":
        if create_default_admin(settings):
            print("Le compte administrateur initial 'Admin' a été créé.")
        else:
            print("La configuration initiale est déjà terminée; aucun compte n'a été créé.")
        return 0

    if arguments.command == "import-profile":
        try:
            imported_username = import_profile_admin(settings, arguments.username)
        except (UserInputError, UserPermissionError, sqlite3.Error, OSError, ValueError) as error:
            parser.error(str(error))
        print(f"Le profil administrateur '{imported_username}' a été importé.")
        return 0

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