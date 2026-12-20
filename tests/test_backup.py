import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.operations.backup import BackupError, create_backup, restore_backup, verify_backup
from app.repositories.database import Database, SCHEMA_VERSION


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database_path = self.root / "data" / "farmweave.sqlite3"
        Database(self.database_path).migrate()
        with closing(sqlite3.connect(self.database_path)) as conn:
            conn.execute(
                "INSERT INTO assets (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("ASSET-BACKUP-1", "Backup test sensor", "sensor", "manual_only", "READ_ONLY_UNVERIFIED", "[]", "Field A", "MANUAL", "2026-12-17T00:00:00Z", "2026-12-17T00:00:00Z"),
            )
            conn.commit()
        self.backup_dir = self.root / "backups"

    def tearDown(self):
        self.temp.cleanup()

    def test_create_backup_uses_sqlite_snapshot_and_manifest(self):
        result = create_backup(self.database_path, self.backup_dir)
        verification = verify_backup(result["path"])
        self.assertTrue(verification["valid"])
        self.assertEqual(verification["schema_version"], SCHEMA_VERSION)
        self.assertTrue(Path(result["manifest"]).is_file())
        with closing(sqlite3.connect(result["path"])) as conn:
            self.assertEqual(conn.execute("SELECT name FROM assets WHERE id='ASSET-BACKUP-1'").fetchone()[0], "Backup test sensor")

    def test_verification_rejects_tampered_backup(self):
        result = create_backup(self.database_path, self.backup_dir)
        with Path(result["path"]).open("ab") as stream:
            stream.write(b"tamper")
        with self.assertRaisesRegex(BackupError, "SHA-256"):
            verify_backup(result["path"])

    def test_restore_is_verified_atomic_and_preserves_rollback_copy(self):
        result = create_backup(self.database_path, self.backup_dir)
        with closing(sqlite3.connect(self.database_path)) as conn:
            conn.execute("DELETE FROM assets WHERE id='ASSET-BACKUP-1'")
            conn.commit()
        restored = restore_backup(result["path"], self.database_path, self.root / "rollback")
        self.assertTrue(restored["restored"])
        self.assertEqual(restored["schema_version"], SCHEMA_VERSION)
        self.assertIsNotNone(restored["rollback_backup"])
        with closing(sqlite3.connect(self.database_path)) as conn:
            self.assertEqual(conn.execute("SELECT name FROM assets WHERE id='ASSET-BACKUP-1'").fetchone()[0], "Backup test sensor")

    def test_restore_migrates_older_supported_backup_before_replacement(self):
        old_path = self.root / "old-v7.sqlite3"
        Database(old_path).migrate()
        with closing(sqlite3.connect(old_path)) as conn:
            conn.execute("DROP TABLE adapter_conformance_runs")
            conn.execute("DROP TABLE device_heartbeats")
            conn.execute("PRAGMA user_version=7")
            conn.commit()
        # Older input is verified with its own explicit v1 manifest shape.
        from app.operations.backup import _database_report, _atomic_write_json, sha256_file
        report = _database_report(old_path)
        manifest = {
            "format": "farmweave-sqlite-backup-v1", "created_at": "2026-12-17T00:00:00Z",
            "application_version": "0.9.0", "database_file": old_path.name,
            "size_bytes": old_path.stat().st_size, "sha256": sha256_file(old_path), **report,
        }
        _atomic_write_json(old_path.with_suffix(old_path.suffix + ".manifest.json"), manifest)
        target = self.root / "restored.sqlite3"
        restored = restore_backup(old_path, target, self.root / "rollback-old")
        self.assertEqual(restored["schema_version"], SCHEMA_VERSION)
        with closing(sqlite3.connect(target)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("device_heartbeats", tables)

    def test_retention_prunes_old_backup_and_manifest_pairs(self):
        results = [create_backup(self.database_path, self.backup_dir, retention=1) for _ in range(3)]
        backups = list(self.backup_dir.glob("farmweave-*.sqlite3"))
        manifests = list(self.backup_dir.glob("farmweave-*.sqlite3.manifest.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(len(manifests), 1)
        self.assertTrue(Path(results[-1]["path"]).exists())


    def test_verify_rejects_malformed_manifest_fields(self):
        result = create_backup(self.database_path, self.backup_dir)
        manifest_path = Path(result["manifest"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["schema_version"] = "not-a-number"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(BackupError, "metadata is invalid"):
            verify_backup(result["path"])

    def test_retention_limits_are_validated(self):
        with self.assertRaises(BackupError):
            create_backup(self.database_path, self.backup_dir, retention=0)


if __name__ == "__main__":
    unittest.main()
