"""Tests HTTP du panneau admin, des permissions, inscriptions et audit."""

import pytest

from app.admin.service import PERMISSION_CATALOG
from app.database.connection import connect
from app.users.service import UserService


PASSWORD = "UnMotDePasseTresSolide-2026"


def create_user(settings, username: str, *, is_admin: bool = False, actor_user_id: int | None = None):
    """Crée un compte d'essai via le même service que les routes locales."""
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


def login(client, username: str, password: str = PASSWORD):
    """Authentifie le client et installe son cookie de session."""
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def admin_client(client, settings):
    """Crée puis connecte l'administrateur du test."""
    admin = create_user(settings, "admin", is_admin=True)
    response = login(client, "admin")
    assert response.status_code == 200
    return admin


def test_admin_routes_reject_anonymous_and_regular_users(client, settings):
    """Chaque zone admin exige une session admin vérifiée depuis la base."""
    response = client.get("/api/v1/admin/dashboard")
    assert response.status_code == 401

    admin = create_user(settings, "admin", is_admin=True)
    create_user(settings, "member", actor_user_id=admin["id"])
    assert login(client, "member").status_code == 200

    checks = (
        client.get("/api/v1/admin/dashboard"),
        client.get("/api/v1/admin/users"),
        client.get("/api/v1/admin/permissions/catalog"),
        client.get("/api/v1/admin/settings"),
        client.get("/api/v1/admin/audit"),
        client.get("/api/v1/admin/status"),
        client.post(
            "/api/v1/admin/users",
            json={"username": "intruder", "display_name": "Intrus", "password": PASSWORD},
        ),
    )
    assert all(response.status_code == 403 for response in checks)


def test_admin_can_create_update_suspend_reactivate_and_archive_users(client, settings):
    """Le CRUD admin hache les secrets, révoque les sessions et archive sans effacer."""
    admin = admin_client(client, settings)
    created = client.post(
        "/api/v1/admin/users",
        json={"username": "nathan", "display_name": "Nathan", "password": PASSWORD},
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    assert "password_hash" not in created.json()

    updated = client.patch(
        f"/api/v1/admin/users/{user_id}",
        json={"display_name": "Nathan Modifié", "password": "NouveauMotDePasse-Phase3"},
    )
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "Nathan Modifié"

    client.cookies.clear()
    assert login(client, "nathan", "NouveauMotDePasse-Phase3").status_code == 200
    client.cookies.clear()
    assert login(client, "admin").status_code == 200
    suspended = client.post(
        f"/api/v1/admin/users/{user_id}/status",
        json={"active": False},
    )
    assert suspended.status_code == 200
    client.cookies.clear()
    assert login(client, "nathan", "NouveauMotDePasse-Phase3").status_code == 401

    client.cookies.clear()
    assert login(client, "admin").status_code == 200
    reactivated = client.post(
        f"/api/v1/admin/users/{user_id}/status",
        json={"active": True},
    )
    assert reactivated.status_code == 200
    archived = client.delete(f"/api/v1/admin/users/{user_id}")
    assert archived.status_code == 204

    users = client.get("/api/v1/admin/users").json()
    archived_user = next(user for user in users if user["id"] == user_id)
    assert archived_user["deleted_at"] is not None
    assert (settings.users_path / "nathan").is_dir()
    assert client.get(f"/api/v1/admin/users/{user_id}/permissions").status_code == 404


def test_admin_can_change_permissions_and_the_api_enforces_them(client, settings):
    """Une permission retirée ou accordée prend effet sur la route fichiers."""
    admin = admin_client(client, settings)
    user = create_user(settings, "member", actor_user_id=admin["id"])
    catalog = client.get("/api/v1/admin/permissions/catalog")
    assert catalog.status_code == 200
    assert set(catalog.json()) == set(PERMISSION_CATALOG)

    removed = client.put(
        f"/api/v1/admin/users/{user['id']}/permissions",
        json={"permissions": []},
    )
    assert removed.status_code == 200
    client.cookies.clear()
    assert login(client, "member").status_code == 200
    assert client.get("/api/v1/files").status_code == 403

    client.cookies.clear()
    assert login(client, "admin").status_code == 200
    granted = client.put(
        f"/api/v1/admin/users/{user['id']}/permissions",
        json={"permissions": ["files:list_own", "files:read_own"]},
    )
    assert granted.status_code == 200
    client.cookies.clear()
    assert login(client, "member").status_code == 200
    assert client.get("/api/v1/files").status_code == 200


def test_last_admin_cannot_be_demoted_suspended_or_archived(client, settings):
    """Le seul administrateur actif ne peut pas retirer ses propres pouvoirs."""
    admin = admin_client(client, settings)

    demote = client.patch(
        f"/api/v1/admin/users/{admin['id']}",
        json={"is_admin": False},
    )
    suspend = client.post(
        f"/api/v1/admin/users/{admin['id']}/status",
        json={"active": False},
    )
    archive = client.delete(f"/api/v1/admin/users/{admin['id']}")

    assert demote.status_code == 409
    assert suspend.status_code == 409
    assert archive.status_code == 409


def test_registration_modes_and_admin_approval(client, settings):
    """Les trois modes sont appliqués côté serveur; un compte pending ne peut pas se connecter."""
    admin = admin_client(client, settings)
    body = {"username": "freeuser", "display_name": "Libre", "password": PASSWORD}
    disabled = client.post("/api/v1/auth/register", json=body)
    assert disabled.status_code == 403

    updated = client.put(
        "/api/v1/admin/settings",
        json={"signup_mode": "free", "max_upload_size_bytes": 1024 * 1024},
    )
    assert updated.status_code == 200
    free_registration = client.post("/api/v1/auth/register", json=body)
    assert free_registration.status_code == 201
    assert free_registration.json()["status"] == "approved"

    client.cookies.clear()
    assert login(client, "admin").status_code == 200
    pending_body = {"username": "pendinguser", "display_name": "En attente", "password": PASSWORD}
    mode = client.put(
        "/api/v1/admin/settings",
        json={"signup_mode": "admin_approval", "max_upload_size_bytes": 1024 * 1024},
    )
    assert mode.status_code == 200
    pending = client.post("/api/v1/auth/register", json=pending_body)
    assert pending.status_code == 201
    assert pending.json()["status"] == "pending"
    assert login(client, "pendinguser").status_code == 401

    client.cookies.clear()
    assert login(client, "admin").status_code == 200
    users = client.get("/api/v1/admin/users").json()
    pending_user = next(user for user in users if user["username"] == "pendinguser")
    approved = client.post(
        f"/api/v1/admin/users/{pending_user['id']}/approval",
        json={"approved": True},
    )
    assert approved.status_code == 200
    client.cookies.clear()
    assert login(client, "pendinguser").status_code == 200


def test_login_rate_limit_returns_429_and_retry_after(client, settings):
    """Cinq erreurs du même client déclenchent un blocage temporaire persistant."""
    admin = admin_client(client, settings)
    client.cookies.clear()
    for _ in range(5):
        response = login(client, "admin", "wrong-password")
        assert response.status_code == 401

    blocked = login(client, "admin", PASSWORD)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0

    connection = connect(settings.database_path)
    try:
        assert connection.execute("SELECT COUNT(*) FROM login_rate_limits").fetchone()[0] >= 1
    finally:
        connection.close()


def test_admin_dashboard_reports_disk_usage_and_audit(client, settings):
    """Les statistiques sont calculées depuis les dossiers réels et les actions auditées."""
    admin = admin_client(client, settings)
    member = create_user(settings, "member", actor_user_id=admin["id"])
    file_path = settings.users_path / "member" / "stored.bin"
    file_path.write_bytes(b"0123456789")

    dashboard = client.get("/api/v1/admin/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["users_total"] == 2
    assert dashboard.json()["storage_bytes_used"] >= len(b"0123456789")

    users = client.get("/api/v1/admin/users").json()
    stored_user = next(item for item in users if item["id"] == member["id"])
    assert stored_user["storage_bytes_used"] >= len(b"0123456789")
    assert stored_user["last_login_at"] is None

    audit = client.get("/api/v1/admin/audit")
    assert audit.status_code == 200
    assert any(event["event"] == "user.created" for event in audit.json())
    assert client.get("/api/v1/admin/status").json()["version"] == "0.1.0-alpha.1"


def test_admin_rejects_unknown_permission_and_unknown_signup_mode(client, settings):
    """Les noms de permissions et modes viennent de catalogues contrôlés."""
    admin = admin_client(client, settings)
    member = create_user(settings, "member", actor_user_id=admin["id"])

    permission = client.put(
        f"/api/v1/admin/users/{member['id']}/permissions",
        json={"permissions": ["admin:everything"]},
    )
    mode = client.put(
        "/api/v1/admin/settings",
        json={"signup_mode": "open_shell", "max_upload_size_bytes": 1024 * 1024},
    )

    assert permission.status_code == 400
    assert mode.status_code == 400


def test_server_launcher_accepts_lan_and_rejects_public_bind(tmp_path, monkeypatch):
    """Le lanceur accepte un bind LAN explicite mais refuse une adresse publique."""
    from scripts.maintenance import server_control

    configuration_path = tmp_path / "server.json"
    monkeypatch.setattr(server_control, "SERVER_CONFIG", configuration_path)
    configuration_path.write_text('{"host": "0.0.0.0", "port": 8123}', encoding="utf-8")
    assert server_control.load_server_binding() == ("0.0.0.0", 8123)

    configuration_path.write_text('{"host": "8.8.8.8", "port": 8123}', encoding="utf-8")
    with pytest.raises(ValueError, match="adresse d'écoute publique"):
        server_control.load_server_binding()
