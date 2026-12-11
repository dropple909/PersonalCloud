"""Création de répertoires utilisateurs avec des droits d'accès privés."""

from __future__ import annotations

import csv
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


def create_private_user_directory(users_path: Path, username: str) -> Path:
    """Crée le dossier d'un identifiant normalisé et restreint ses permissions."""
    users_path.mkdir(parents=True, exist_ok=True)
    user_directory = users_path / username
    was_present = user_directory.exists()
    user_directory.mkdir(exist_ok=True)

    try:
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