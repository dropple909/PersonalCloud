"""Parcours navigateur du panneau admin sur un serveur et des données temporaires."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from app.core.config import PROJECT_ROOT, Settings
from app.database.bootstrap import initialize_database
from app.database.connection import connect
from app.main import create_app
from app.users.service import UserService


PASSWORD = "UnMotDePasseTresSolide-2026"


@pytest.fixture
def admin_server(tmp_path: Path):
    """Démarre une instance locale isolée; tous ses fichiers sont sous tmp_path."""
    settings = Settings(
        database_path=tmp_path / "database" / "e2e.db",
        users_path=tmp_path / "users",
        migrations_path=PROJECT_ROOT / "database" / "migrations",
        shared_path=tmp_path / "shared" / "public",
        max_upload_size_bytes=1024 * 1024,
        session_ttl_seconds=900,
        session_cookie_secure=False,
    )
    initialize_database(settings)
    connection = connect(settings.database_path)
    try:
        users = UserService(settings.users_path)
        admin = users.create_user(
            connection,
            "e2e-admin",
            "Administrateur E2E",
            PASSWORD,
            is_admin=True,
        )
        users.create_user(
            connection,
            "e2e-member",
            "Membre E2E",
            PASSWORD,
            actor_user_id=admin["id"],
        )
    finally:
        connection.close()

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), log_level="error", access_log=False)
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        raise RuntimeError("Le serveur de test E2E n'a pas démarré.")

    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()


def test_admin_can_sign_in_and_manage_permissions_in_browser(admin_server):
    """Le panneau se charge, liste les comptes et enregistre l'éditeur de droits."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1365, "height": 900})
        page.goto(admin_server, wait_until="networkidle")
        page.locator("#login-username").fill("e2e-admin")
        page.locator("#login-password").fill(PASSWORD)
        page.get_by_role("button", name="Se connecter").click()
        page.locator('[data-user-name]').wait_for()

        page.locator('[data-view="admin"]').click()
        page.locator('[data-admin-panel]').wait_for(state="visible")
        assert page.get_by_role("heading", name="Administration").is_visible()
        assert page.locator("[data-server-status]").inner_text() == "Serveur actif"

        page.locator('[data-admin-tab="users"]').click()
        page.get_by_text("@e2e-member").wait_for()
        page.locator('[data-admin-tab="permissions"]').click()
        page.locator('[data-permission-user]').select_option(label="Membre E2E (@e2e-member)")
        permission = page.locator('[data-permission-options] input[value="files:list_own"]')
        permission.wait_for()
        permission.uncheck()
        page.locator('[data-permission-form] button[type="submit"]').click()
        page.get_by_text("Permissions enregistrées.").wait_for()

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator('[data-admin-tab="audit"]').click()
        assert page.locator('[data-admin-view="audit"]').is_visible()
        assert page.locator("body").evaluate(
            "element => element.scrollWidth <= document.documentElement.clientWidth"
        )
        browser.close()


def test_html_from_wrong_api_server_is_not_shown_to_user(admin_server):
    """Reproduit « Cannot GET /api/v1/auth/me » sans l'afficher dans l'interface."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route(
            "**/api/v1/auth/me",
            lambda route: route.fulfill(
                status=404,
                content_type="text/html",
                body=(
                    "<!DOCTYPE html><html lang=\"en\"><head><title>Error</title>"
                    "</head><body><pre>Cannot GET /api/v1/auth/me</pre></body></html>"
                ),
            ),
        )

        page.goto(admin_server, wait_until="networkidle")
        error = page.locator("[data-login-error]").inner_text()
        password = page.locator("#login-password")

        assert error == (
            "Le serveur a répondu dans un format inattendu. "
            "Vérifiez que Personal Cloud est bien démarré."
        )
        assert "Cannot GET" not in page.locator("body").inner_text()
        assert "<!DOCTYPE" not in page.locator("body").inner_text()
        assert password.input_value() == ""
        assert password.get_attribute("type") == "password"
        browser.close()
