"""Tests unitaires des opérations disque et de leurs métadonnées SQLite."""

from io import BytesIO
from pathlib import Path

import pytest

from app.storage.service import (
    InvalidStoragePath,
    LocalStorage,
    StorageConflict,
    StorageLocation,
    UploadTooLarge,
)
from app.users.service import UserService


def create_storage_context(database, settings):
    """Crée un compte isolé puis une racine logique pour son espace personnel."""
    user = UserService(settings.users_path).create_user(
        database,
        "storage_user",
        "Utilisateur stockage",
        "UnMotDePasseTresSolide-2026",
        is_admin=True,
    )
    location = StorageLocation(
        path=settings.users_path / user["username"],
        storage_root=f"user:{user['id']}",
        owner_user_id=user["id"],
        scope="personal",
    )
    storage = LocalStorage(settings.max_upload_size_bytes)
    return storage, location, user


def test_upload_download_and_file_metadata(database, settings):
    """Les octets restent sur disque et SQLite ne reçoit que taille/type/dates."""
    storage, location, user = create_storage_context(database, settings)
    payload = b"fichier de test non sensible"

    item = storage.upload_file(
        database,
        location,
        "",
        "rapport.txt",
        BytesIO(payload),
    )
    physical_file, download_info = storage.download_file(database, location, "rapport.txt")
    stored_metadata = database.execute(
        "SELECT size_bytes, media_type, modified_at FROM storage_entries WHERE storage_root = ?",
        (location.storage_root,),
    ).fetchone()

    assert physical_file.read_bytes() == payload
    assert item["size_bytes"] == len(payload)
    assert download_info["name"] == "rapport.txt"
    assert stored_metadata["size_bytes"] == len(payload)
    assert stored_metadata["media_type"] == "text/plain"
    assert "data" not in {row["name"] for row in database.execute("PRAGMA table_info(storage_entries)")}
    assert user["username"] == "storage_user"


def test_upload_never_overwrites_and_rejects_too_large_file(database, settings):
    """Un fichier existant reste inchangé et un flux trop grand ne laisse aucun temporaire."""
    storage, location, _ = create_storage_context(database, settings)
    storage.upload_file(database, location, "", "protected.txt", BytesIO(b"original"))

    with pytest.raises(StorageConflict):
        storage.upload_file(database, location, "", "protected.txt", BytesIO(b"replacement"))
    with pytest.raises(UploadTooLarge):
        storage.upload_file(
            database,
            location,
            "",
            "oversized.bin",
            BytesIO(b"x" * (settings.max_upload_size_bytes + 1)),
        )

    assert (location.path / "protected.txt").read_bytes() == b"original"
    assert not (location.path / "oversized.bin").exists()
    assert not list(location.path.glob(".pc-upload-*"))


def test_rejects_path_traversal_absolute_paths_and_unsafe_names(database, settings):
    """Les chemins POSIX/Windows et noms réservés sont bloqués avant l'accès disque."""
    storage, location, _ = create_storage_context(database, settings)
    invalid_paths = ("../outside.txt", "folder/../../outside.txt", "C:/secret.txt", "\\\\server\\share")
    for invalid_path in invalid_paths:
        with pytest.raises(InvalidStoragePath):
            storage.list_directory(database, location, invalid_path)

    for invalid_name in ("../escape.txt", "folder\\escape.txt", "CON", "file.txt.", "bad:name"):
        with pytest.raises(InvalidStoragePath):
            storage.create_directory(database, location, "", invalid_name)


def test_profile_metadata_is_hidden_from_storage(database, settings):
    """Les fichiers profile/account ne sont pas accessibles comme fichiers personnels."""
    storage, location, _ = create_storage_context(database, settings)
    (location.path / "profile.json").write_text('{"username":"admin"}', encoding="utf-8")

    assert {item["name"] for item in storage.list_directory(database, location)} == {
        "Documents", "Images", "Vidéos"
    }
    (location.path / ".gitkeep").write_text("", encoding="utf-8")
    (location.path / ".secret").write_text("secret", encoding="utf-8")

    assert {item["name"] for item in storage.list_directory(database, location)} == {
        "Documents", "Images", "Vidéos"
    }
    for protected_name in ("profile.json", "account.json", ".gitkeep", ".secret"):
        with pytest.raises(InvalidStoragePath):
            storage.get_info(database, location, protected_name)
        with pytest.raises(InvalidStoragePath):
            storage.upload_file(database, location, "", protected_name, BytesIO(b"secret"))


def test_create_rename_move_and_recursive_delete_directory(database, settings):
    """Les opérations de dossier mettent à jour le disque et les chemins indexés."""
    storage, location, _ = create_storage_context(database, settings)
    storage.create_directory(database, location, "", "Archive")
    storage.upload_file(database, location, "Documents", "notes.txt", BytesIO(b"notes"))

    moved_folder = storage.move_item(database, location, "Documents", "Archive", "Dossiers")
    assert moved_folder["path"] == "Archive/Dossiers"
    assert (location.path / "Archive" / "Dossiers" / "notes.txt").read_bytes() == b"notes"
    indexed = database.execute(
        "SELECT relative_path FROM storage_entries WHERE storage_root = ? ORDER BY relative_path",
        (location.storage_root,),
    ).fetchall()
    assert {row["relative_path"] for row in indexed} >= {
        "Archive/Dossiers",
        "Archive/Dossiers/notes.txt",
    }

    with pytest.raises(StorageConflict):
        storage.delete_item(database, location, "Archive/Dossiers")
    storage.delete_item(database, location, "Archive/Dossiers", recursive=True)
    assert not (location.path / "Archive" / "Dossiers").exists()
    assert database.execute(
        "SELECT 1 FROM storage_entries WHERE storage_root = ? AND relative_path LIKE 'Archive/Dossiers%'",
        (location.storage_root,),
    ).fetchone() is None


def test_symlink_is_not_followed_when_supported(database, settings, tmp_path: Path):
    """Un lien vers l'extérieur n'est jamais listé ou résolu comme un fichier privé."""
    storage, location, _ = create_storage_context(database, settings)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = location.path / "escape"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("La création de symlinks n'est pas autorisée dans cet environnement.")

    assert storage.list_directory(database, location) == []
    with pytest.raises(InvalidStoragePath):
        storage.get_info(database, location, "escape")
    assert outside.read_text(encoding="utf-8") == "secret"
