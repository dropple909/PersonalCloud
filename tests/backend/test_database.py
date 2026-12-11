"""Tests des connexions et migrations SQLite."""

from pathlib import Path

from app.database.connection import connect
from app.database.migrations import apply_migrations


def test_database_connection_enables_foreign_keys(database):
    """Une connexion configurée doit refuser une relation utilisateur inconnue."""
    assert database.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert database.execute("PRAGMA journal_mode").fetchone()[0].casefold() == "wal"


def test_migrations_create_tables_once(settings):
    """Les migrations créent les tables requises et sont idempotentes."""
    connection = connect(settings.database_path)
    try:
        first_run = apply_migrations(connection, settings.migrations_path)
        second_run = apply_migrations(connection, settings.migrations_path)
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    finally:
        connection.close()

    assert first_run == [
        "0001_initial_schema",
        "0002_file_storage",
        "0003_administration",
    ]
    assert second_run == []
    assert {
        "users",
        "permissions",
        "sessions",
        "settings",
        "audit_logs",
        "storage_entries",
        "login_rate_limits",
    } <= tables
    assert {"approval_status", "last_login_at"} <= user_columns


def test_connection_creates_database_parent(tmp_path: Path):
    """Le dossier parent est créé à l'ouverture, sans base préexistante."""
    database_path = tmp_path / "new" / "nested" / "cloud.db"
    connection = connect(database_path)
    try:
        assert database_path.is_file()
    finally:
        connection.close()


def test_additive_migration_preserves_existing_settings(settings, tmp_path: Path):
    """Une migration suivante peut ajouter un champ sans perdre les anciennes lignes."""
    migrations_path = tmp_path / "migrations"
    migrations_path.mkdir()
    initial_migration = settings.migrations_path / "0001_initial_schema.sql"
    (migrations_path / initial_migration.name).write_text(
        initial_migration.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    connection = connect(settings.database_path)
    try:
        apply_migrations(connection, migrations_path)
        connection.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("language", "fr", "2026-12-10T00:00:00+00:00"),
        )
        connection.commit()
        (migrations_path / "0002_add_settings_description.sql").write_text(
            "ALTER TABLE settings ADD COLUMN description TEXT NOT NULL DEFAULT '';",
            encoding="utf-8",
        )

        applied = apply_migrations(connection, migrations_path)
        stored_setting = connection.execute(
            "SELECT key, value, description FROM settings WHERE key = ?",
            ("language",),
        ).fetchone()
    finally:
        connection.close()

    assert applied == ["0002_add_settings_description"]
    assert tuple(stored_setting) == ("language", "fr", "")


def test_storage_migration_preserves_existing_users_and_grants_shared_read(
    settings,
    tmp_path: Path,
):
    """La migration de stockage garde les comptes et ajoute les droits partagés requis."""
    from app.auth.passwords import hash_password

    migrations_path = tmp_path / "migrations"
    migrations_path.mkdir()
    for migration_name in ("0001_initial_schema.sql",):
        source = settings.migrations_path / migration_name
        (migrations_path / migration_name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    connection = connect(settings.database_path)
    try:
        apply_migrations(connection, migrations_path)
        legacy_password_hash = hash_password("UnMotDePasseTresSolide-2026")
        connection.executemany(
            """
            INSERT INTO users (
                username, display_name, password_hash, is_admin, is_active,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            [
                ("admin", "Administrateur", legacy_password_hash, 1, "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
                ("member", "Membre", legacy_password_hash, 0, "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
            ],
        )
        connection.commit()
        member_id = connection.execute(
            "SELECT id FROM users WHERE username = 'member'"
        ).fetchone()["id"]
        migration = settings.migrations_path / "0002_file_storage.sql"
        (migrations_path / migration.name).write_text(
            migration.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

        applied = apply_migrations(connection, migrations_path)
        preserved_user = connection.execute(
            "SELECT username FROM users WHERE id = ?", (member_id,)
        ).fetchone()
        shared_permissions = {
            row["permission"]
            for row in connection.execute(
                "SELECT permission FROM permissions WHERE user_id = ? AND granted = 1",
                (member_id,),
            )
        }
        storage_table = connection.execute(
            "SELECT name FROM sqlite_master WHERE name = ?", ("storage_entries",)
        ).fetchone()
    finally:
        connection.close()

    assert applied == ["0002_file_storage"]
    assert preserved_user["username"] == "member"
    assert {"files:list_shared", "files:read_shared"} <= shared_permissions
    assert storage_table["name"] == "storage_entries"