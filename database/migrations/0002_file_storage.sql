-- Les fichiers restent sur disque; SQLite ne conserve que leur index et leurs métadonnées.
CREATE TABLE storage_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    storage_root TEXT NOT NULL,
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    relative_path TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('file', 'directory')),
    size_bytes INTEGER NOT NULL DEFAULT 0 CHECK (size_bytes >= 0),
    media_type TEXT NOT NULL,
    modified_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (storage_root, relative_path)
);

CREATE INDEX idx_storage_entries_owner ON storage_entries(owner_user_id, relative_path);
CREATE INDEX idx_storage_entries_root ON storage_entries(storage_root, relative_path);

-- Les comptes existants peuvent lire le partage public; l'écriture reste réservée à l'admin.
INSERT OR IGNORE INTO permissions (user_id, permission, granted, created_at)
SELECT id, 'files:list_shared', 1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM users WHERE is_admin = 0 AND is_active = 1 AND deleted_at IS NULL;

INSERT OR IGNORE INTO permissions (user_id, permission, granted, created_at)
SELECT id, 'files:read_shared', 1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM users WHERE is_admin = 0 AND is_active = 1 AND deleted_at IS NULL;