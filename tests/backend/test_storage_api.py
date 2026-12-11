"""Tests HTTP des opérations de fichiers et des contrôles d'accès par espace."""

from app.database.connection import connect
from app.users.service import UserService


PASSWORD = "UnMotDePasseTresSolide-2026"


def create_user(settings, username: str, *, is_admin: bool = False, actor_user_id: int | None = None):
    """Crée un utilisateur réel dans la base temporaire du test."""
    connection = connect(settings.database_path)
    try:
        return UserService(settings.users_path).create_user(
            connection,
            username,
            username.title(),
            PASSWORD,
            is_admin=is_admin,
            actor_user_id=actor_user_id,
        )
    finally:
        connection.close()


def login(client, username: str) -> None:
    """Établit un cookie réel en appelant la route de phase 1."""
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200


def test_user_upload_list_info_download_create_move_and_delete(client, settings):
    """Un utilisateur peut gérer son espace avec les routes protégées."""
    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "nathan", actor_user_id=admin["id"])
    login(client, "nathan")

    uploaded = client.post(
        "/api/v1/files/upload",
        params={"path": ""},
        files={"file": ("notes.txt", b"contenu personnel", "text/plain")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["size_bytes"] == len(b"contenu personnel")
    assert "C:\\" not in uploaded.text

    listing = client.get("/api/v1/files")
    assert listing.status_code == 200
    assert {item["name"] for item in listing.json()["items"]} == {
        "Documents", "Images", "Vidéos", "notes.txt"
    }

    info = client.get("/api/v1/files/info", params={"path": "notes.txt"})
    assert info.status_code == 200
    assert info.json()["media_type"] == "text/plain"
    assert info.json()["size_bytes"] == len(b"contenu personnel")

    download = client.get("/api/v1/files/download", params={"path": "notes.txt"})
    assert download.status_code == 200
    assert download.content == b"contenu personnel"
    assert download.headers["cache-control"] == "private, no-store"

    folder = client.post(
        "/api/v1/files/folders",
        json={"parent_path": "", "name": "Archive"},
    )
    assert folder.status_code == 201
    moved = client.patch(
        "/api/v1/files/items",
        json={
            "source_path": "notes.txt",
            "destination_directory": "Archive",
            "new_name": "journal.txt",
        },
    )
    assert moved.status_code == 200
    assert moved.json()["path"] == "Archive/journal.txt"

    non_empty_delete = client.request(
        "DELETE",
        "/api/v1/files/items",
        json={"path": "Archive"},
    )
    assert non_empty_delete.status_code == 409
    deleted = client.request(
        "DELETE",
        "/api/v1/files/items",
        json={"path": "Archive", "recursive": True},
    )
    assert deleted.status_code == 204
    assert not (settings.users_path / "nathan" / "Archive").exists()


def test_user_cannot_access_another_users_files_but_admin_can(client, settings):
    """Le nom d'un autre propriétaire ne permet pas de franchir sa racine privée."""
    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "nathan", actor_user_id=admin["id"])
    create_user(settings, "alex", actor_user_id=admin["id"])
    (settings.users_path / "alex" / "private.txt").write_bytes(b"admin-authorized content")
    login(client, "nathan")

    denied = client.get("/api/v1/files", params={"owner": "alex"})
    assert denied.status_code == 403

    client.cookies.clear()
    login(client, "admin")
    allowed = client.get("/api/v1/files", params={"owner": "alex"})
    assert allowed.status_code == 200
    assert {item["name"] for item in allowed.json()["items"]} == {
        "Documents", "Images", "Vidéos", "private.txt"
    }
    download = client.get(
        "/api/v1/files/download",
        params={"owner": "alex", "path": "private.txt"},
    )
    assert download.status_code == 200
    assert download.content == b"admin-authorized content"


def test_shared_folder_is_readable_by_users_but_writable_only_by_admin(client, settings):
    """L'espace public est séparé; les comptes standards n'y ont que la lecture."""
    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "nathan", actor_user_id=admin["id"])
    login(client, "nathan")

    listing = client.get("/api/v1/files", params={"scope": "shared"})
    assert listing.status_code == 200
    assert listing.json()["scope"] == "shared"
    denied_upload = client.post(
        "/api/v1/files/upload",
        params={"scope": "shared"},
        files={"file": ("public.txt", b"not allowed", "text/plain")},
    )
    assert denied_upload.status_code == 403

    client.cookies.clear()
    login(client, "admin")
    upload = client.post(
        "/api/v1/files/upload",
        params={"scope": "shared"},
        files={"file": ("public.txt", b"visible", "text/plain")},
    )
    assert upload.status_code == 201
    client.cookies.clear()
    login(client, "nathan")
    download = client.get(
        "/api/v1/files/download",
        params={"scope": "shared", "path": "public.txt"},
    )
    assert download.status_code == 200
    assert download.content == b"visible"


def test_api_rejects_traversal_overwrite_and_oversized_upload(client, settings):
    """Les erreurs de chemin, collision et taille ont des réponses HTTP contrôlées."""
    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "nathan", actor_user_id=admin["id"])
    login(client, "nathan")

    traversal = client.get("/api/v1/files", params={"path": "../admin"})
    assert traversal.status_code == 400

    first = client.post(
        "/api/v1/files/upload",
        files={"file": ("same.txt", b"original", "text/plain")},
    )
    assert first.status_code == 201
    overwrite = client.post(
        "/api/v1/files/upload",
        files={"file": ("same.txt", b"replacement", "text/plain")},
    )
    assert overwrite.status_code == 409

    too_large = client.post(
        "/api/v1/files/upload",
        files={
            "file": (
                "too-large.bin",
                b"x" * (settings.max_upload_size_bytes + 1),
                "application/octet-stream",
            )
        },
    )
    assert too_large.status_code == 413
    assert not (settings.users_path / "nathan" / "too-large.bin").exists()


def test_upload_requires_authentication_before_accepting_multipart(client):
    """Un upload multipart ne peut pas atteindre le parseur/service sans session."""
    response = client.post(
        "/api/v1/files/upload",
        files={"file": ("anonymous.txt", b"should not be stored", "text/plain")},
    )

    assert response.status_code == 401


def test_upload_rejects_unexpected_multipart_fields(client, settings):
    """Les métadonnées de propriétaire ne sont jamais acceptées dans le formulaire."""
    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "nathan", actor_user_id=admin["id"])
    login(client, "nathan")
    response = client.post(
        "/api/v1/files/upload",
        files={"file": ("ignored.txt", b"should not be stored", "text/plain")},
        data={"owner": "admin"},
    )

    assert response.status_code == 400
    assert not (settings.users_path / "nathan" / "ignored.txt").exists()


def test_static_frontend_is_served_from_same_origin(client):
    """L'application sert son HTML sans exposer de chemin système."""
    response = client.get("/")

    assert response.status_code == 200
    assert "Personal Cloud" in response.text
    assert "backend" not in response.text.casefold()
