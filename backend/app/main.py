"""Point d'entrée FastAPI et assemblage des routeurs de l'API."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.auth import router as auth_router
from app.api.routes.admin import router as admin_router
from app.api.routes.files import router as files_router
from app.api.routes.health import router as health_router
from app.core.config import PROJECT_ROOT, Settings
from app.database.bootstrap import initialize_database
from app.database.connection import connect
from app.auth.sessions import cleanup_sessions
from app.storage.service import LocalStorage


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construit une API configurable, notamment pour isoler les tests."""
    application_settings = settings or Settings.from_environment()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        # Le service n'accepte aucune requête avant que le schéma SQLite soit prêt.
        application_settings = application.state.settings
        initialize_database(application_settings)
        connection = connect(application_settings.database_path)
        try:
            cleanup_sessions(connection)
            saved_upload_limit = connection.execute(
                "SELECT value FROM settings WHERE key = 'server.max_upload_size_bytes'"
            ).fetchone()
            if saved_upload_limit is not None:
                stored_limit = int(saved_upload_limit["value"])
                if 1024 <= stored_limit <= 2 * 1024 * 1024 * 1024:
                    application.state.storage.max_upload_size_bytes = stored_limit
        finally:
            connection.close()
        yield

    application = FastAPI(
        title="Personal Cloud API",
        version="0.1.0-alpha.1",
        lifespan=lifespan,
    )
    application.state.settings = application_settings
    application.state.storage = LocalStorage(application_settings.max_upload_size_bytes)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(files_router, prefix="/api/v1")
    application.include_router(admin_router, prefix="/api/v1")

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        """Limite les requêtes multipart avant parsing et ajoute des en-têtes défensifs."""
        if request.method == "POST" and request.url.path == "/api/v1/files/upload":
            content_length = request.headers.get("content-length")
            if content_length is None:
                return JSONResponse(
                    status_code=411,
                    content={"detail": "La taille de la requête doit être indiquée."},
                )
            try:
                request_size = int(content_length)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Taille de requête invalide."})
            # La marge couvre les en-têtes multipart; le flux de fichier a sa propre limite stricte.
            upload_limit = request.app.state.storage.max_upload_size_bytes
            if request_size > upload_limit + 1024 * 1024:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "La requête dépasse la limite de téléversement."},
                )

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        return response

    async def unknown_api_route() -> JSONResponse:
        """Empêche un chemin API inconnu de tomber sur le frontend statique."""
        return JSONResponse(
            status_code=404,
            content={"detail": "Route API introuvable."},
        )

    application.add_api_route(
        "/api/v1",
        unknown_api_route,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    application.add_api_route(
        "/api/v1/{unmatched_path:path}",
        unknown_api_route,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )

    # Le frontend reste dans son propre dossier, mais partage l'origine HTTP de l'API.
    application.mount(
        "/",
        StaticFiles(directory=PROJECT_ROOT / "frontend", html=True),
        name="frontend",
    )
    return application


app = create_app()
