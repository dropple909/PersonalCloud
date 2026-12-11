"""Création de répertoires utilisateurs avec des droits d'accès privés."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess


def _current_windows_user_sid() -> str:
    """Obtient le SID Windows courant, indépendant de la langue du système."""
    result = subprocess.run(
        ["whoami.exe", "/user", "/fo", "csv", "/nh"],
        check=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
    )
    row = next(csv.reader([result.stdout.strip()]), [])
    if len(row) < 2 or not row[1].startswith("S-"):
        raise OSError("Impossible d'identifier le compte Windows courant.")
    return row[1]


def _restrict_windows_directory(directory: Path) -> None:
    """Retire l'héritage puis autorise le compte courant, SYSTEM et les admins."""
    user_sid = _current_windows_user_sid()
    permissions = (
        f"*{user_sid}:(OI)(CI)F",
        "*S-1-5-18:(OI)(CI)F",
        "*S-1-5-32-544:(OI)(CI)F",
    )
    subprocess.run(
        [
            "icacls.exe",
            str(directory),
            "/inheritance:r",
            "/grant:r",
            *permissions,
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
    )


def write_user_profile(
    users_path: Path,
    username: str,
    *,
    display_name: str,
    password: str | None = None,
    is_admin: bool,
) -> None:
    """Écrit les métadonnées du compte et conserve le secret demandé en clair."""
    user_directory = users_path / username
    profile_path = user_directory / "profile.json"
    profile: dict[str, str] = {
        "username": username,
        "role": "admin" if is_admin else "user",
        "display_name": display_name,
    }
    if password is not None:
        profile["password"] = password
    elif profile_path.is_file():
        try:
            existing = json.loads(profile_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and isinstance(existing.get("password"), str):
                profile["password"] = existing["password"]
        except (OSError, json.JSONDecodeError):
            pass
    profile_path.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def create_private_user_directory(
    users_path: Path,
    username: str,
    *,
    display_name: str | None = None,
    password: str | None = None,
    is_admin: bool = False,
) -> Path:
    """Crée le dossier personnel, ses sous-dossiers standards et son profil."""
    users_path.mkdir(parents=True, exist_ok=True)
    user_directory = users_path / username
    was_present = user_directory.exists()
    user_directory.mkdir(exist_ok=True)

    try:
        for child_name in ("Documents", "Images", "Vidéos"):
            (user_directory / child_name).mkdir(exist_ok=True)

        if display_name is not None:
            write_user_profile(
                users_path,
                username,
                display_name=display_name,
                password=password,
                is_admin=is_admin,
            )

        if os.name == "nt":
            _restrict_windows_directory(user_directory)
        else:
            user_directory.chmod(0o700)
    except (OSError, subprocess.SubprocessError):
        # Le dossier nouvellement créé est vide; ne pas laisser un répertoire ouvert.
        if not was_present:
            user_directory.rmdir()
        raise
    return user_directory