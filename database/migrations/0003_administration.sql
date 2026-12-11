-- Ajoute l'état de validation et la dernière connexion sans réécrire les comptes existants.
ALTER TABLE users ADD COLUMN last_login_at TEXT;
ALTER TABLE users ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'approved'
    CHECK (approval_status IN ('pending', 'approved', 'rejected'));

-- Les empreintes de clés de limitation ne conservent ni IP ni nom d'utilisateur brut.
CREATE TABLE login_rate_limits (
    key_hash TEXT PRIMARY KEY,
    failure_count INTEGER NOT NULL DEFAULT 0 CHECK (failure_count >= 0),
    window_started_at TEXT NOT NULL,
    blocked_until TEXT
);

-- L'inscription publique est désactivée jusqu'à ce qu'un administrateur la configure.
INSERT OR IGNORE INTO settings (key, value, updated_at)
VALUES ('signup_mode', 'disabled', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));

CREATE INDEX idx_users_approval_status ON users(approval_status, is_active);
CREATE INDEX idx_audit_logs_event_created ON audit_logs(event, created_at);
