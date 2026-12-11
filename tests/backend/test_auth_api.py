"""Tests HTTP des routes publiques et de l'authentification par session."""

import pytest

from app.auth.passwords import verify_password
from app.database.connection import connect
from app.cli import create_default_admin, create_initial_admin
from app.users.service import UserPermissionError, UserService


def create_admin(settings) -> None:
    """Prépare un administrateur de test dans la base isolée du client."""
    connection = connect(settings.database_path)
    try:
        UserService(settings.users_path).create_user(
            connection,
            username="admin",
            display_name="Administrateur",
            password="UnMotDePasseTresSolide-2026",
            is_admin=True,
        )
    finally:
        connection.close()


def test_health_and_info_routes(client):
    """Les routes de diagnostic répondent sans authentification ni données privées."""
    health = client.get("/api/v1/health")
    info = client.get("/api/v1/info")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert info.status_code == 200
    assert info.json()["name"] == "Personal Cloud API"
    assert health.headers["x-content-type-options"] == "nosniff"


def test_unknown_api_route_returns_json_not_frontend_html(client):
    """Un chemin API inexistant reste une erreur JSON, jamais la page statique."""
    response = client.get("/api/v1/auth/missing-endpoint")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": "Route API introuvable."}
    assert "Cannot GET" not in response.text


def test_login_sets_httponly_cookie_me_and_logout_revokes_session(client, settings):
    """Le cookie est HttpOnly; le jeton brut ne figure ni en base ni dans les réponses."""
    create_admin(settings)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "UnMotDePasseTresSolide-2026"},
    )

    assert login.status_code == 200
    assert login.json()["username"] == "admin"
    assert "password_hash" not in login.json()
    cookie_header = login.headers["set-cookie"].casefold()
    assert "httponly" in cookie_header
    assert "samesite=strict" in cookie_header
    assert "/api/v1" in cookie_header
    token = client.cookies.get(settings.session_cookie_name)

    current_user = client.get("/api/v1/auth/me")
    assert current_user.status_code == 200
    assert current_user.json()["is_admin"] is True

    connection = connect(settings.database_path)
    try:
        stored_session = connection.execute("SELECT token_hash FROM sessions").fetchone()
        stored_password = connection.execute("SELECT password_hash FROM users").fetchone()[0]
    finally:
        connection.close()
    assert stored_session["token_hash"] != token
    assert verify_password("UnMotDePasseTresSolide-2026", stored_password)

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_invalid_and_unknown_credentials_share_same_error(client, settings):
    """Les identifiants inconnus ne reçoivent pas de réponse différente."""
    create_admin(settings)
    known_user_failure = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "mauvais-mot-de-passe"},
    )
    unknown_user_failure = client.post(
        "/api/v1/auth/login",
        json={"username": "unknown", "password": "mauvais-mot-de-passe"},
    )

    assert known_user_failure.status_code == unknown_user_failure.status_code == 401
    assert known_user_failure.json() == unknown_user_failure.json()
    assert "password" not in known_user_failure.text.casefold()


def test_suspended_account_cannot_log_in_or_use_existing_session(client, settings):
    """La suspension invalide les sessions et bloque toute nouvelle connexion."""
    create_admin(settings)
    connection = connect(settings.database_path)
    try:
        user = UserService(settings.users_path).create_user(
            connection,
            "member",
            "Membre",
            "UnMotDePasseTresSolide-2026",
            actor_user_id=1,
        )
    finally:
        connection.close()

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "member", "password": "UnMotDePasseTresSolide-2026"},
    )
    assert login.status_code == 200

    connection = connect(settings.database_path)
    try:
        UserService(settings.users_path).suspend_user(
            connection,
            user["id"],
            actor_user_id=1,
        )
    finally:
        connection.close()

    # Le cookie créé avant la suspension doit déjà avoir été révoqué.
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.clear()
    denied = client.post(
        "/api/v1/auth/login",
        json={"username": "member", "password": "UnMotDePasseTresSolide-2026"},
    )
    assert denied.status_code == 401


def test_login_rejects_extra_fields_and_too_short_username(client):
    """La validation de schéma empêche les champs inattendus d'être ignorés."""
    extra_field = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "secret", "is_admin": True},
    )
    short_username = client.post(
        "/api/v1/auth/login",
        json={"username": "x", "password": "secret"},
    )

    assert extra_field.status_code == 422
    assert short_username.status_code == 422


def test_profile_admin_import_hashes_password_and_sanitizes_json(settings):
    """Un profil local importe son admin une seule fois sans laisser son secret en clair."""
    from app.cli import import_profile_admin

    profile_directory = settings.users_path / "admin"
    profile_directory.mkdir(parents=True)
    profile_path = profile_directory / "profile.json"
    profile_path.write_text(
        '{"username":"admin","password":"AdminServeur","role":"admin"}',
        encoding="utf-8",
    )

    imported = import_profile_admin(settings, "admin")

    connection = connect(settings.database_path)
    try:
        admin = connection.execute(
            "SELECT username, is_admin, password_hash FROM users"
        ).fetchone()
    finally:
        connection.close()

    assert imported == "admin"
    assert admin["username"] == "admin"
    assert admin["is_admin"] == 1
    assert verify_password("AdminServeur", admin["password_hash"])

    sanitized = profile_path.read_text(encoding="utf-8")
    assert "password" not in sanitized
    with pytest.raises(UserPermissionError):
        import_profile_admin(settings, "admin")


def test_default_admin_bootstrap_creates_admin_only_once(settings):
    """La release crée l'administrateur public une seule fois."""
    assert create_default_admin(settings) is True

    connection = connect(settings.database_path)
    try:
        admin = connection.execute(
            "SELECT username, is_admin, password_hash FROM users"
        ).fetchone()
    finally:
        connection.close()

    assert admin["username"] == "Admin".casefold()
    assert admin["is_admin"] == 1
    assert verify_password("AdminServeur", admin["password_hash"])
    assert create_default_admin(settings) is False


def test_initial_admin_bootstrap_creates_only_the_first_admin(settings):
    """Le bootstrap crée un administrateur choisi, puis refuse toute répétition."""
    chosen_password = "ChoisiLorsDeLInstallation-2026"
    create_initial_admin(settings, "first_admin", chosen_password)

    connection = connect(settings.database_path)
    try:
        admin = connection.execute(
            "SELECT username, is_admin, password_hash FROM users"
        ).fetchone()
    finally:
        connection.close()

    assert admin["username"] == "first_admin"
    assert admin["is_admin"] == 1
    assert verify_password(chosen_password, admin["password_hash"])
    with pytest.raises(UserPermissionError):
        create_initial_admin(settings, "second_admin", chosen_password)