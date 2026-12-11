"""Tests des règles de comptes, du hash des secrets et des capacités."""

import json
import sqlite3

import pytest

from app.database.connection import connect
from app.auth.passwords import hash_password, verify_password
from app.permissions.service import has_permission, set_permission
from app.users.service import (
    UserAlreadyExistsError,
    UserInputError,
    UserPermissionError,
    UserService,
)


def test_password_hash_is_not_plain_text():
    """Argon2id produit un hash salé et la comparaison accepte uniquement le secret juste."""
    password = "UnMotDePasseTresSolide-2026"
    password_hash = hash_password(password)

    assert password_hash != password
    assert password_hash.startswith("$argon2id$")
    assert verify_password(password, password_hash)
    assert not verify_password("mauvais-secret", password_hash)
    assert not verify_password(password, "hash-corrompu")


def test_create_user_creates_private_directory_and_default_permissions(database, settings):
    """La création normalise le nom, stocke un hash et crée un dossier privé."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        username="admin",
        display_name="Administrateur",
        password="UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    user = service.create_user(
        database,
        username="Alice_1",
        display_name="Alice",
        password="UnMotDePasseTresSolide-2026",
        actor_user_id=admin["id"],
    )

    stored = database.execute(
        "SELECT password_hash FROM users WHERE id = ?", (user["id"],)
    ).fetchone()
    assert user["username"] == "alice_1"
    assert service.user_exists(database, "ALICE_1")
    assert stored["password_hash"] != "UnMotDePasseTresSolide-2026"
    assert verify_password("UnMotDePasseTresSolide-2026", stored["password_hash"])
    user_directory = settings.users_path / "alice_1"
    assert user_directory.is_dir()
    assert (user_directory / "Documents").is_dir()
    assert (user_directory / "Images").is_dir()
    assert (user_directory / "Vidéos").is_dir()
    profile = json.loads((user_directory / "profile.json").read_text(encoding="utf-8"))
    assert profile == {
        "username": "alice_1",
        "role": "user",
        "display_name": "Alice",
        "password": "UnMotDePasseTresSolide-2026",
    }
    assert has_permission(database, user["id"], "files:read_own")
    assert not has_permission(database, user["id"], "admin:users")


def test_user_creation_validates_identifiers_password_and_duplicates(database, settings):
    """Les entrées invalides et les identifiants déjà utilisés sont rejetés."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        "admin",
        "Administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    with pytest.raises(UserInputError):
        service.create_user(
            database,
            "../escape",
            "Test",
            "UnMotDePasseTresSolide-2026",
            actor_user_id=admin["id"],
        )
    with pytest.raises(UserInputError):
        service.create_user(database, "alice", "Test", "court", actor_user_id=admin["id"])

    service.create_user(
        database,
        "alice",
        "Alice",
        "UnMotDePasseTresSolide-2026",
        actor_user_id=admin["id"],
    )
    with pytest.raises(UserAlreadyExistsError):
        service.create_user(
            database,
            "ALICE",
            "Alice 2",
            "UnMotDePasseTresSolide-2026",
            actor_user_id=admin["id"],
        )


def test_permissions_are_denied_by_default_and_admin_is_privileged(database, settings):
    """Une capacité absente est refusée; seul le rôle admin contourne la liste."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        "admin",
        "Administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    user = service.create_user(
        database,
        "member",
        "Membre",
        "UnMotDePasseTresSolide-2026",
        actor_user_id=admin["id"],
    )

    assert has_permission(database, admin["id"], "admin:users")
    assert not has_permission(database, user["id"], "admin:users")
    set_permission(database, user["id"], "shares:create", True)
    assert has_permission(database, user["id"], "shares:create")
    second_connection = connect(settings.database_path)
    try:
        assert has_permission(second_connection, user["id"], "shares:create")
    finally:
        second_connection.close()
    set_permission(database, user["id"], "shares:create", False)
    assert not has_permission(database, user["id"], "shares:create")


def test_profile_update_requires_owner_or_admin(database, settings):
    """Un compte peut modifier son nom, mais pas le profil d'un autre compte."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        "admin",
        "Administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    user = service.create_user(
        database,
        "member",
        "Membre",
        "UnMotDePasseTresSolide-2026",
        actor_user_id=admin["id"],
    )

    updated = service.update_profile(
        database,
        user["id"],
        "Nouveau nom",
        actor_user_id=user["id"],
    )
    assert updated["display_name"] == "Nouveau nom"
    with pytest.raises(UserPermissionError):
        service.update_profile(database, admin["id"], "Usurpateur", actor_user_id=user["id"])


def test_suspend_and_delete_are_admin_only_and_preserve_user_folder(database, settings):
    """Les opérations contrôlées exigent un admin et l'archivage garde les données."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        "admin",
        "Administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    user = service.create_user(
        database,
        "member",
        "Membre",
        "UnMotDePasseTresSolide-2026",
        actor_user_id=admin["id"],
    )
    with pytest.raises(UserPermissionError):
        service.suspend_user(database, user["id"], actor_user_id=user["id"])

    service.suspend_user(database, user["id"], actor_user_id=admin["id"])
    assert not has_permission(database, user["id"], "files:read_own")
    service.delete_user(database, user["id"], actor_user_id=admin["id"])
    # L'identifiant reste réservé même si le compte est archivé.
    assert service.user_exists(database, "member")
    assert (settings.users_path / "member").is_dir()
    assert database.execute(
        "SELECT deleted_at FROM users WHERE id = ?", (user["id"],)
    ).fetchone()[0]


def test_last_administrator_cannot_be_suspended_or_deleted(database, settings):
    """Empêche une mauvaise manipulation de rendre l'installation ingérable."""
    service = UserService(settings.users_path)
    admin = service.create_user(
        database,
        "admin",
        "Administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )

    with pytest.raises(UserPermissionError):
        service.suspend_user(database, admin["id"], actor_user_id=admin["id"])
    with pytest.raises(UserPermissionError):
        service.delete_user(database, admin["id"], actor_user_id=admin["id"])


def test_bootstrap_user_creation_is_closed_after_first_account(database, settings):
    """Un compte ordinaire ne peut jamais utiliser le bootstrap sans acteur."""
    service = UserService(settings.users_path)
    with pytest.raises(UserPermissionError):
        service.create_user(database, "first", "Premier", "UnMotDePasseTresSolide-2026")

    service.create_user(
        database,
        "first_admin",
        "Premier administrateur",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    with pytest.raises(UserPermissionError):
        service.create_user(
            database,
            "second_admin",
            "Second administrateur",
            "UnMotDePasseTresSolide-2026",
            is_admin=True,
        )