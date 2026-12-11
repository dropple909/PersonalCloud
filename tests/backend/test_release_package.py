import unittest

from scripts.maintenance.build_release_zip import is_distribution_file


class ReleasePackageFilterTests(unittest.TestCase):
    def test_excludes_runtime_and_personal_data(self) -> None:
        excluded_paths = (
            "users/alex/Documents/private.txt",
            "users/admin/profile.json",
            "users/alex/account.json",
            "shared/public/share.txt",
            "database/cloud.db",
            "database/cloud.sqlite3-wal",
            "backups/users/archive.zip",
            "logs/server/server.log",
            "config/secrets.json",
            "config/credentials.json",
            "config/server.local.json",
            ".env.production",
            "keys/private.pem",
            "keys/private.p12",
            "keys/id_ed25519",
        )

        for path in excluded_paths:
            with self.subTest(path=path):
                self.assertFalse(is_distribution_file(path))

    def test_includes_source_and_safe_configuration(self) -> None:
        included_paths = (
            "backend/app/main.py",
            "config/server.json",
            "database/migrations/0001_initial.sql",
            "docs/SECURITY.md",
        )

        for path in included_paths:
            with self.subTest(path=path):
                self.assertTrue(is_distribution_file(path))


if __name__ == "__main__":
    unittest.main()