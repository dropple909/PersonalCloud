"""Règles métier du panneau admin : permissions, approbations, paramètres et audit."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Final

from app.users.filesystem import write_user_profile
from app.users.service import (
    UserPermissionError,
    UserService,
    utc_timestamp,
    validate_password,
    write_audit,
)


SIGNUP_MODES: Final = {"disabled", "free", "admin_approval"}
PERMISSION_CATALOG: Final = {
    "files:list_own": "Lister les éléments personnels",
    "files:read_own": "Lire et télécharger les éléments personnels",
    "files:create_own": "Envoyer des fichiers et créer des dossiers personnels",
    "files:update_own": "Renommer et déplacer les éléments personnels",
    "files:delete_own": "Supprimer les éléments personnels",
    "files:list_shared": "Lister l'espace partagé",
    "files:read_shared": "Lire et télécharger l'espace partagé",
    "files:create_shared": "Envoyer des fichiers et créer des dossiers partagés",
    "files:update_shared": "Renommer et déplacer les éléments partagés",
    "files:delete_shared": "Supprimer les éléments partagés",
}


class AdminInputError(ValueError):
    """Une valeur d'administration n'est pas reconnue ou ne respecte pas le schéma."""


class AdminService:
    """Opérations admin dont l'autorité est vérifiée contre la base à chaque appel."""

    def __init__(self, users_path):
        self.users = UserService(users_path)
        self.users_path = Path(users_path)

    @staticmethod
    def _directory_usage(directory: Path) -> tuple[int, int]:
        """Compte octets/fichiers sans suivre liens symboliques ni retourner les noms."""
        total_bytes = 0
        file_count = 0
        if not directory.is_dir() or directory.is_symlink():
            return total_bytes, file_count

        for current_directory, child_directories, filenames in os.walk(
            directory,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current_directory)
            child_directories[:] = [
                name
                for name in child_directories
                if not (current_path / name).is_symlink()
            ]
            for filename in filenames:
                file_path = current_path / filename
                if file_path.is_symlink():
                    continue
                try:
                    total_bytes += file_path.stat(follow_symlinks=False).st_size
                    file_count += 1
                except OSError:
                    # Les fichiers devenus illisibles ne doivent pas faire échouer le panneau.
                    continue
        return total_bytes, file_count

    @staticmethod
    def _require_admin(connection: sqlite3.Connection, actor_user_id: int) -> None:
        """Ne jamais déduire le rôle admin d'une valeur contrôlée par le navigateur."""
        actor = connection.execute(
            "SELECT is_admin, is_active FROM users WHERE id = ? AND deleted_at IS NULL",
            (actor_user_id,),
        ).fetchone()
        if actor is None or not actor["is_admin"] or not actor["is_active"]:
            raise UserPermissionError("Une permission administrateur est nécessaire.")

    def list_users(self, connection: sqlite3.Connection, actor_user_id: int) -> list[dict[str, object]]:
        """Retourne les profils sans hash de mot de passe ni jetons."""
        self._require_admin(connection, actor_user_id)
        rows = connection.execute(
            """
            SELECT id, username, display_name, is_admin, is_active, approval_status,
                   created_at, updated_at, last_login_at, deleted_at
            FROM users
            ORDER BY deleted_at IS NOT NULL, created_at DESC, username COLLATE NOCASE
            """
        ).fetchall()
        users: list[dict[str, object]] = []
        for row in rows:
            user = dict(row)
            user["storage_bytes_used"], user["storage_item_count"] = self._directory_usage(
                self.users_path / user["username"]
            )
            users.append(user)
        return users

    def get_user_permissions(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        target_user_id: int,
    ) -> list[str]:
        """Retourne les permissions individuelles attribuées à un compte standard."""
        self._require_admin(connection, actor_user_id)
        target = connection.execute(
            "SELECT id, is_admin FROM users WHERE id = ? AND deleted_at IS NULL",
            (target_user_id,),
        ).fetchone()
        if target is None:
            raise LookupError("Utilisateur introuvable.")
        if target["is_admin"]:
            return ["*"]
        rows = connection.execute(
            "SELECT permission FROM permissions WHERE user_id = ? AND granted = 1 ORDER BY permission",
            (target_user_id,),
        ).fetchall()
        return [row["permission"] for row in rows]

    def set_user_permissions(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        target_user_id: int,
        permissions: list[str],
    ) -> list[str]:
        """Remplace les permissions choisies après validation contre le catalogue."""
        self._require_admin(connection, actor_user_id)
        target = connection.execute(
            "SELECT id, is_admin FROM users WHERE id = ? AND deleted_at IS NULL",
            (target_user_id,),
        ).fetchone()
        if target is None:
            raise LookupError("Utilisateur introuvable.")
        if target["is_admin"]:
            raise AdminInputError("Les administrateurs possèdent toutes les permissions.")
        requested = set(permissions)
        unknown = requested - PERMISSION_CATALOG.keys()
        if unknown:
            raise AdminInputError("Une ou plusieurs permissions sont inconnues.")

        now = utc_timestamp()
        with connection:
            connection.execute("DELETE FROM permissions WHERE user_id = ?", (target_user_id,))
            connection.executemany(
                """
                INSERT INTO permissions (user_id, permission, granted, created_at)
                VALUES (?, ?, 1, ?)
                """,
                [(target_user_id, permission, now) for permission in sorted(requested)],
            )
            write_audit(connection, "admin.permissions_updated", actor_user_id, target_user_id)
        return sorted(requested)

    def update_user(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        target_user_id: int,
        *,
        display_name: str | None = None,
        is_admin: bool | None = None,
        is_active: bool | None = None,
        password: str | None = None,
    ) -> dict[str, object]:
        """Met à jour les champs admin, invalide les sessions si le compte change."""
        self._require_admin(connection, actor_user_id)
        user = self.users.get_user(connection, target_user_id)
        cleaned_display_name = None
        if display_name is not None:
            cleaned_display_name = display_name.strip()
            if not cleaned_display_name or len(cleaned_display_name) > 80:
                raise AdminInputError("Le nom affiché doit contenir entre 1 et 80 caractères.")

        new_admin = bool(user["is_admin"]) if is_admin is None else is_admin
        new_active = bool(user["is_active"]) if is_active is None else is_active
        if user["is_admin"] and (not new_admin or not new_active):
            remaining = connection.execute(
                """
                SELECT COUNT(*) FROM users
                WHERE is_admin = 1 AND is_active = 1 AND deleted_at IS NULL AND id != ?
                """,
                (target_user_id,),
            ).fetchone()[0]
            if remaining == 0:
                raise UserPermissionError("Le dernier administrateur actif ne peut pas être rétrogradé ou suspendu.")

        if password is not None:
            from app.auth.passwords import hash_password

            validate_password(password)
            password_hash = hash_password(password)
        else:
            password_hash = None

        now = utc_timestamp()
        with connection:
            connection.execute(
                """
                UPDATE users
                SET display_name = COALESCE(?, display_name),
                    is_admin = ?, is_active = ?,
                    approval_status = CASE WHEN ? = 1 THEN 'approved' ELSE approval_status END,
                    password_hash = COALESCE(?, password_hash), updated_at = ?
                WHERE id = ? AND deleted_at IS NULL
                """,
                (
                    cleaned_display_name,
                    int(new_admin),
                    int(new_active),
                    int(new_active),
                    password_hash,
                    now,
                    target_user_id,
                ),
            )
            if password is not None or not new_active:
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now, target_user_id),
                )
            if new_admin and not user["is_admin"]:
                connection.execute("DELETE FROM permissions WHERE user_id = ?", (target_user_id,))
            event = "admin.user_updated"
            write_audit(connection, event, actor_user_id, target_user_id)
        updated_user = dict(self.users.get_user(connection, target_user_id))
        write_user_profile(
            self.users_path,
            str(updated_user["username"]),
            display_name=str(updated_user["display_name"]),
            password=password,
            is_admin=bool(updated_user["is_admin"]),
        )
        return updated_user

    def set_user_active(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        target_user_id: int,
        active: bool,
    ) -> dict[str, object]:
        """Expose une action explicite suspendre/réactiver et conserve la règle dernier admin."""
        updated = self.update_user(
            connection,
            actor_user_id,
            target_user_id,
            is_active=active,
        )
        with connection:
            write_audit(
                connection,
                "admin.user_reactivated" if active else "admin.user_suspended",
                actor_user_id,
                target_user_id,
            )
        return updated

    def approve_registration(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        target_user_id: int,
        approved: bool,
    ) -> dict[str, object]:
        """Approuve ou rejette un compte en attente, en révoquant ses sessions."""
        self._require_admin(connection, actor_user_id)
        user = self.users.get_user(connection, target_user_id)
        if user["approval_status"] != "pending":
            raise AdminInputError("Ce compte n'est pas en attente d'approbation.")
        now = utc_timestamp()
        status = "approved" if approved else "rejected"
        with connection:
            connection.execute(
                """
                UPDATE users SET approval_status = ?, is_active = ?, updated_at = ? WHERE id = ?
                """,
                (status, int(approved), now, target_user_id),
            )
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, target_user_id),
            )
            write_audit(
                connection,
                "admin.registration_approved" if approved else "admin.registration_rejected",
                actor_user_id,
                target_user_id,
            )
        return dict(self.users.get_user(connection, target_user_id))

    @staticmethod
    def get_signup_mode(connection: sqlite3.Connection) -> str:
        """Lit le mode d'inscription stocké; valeur de repli : désactivé."""
        row = connection.execute(
            "SELECT value FROM settings WHERE key = 'signup_mode'"
        ).fetchone()
        return row["value"] if row is not None and row["value"] in SIGNUP_MODES else "disabled"

    def set_signup_mode(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        mode: str,
    ) -> str:
        """Change le mode d'inscription uniquement après vérification admin."""
        self._require_admin(connection, actor_user_id)
        if mode not in SIGNUP_MODES:
            raise AdminInputError("Mode d'inscription invalide.")
        with connection:
            connection.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES ('signup_mode', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (mode, utc_timestamp()),
            )
            write_audit(connection, "admin.signup_mode_changed", actor_user_id, details={"mode": mode})
        return mode

    def get_server_settings(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        *,
        default_upload_limit: int,
        session_ttl_seconds: int,
        cookie_secure: bool,
        bind_address: str = "127.0.0.1",
        server_port: int = 8000,
    ) -> dict[str, object]:
        """Renvoie les options sûres d'administration, sans exposer de secrets."""
        self._require_admin(connection, actor_user_id)
        upload_limit_row = connection.execute(
            "SELECT value FROM settings WHERE key = 'server.max_upload_size_bytes'"
        ).fetchone()
        try:
            upload_limit = int(upload_limit_row["value"]) if upload_limit_row else default_upload_limit
        except (TypeError, ValueError):
            upload_limit = default_upload_limit
        return {
            "signup_mode": self.get_signup_mode(connection),
            "max_upload_size_bytes": upload_limit,
            "session_ttl_seconds": session_ttl_seconds,
            "cookie_secure": cookie_secure,
            "bind_address": bind_address,
            "server_port": server_port,
            "update_channel": "stable",
        }

    def set_server_settings(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        *,
        signup_mode: str,
        max_upload_size_bytes: int,
    ) -> dict[str, object]:
        """Valide et persiste le mode d'inscription et la limite d'upload."""
        self._require_admin(connection, actor_user_id)
        if signup_mode not in SIGNUP_MODES:
            raise AdminInputError("Mode d'inscription invalide.")
        if not 1024 <= max_upload_size_bytes <= 2 * 1024 * 1024 * 1024:
            raise AdminInputError("La limite d'upload doit être entre 1 Kio et 2 Gio.")
        now = utc_timestamp()
        with connection:
            connection.executemany(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                [
                    ("signup_mode", signup_mode, now),
                    ("server.max_upload_size_bytes", str(max_upload_size_bytes), now),
                ],
            )
            write_audit(
                connection,
                "admin.server_settings_updated",
                actor_user_id,
                details={
                    "signup_mode": signup_mode,
                    "max_upload_size_bytes": str(max_upload_size_bytes),
                },
            )
        return {
            "signup_mode": signup_mode,
            "max_upload_size_bytes": max_upload_size_bytes,
        }

    def list_audit_events(
        self,
        connection: sqlite3.Connection,
        actor_user_id: int,
        limit: int = 100,
    ) -> list[dict[str, object]]:
        """Retourne les événements les plus récents, sans détail sensible."""
        self._require_admin(connection, actor_user_id)
        safe_limit = min(max(limit, 1), 200)
        rows = connection.execute(
            """
            SELECT audit_logs.id, audit_logs.event, audit_logs.actor_user_id,
                   actor.username AS actor_username, audit_logs.target_user_id,
                   target.username AS target_username, audit_logs.created_at,
                   audit_logs.details_json
            FROM audit_logs
            LEFT JOIN users AS actor ON actor.id = audit_logs.actor_user_id
            LEFT JOIN users AS target ON target.id = audit_logs.target_user_id
            ORDER BY audit_logs.id DESC LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
        events: list[dict[str, object]] = []
        for row in rows:
            event = dict(row)
            try:
                event["details"] = json.loads(event.pop("details_json"))
            except (TypeError, json.JSONDecodeError):
                event["details"] = {}
                event.pop("details_json", None)
            events.append(event)
        return events

    def get_dashboard(self, connection: sqlite3.Connection, actor_user_id: int) -> dict[str, object]:
        """Construit les compteurs administrateur à partir de SQLite."""
        self._require_admin(connection, actor_user_id)
        counts = connection.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN is_active = 1 AND deleted_at IS NULL THEN 1 ELSE 0 END) AS active,
                   SUM(CASE WHEN approval_status = 'pending' AND deleted_at IS NULL THEN 1 ELSE 0 END) AS pending,
                   SUM(CASE WHEN is_admin = 1 AND is_active = 1 AND deleted_at IS NULL THEN 1 ELSE 0 END) AS admins
            FROM users
            """
        ).fetchone()
        users = connection.execute(
            "SELECT username FROM users WHERE deleted_at IS NULL"
        ).fetchall()
        storage_bytes = 0
        storage_items = 0
        for user in users:
            bytes_used, item_count = self._directory_usage(self.users_path / user["username"])
            storage_bytes += bytes_used
            storage_items += item_count
        return {
            "users_total": counts["total"] or 0,
            "users_active": counts["active"] or 0,
            "registrations_pending": counts["pending"] or 0,
            "admins_active": counts["admins"] or 0,
            "storage_items": storage_items,
            "storage_bytes_used": storage_bytes,
            "signup_mode": self.get_signup_mode(connection),
            "server_status": "running",
            "version": "0.1.0-alpha.1",
        }
