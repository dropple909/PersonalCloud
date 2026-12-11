from __future__ import annotations

import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXCLUDED_PARTS = {".git", "__pycache__", "backups", "dist", "logs", "shared", "users"}
EXCLUDED_NAMES = {
    ".env",
    "account.json",
    "id_ed25519",
    "id_rsa",
    "profile.json",
    "secrets.json",
}
EXCLUDED_SUFFIXES = {".db", ".key", ".p12", ".pem", ".pfx", ".sqlite", ".sqlite3"}
VERSION_PATTERN = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?\Z")


def is_distribution_file(relative_path: str) -> bool:
    path = PurePosixPath(relative_path)
    parts = {part.casefold() for part in path.parts}
    name = path.name.casefold()
    suffix = path.suffix.casefold()

    if parts & EXCLUDED_PARTS or name in EXCLUDED_NAMES or suffix in EXCLUDED_SUFFIXES:
        return False
    if name.startswith(".env.") or name.endswith(".local.json"):
        return False
    if re.search(r"\.(?:db|sqlite|sqlite3)-(?:wal|shm|journal)\Z", name):
        return False
    if suffix == ".json" and "config" in parts and any(
        marker in name for marker in ("secret", "credential", "token")
    ):
        return False
    return True


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
    )
    return [entry.decode("utf-8") for entry in result.stdout.split(b"\0") if entry]


def build_archive(version: str) -> Path:
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError("La version doit respecter SemVer, par exemple 0.1.0-alpha.1.")

    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    if status.stdout.strip():
        raise ValueError("La copie de travail doit être propre avant une distribution.")

    sources = [path for path in tracked_files() if is_distribution_file(path)]
    if not sources:
        raise ValueError("Aucun fichier source suivi par Git n’est disponible.")

    output_directory = PROJECT_ROOT / "dist"
    output_directory.mkdir(exist_ok=True)
    output_path = output_directory / f"PersonalCloud-{version}.zip"
    if output_path.exists():
        raise FileExistsError(f"L’archive existe déjà : {output_path}")

    prefix = f"PersonalCloud-{version}/"
    with zipfile.ZipFile(output_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative_path in sources:
            source = PROJECT_ROOT / Path(relative_path)
            if source.is_symlink():
                raise ValueError(f"Les liens symboliques ne sont pas distribués : {relative_path}")
            if not source.is_file():
                continue
            archive.write(source, arcname=prefix + PurePosixPath(relative_path).as_posix())

    with zipfile.ZipFile(output_path) as archive:
        members = archive.namelist()
        if archive.testzip() is not None or any(
            not is_distribution_file(name.removeprefix(prefix))
            for name in members
            if name.startswith(prefix)
        ):
            output_path.unlink()
            raise ValueError("L’archive générée a échoué à la validation de sécurité.")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Créer un ZIP de release sans données runtime.")
    parser.add_argument("--version", required=True, help="Version SemVer, sans préfixe v")
    arguments = parser.parse_args()

    try:
        archive_path = build_archive(arguments.version)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Échec de création de l’archive : {error}", file=sys.stderr)
        return 1

    print(archive_path.relative_to(PROJECT_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())