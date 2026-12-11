"""Application atomique des fichiers SQL versionnés."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path


MIGRATION_NAME = re.compile(r"\d{4}_[a-z0-9_]+\Z")


def apply_migrations(connection: sqlite3.Connection, migrations_path: Path) -> list[str]:
    """Applique une seule fois chaque migration, dans l'ordre de son nom."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )
        """
    )
    connection.commit()
    migrations_path.mkdir(parents=True, exist_ok=True)
    applied_versions = {
        row["version"]
        for row in connection.execute("SELECT version FROM schema_migrations")
    }
    applied_now: list[str] = []

    for migration_file in sorted(migrations_path.glob("*.sql")):
        version = migration_file.stem
        if not MIGRATION_NAME.fullmatch(version):
            raise ValueError(f"Nom de migration invalide : {migration_file.name}")
        if version in applied_versions:
            continue

        migration_sql = migration_file.read_text(encoding="utf-8")
        escaped_version = version.replace("'", "''")
        # Le BEGIN explicite garde le DDL et son enregistrement dans la même transaction.
        script = f"""
        BEGIN IMMEDIATE;
        {migration_sql}
        INSERT INTO schema_migrations (version) VALUES ('{escaped_version}');
        COMMIT;
        """
        try:
            connection.executescript(script)
        except sqlite3.Error:
            if connection.in_transaction:
                connection.rollback()
            raise
        applied_now.append(version)

    return applied_now