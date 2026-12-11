"""Règles métier pour créer, consulter et administrer des comptes."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.auth.passwords import hash_password
from app.users import repository
from app.users.filesystem import create_private_user_directory, write_user_profile


USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.-]{2,31}\Z")
MINIMUM_PASSWORD_LENGTH = 12
MAXIMUM_PASSWORD_LENGTH = 128
DEFAULT_USER_PERMISSIONS = (
    "files:list_own",
    "files:read_own",
    "files:create_own",
    "files:update_own",
    "files:delete_own",
    "files:list_shared",
    "files:read_shared",
)


class UserInputError(ValueError):
    """Erreur de validation des valeurs de compte fournies par l'appelant."""


class UserAlreadyExistsError(UserInputError):
    """L'identifiant choisi appartient déjà à un compte ou a été archivé."""


class UserNotFoundError(LookupError):
    """Le compte demandé n'existe pas ou a déjà été archivé."""


class UserPermissionError(PermissionError):
    """L'action de gestion de compte n'est pas autorisée."""


def utc_timestamp() -> str:
    """Produit une date UTC ISO-8601 comparable et lisible dans SQLite."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_password(password: str) -> None:
    """Refuse les secrets trop courts ou excessivement longs."""
    if not MINIMUM_PASSWORD_LENGTH <= len(password) <= MAXIMUM_PASSWORD_LENGTH:
        raise UserInputError(
            f"Le mot de passe doit contenir entre {MINIMUM_PASSWORD_LENGTH} "
            f"et {MAXIMUM_PASSWORD_LENGTH} caractères."
        )


def normalize_username(username: str) -> str:
    """Normalise l'identifiant et limite sa forme pour les chemins locaux."""
    normalized = username.strip().casefold()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise UserInputError(
            "L'identifiant doit faire 3 à 32 caractères et utiliser "
            "des lettres minuscules, chiffres, points, tirets ou soulignés."
        )
    return normalized


def write_audit(
    connection: sqlite3.Connection,
    event: str,
    actor_user_id: int | None = None,
    target_user_id: int | None = None,
    details: dict[str, str] | None = None,
) -> None:
    """Ajoute un événement d'audit sans recevoir ni enregistrer de secret."""
    connection.execute(
        """
        INSERT INTO audit_logs (actor_user_id, event, target_user_id, created_at, details_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (actor_user_id, event, target_user_id, utc_timestamp(), json.dumps(details or {})),
    )


def _is_active_admin(connection: sqlite3.Connection, user_id: int | None) -> bool:
    """Vérifie l'autorité depuis SQLite, jamais depuis une donnée du client."""
    if user_id is None:
        return False
    admin = connection.execute(
        """
        SELECT 1 FROM users
        WHERE id = ? AND is_admin = 1 AND is_active = 1 AND deleted_at IS NULL
        """,
        (user_id,),
    ).fetchone()
    return admin is not None


def _require_admin(connection: sqlite3.Connection, user_id: int) -> None:
    """Interrompt l'opération si son acteur n'est pas un administrateur actif."""
    if not _is_active_admin(connection, user_id):
        raise UserPermissionError("Une permission administrateur est nécessaire.")


class UserService:
    """Applique les règles utilisateur en s'appuyant sur une connexion SQLite."""

    def __init__(self, users_path: Path):
        self.users_path = users_path

    def create_user(
        self,
        connection: sqlite3.Connection,
        username: str,
        display_name: str,
        password: str,
        *,
        is_admin: bool = False,
        actor_user_id: int | None = None,
        public_registration: bool = False,
    ) -> sqlite3.Row:
        """Crée un compte, ses permissions initiales et son dossier privé."""
        normalized_username = normalize_username(username)
        cleaned_display_name = display_name.strip()
        if not cleaned_display_name or len(cleaned_display_name) > 80:
            raise UserInputError("Le nom affiché doit contenir entre 1 et 80 caractères.")
        validate_password(password)
        # Seul le premier administrateur peut être créé sans acteur authentifié.
        if actor_user_id is None:
            existing_users = connection.execute(
                "SELECT COUNT(*) FROM users WHERE deleted_at IS NULL"
            ).fetchone()[0]
            if is_admin and not existing_users:
                is_active = True
                approval_status = "approved"
            elif public_registration and not is_admin:
                signup_mode_row = connection.execute(
                    "SELECT value FROM settings WHERE key = 'signup_mode'"
                ).fetchone()
                signup_mode = signup_mode_row["value"] if signup_mode_row else "disabled"
                if signup_mode == "free":
                    is_active = True
                    approval_status = "approved"
                elif signup_mode == "admin_approval":
                    is_active = False
                    approval_status = "pending"
                else:
                    raise UserPermissionError("Les inscriptions sont désactivées.")
            else:
                raise UserPermissionError(
                    "Seul le premier administrateur peut être créé sans acteur authentifié."
                )
        else:
            is_active = True
            approval_status = "approved"
            _require_admin(connection, actor_user_id)
        if repository.username_exists(connection, normalized_username):
            raise UserAlreadyExistsError("Cet identifiant est déjà utilisé.")

        now = utc_timestamp()
        password_hash = hash_password(password)
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO users (
                    username, display_name, password_hash, is_admin, is_active,
                    approval_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_username,
                    cleaned_display_name,
                    password_hash,
                    int(is_admin),
                    int(is_active),
                    approval_status,
                    now,
                    now,
                ),
            )
            user_id = cursor.lastrowid
            if user_id is None:
                raise RuntimeError("Le compte créé n'a pas reçu d'identifiant SQLite.")
            if not is_admin:
                connection.executemany(
                    """
                    INSERT INTO permissions (user_id, permission, granted, created_at)
                    VALUES (?, ?, 1, ?)
                    """,
                    [(user_id, permission, now) for permission in DEFAULT_USER_PERMISSIONS],
                )
            # L'identifiant normalisé est sûr et le dossier reçoit une ACL privée.
            create_private_user_directory(
                self.users_path,
                normalized_username,
                display_name=cleaned_display_name,
                password=password,
                is_admin=is_admin,
            )
            write_audit(
                connection,
                "user.created",
                actor_user_id=actor_user_id,
                target_user_id=user_id,
            )

        user = repository.find_by_id(connection, user_id)
        if user is None:
            raise RuntimeError("Le compte créé n'a pas pu être relu.")
        return user

    def register_user(
        self,
        connection: sqlite3.Connection,
        username: str,
        display_name: str,
        password: str,
    ) -> sqlite3.Row:
        """Crée une inscription publique selon le mode défini en base."""
        return self.create_user(
            connection,
            username,
            display_name,
            password,
            public_registration=True,
        )

    def user_exists(self, connection: sqlite3.Connection, username: str) -> bool:
        """Vérifie l'unicité après normalisation."""
        return repository.username_exists(connection, normalize_username(username))

    def get_user(self, connection: sqlite3.Connection, user_id: int) -> sqlite3.Row:
        """Retourne les informations publiques d'un compte actif."""
        user = repository.find_by_id(connection, user_id)
        if user is None:
            raise UserNotFoundError("Compte introuvable.")
        return user

    def update_profile(
        self,
        connection: sqlite3.Connection,
        user_id: int,
        display_name: str,
        *,
        actor_user_id: int,
    ) -> sqlite3.Row:
        """Modifie le nom affiché sans exposer ou changer le mot de passe."""
        cleaned_display_name = display_name.strip()
        if not cleaned_display_name or len(cleaned_display_name) > 80:
            raise UserInputError("Le nom affiché doit contenir entre 1 et 80 caractères.")
        user = self.get_user(connection, user_id)
        if actor_user_id != user_id:
            _require_admin(connection, actor_user_id)
        now = utc_timestamp()
        with connection:
            connection.execute(
                "UPDATE users SET display_name = ?, updated_at = ? WHERE id = ?",
                (cleaned_display_name, now, user_id),
            )
            write_audit(connection, "user.profile_updated", actor_user_id, user_id)
        write_user_profile(
            self.users_path,
            str(user["username"]),
            display_name=cleaned_display_name,
            is_admin=bool(user["is_admin"]),
        )
        return self.get_user(connection, user_id)

    def suspend_user(
        self,
        connection: sqlite3.Connection,
        user_id: int,
        *,
        actor_user_id: int,
    ) -> None:
        """Désactive un compte et révoque immédiatement toutes ses sessions."""
        _require_admin(connection, actor_user_id)
        user = self.get_user(connection, user_id)
        if user["is_admin"]:
            active_admins = connection.execute(
                "SELECT COUNT(*) FROM users WHERE is_admin = 1 AND is_active = 1 AND deleted_at IS NULL"
            ).fetchone()[0]
            if active_admins <= 1:
                raise UserPermissionError("Le dernier administrateur actif ne peut pas être suspendu.")
        with connection:
            connection.execute(
                "UPDATE users SET is_active = 0, updated_at = ? WHERE id = ?",
                (utc_timestamp(), user_id),
            )
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (utc_timestamp(), user_id),
            )
            write_audit(connection, "user.suspended", actor_user_id, user_id)

    def delete_user(
        self,
        connection: sqlite3.Connection,
        user_id: int,
        *,
        actor_user_id: int,
    ) -> None:
        """Archive un compte sans effacer audit ou fichiers et révoque ses sessions."""
        _require_admin(connection, actor_user_id)
        user = self.get_user(connection, user_id)
        if user["is_admin"]:
            active_admins = connection.execute(
                "SELECT COUNT(*) FROM users WHERE is_admin = 1 AND is_active = 1 AND deleted_at IS NULL"
            ).fetchone()[0]
            if active_admins <= 1:
                raise UserPermissionError("Le dernier administrateur ne peut pas être supprimé.")
        now = utc_timestamp()
        with connection:
            connection.execute(
                "UPDATE users SET is_active = 0, deleted_at = ?, updated_at = ? WHERE id = ?",
                (now, now, user_id),
            )
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id),
            )
            write_audit(connection, "user.archived", actor_user_id, user_id)