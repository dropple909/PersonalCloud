"""Configuration locale du backend, fournie par l'environnement ou des valeurs sûres."""

from __future__ import annotations

import os
import ipaddress
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _environment_flag(name: str, default: bool) -> bool:
    """Convertit les valeurs textuelles courantes d'une variable en booléen."""
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Valeurs de configuration immuables partagées par une instance API."""

    database_path: Path
    users_path: Path
    migrations_path: Path
    shared_path: Path
    max_upload_size_bytes: int = 25 * 1024 * 1024
    session_ttl_seconds: int = 12 * 60 * 60
    session_cookie_name: str = "personal_cloud_session"
    session_cookie_secure: bool = False
    bind_address: str = "127.0.0.1"
    server_port: int = 8000

    @classmethod
    def from_environment(cls) -> Settings:
        """Construit les chemins depuis l'environnement sans exposer de secrets."""
        database_path = Path(
            os.getenv("PERSONAL_CLOUD_DATABASE", PROJECT_ROOT / "database" / "cloud.db")
        ).expanduser()
        users_path = Path(
            os.getenv("PERSONAL_CLOUD_USERS_PATH", PROJECT_ROOT / "users")
        ).expanduser()
        migrations_path = Path(
            os.getenv(
                "PERSONAL_CLOUD_MIGRATIONS_PATH",
                PROJECT_ROOT / "database" / "migrations",
            )
        ).expanduser()
        shared_path = Path(
            os.getenv("PERSONAL_CLOUD_SHARED_PATH", PROJECT_ROOT / "shared" / "public")
        ).expanduser()
        max_upload_size_bytes = int(
            os.getenv("PERSONAL_CLOUD_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024))
        )
        if not 1 <= max_upload_size_bytes <= 2 * 1024 * 1024 * 1024:
            raise ValueError("PERSONAL_CLOUD_MAX_UPLOAD_BYTES doit être entre 1 et 2 Gio.")
        session_ttl_seconds = int(os.getenv("PERSONAL_CLOUD_SESSION_TTL", str(12 * 60 * 60)))
        if session_ttl_seconds < 60:
            raise ValueError("PERSONAL_CLOUD_SESSION_TTL doit être d'au moins 60 secondes.")
        bind_address = os.getenv("PERSONAL_CLOUD_BIND_ADDRESS", "127.0.0.1").strip()
        if bind_address != "0.0.0.0":
            try:
                address = ipaddress.ip_address(bind_address)
            except ValueError as error:
                if bind_address != "localhost":
                    raise ValueError("PERSONAL_CLOUD_BIND_ADDRESS doit être une adresse locale ou privée.") from error
            else:
                if not (address.is_private or address.is_loopback or address.is_link_local):
                    raise ValueError("PERSONAL_CLOUD_BIND_ADDRESS ne peut pas être une adresse publique.")
        server_port = int(os.getenv("PERSONAL_CLOUD_SERVER_PORT", "8000"))
        if not 1 <= server_port <= 65535:
            raise ValueError("PERSONAL_CLOUD_SERVER_PORT doit être entre 1 et 65535.")

        return cls(
            database_path=database_path,
            users_path=users_path,
            migrations_path=migrations_path,
            shared_path=shared_path,
            max_upload_size_bytes=max_upload_size_bytes,
            session_ttl_seconds=session_ttl_seconds,
            session_cookie_name=os.getenv(
                "PERSONAL_CLOUD_SESSION_COOKIE", "personal_cloud_session"
            ),
            session_cookie_secure=_environment_flag(
                "PERSONAL_CLOUD_COOKIE_SECURE", default=False
            ),
            bind_address=bind_address,
            server_port=server_port,
        )