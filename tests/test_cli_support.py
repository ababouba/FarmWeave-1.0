import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from app.repositories.database import Database
from app.security.auth import AuthManager

ROOT = Path(__file__).resolve().parents[1]
class CliSupportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.db_path = self.base / "state" / "farmweave.sqlite3"
        self.data_dir = self.base / "state" / "data"
        self.env = os.environ.copy()
        self.env.update({
            "FARMW_DB_PATH": str(self.db_path),
            "FARMW_DATA_DIR": str(self.data_dir),
            "FARMW_PORT": "0",
            "PYTHONUTF8": "1",
        })

    def tearDown(self):
        self.temp.cleanup()

    def command(self, *args):
        return subprocess.run(
            [sys.executable, "run.py", *args],
            cwd=ROOT,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )


    def test_legacy_setup_token_command_explains_tokenless_first_account(self):
        first = self.command("--show-setup-token")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn("No setup token is required", first.stdout)
        self.assertIn("first local account", first.stdout)
        self.assertIn("SUPERVISOR", first.stdout)
        self.assertFalse((self.data_dir / "bootstrap-token.txt").exists())

        manager = AuthManager(Database(self.db_path), self.data_dir)
        user, _headers = manager.bootstrap(None, "first.supervisor", "Correct-Horse-Battery-2026!", "First Supervisor")
        self.assertEqual(user["role"], "SUPERVISOR")

        after_setup = self.command("--show-setup-token")
        self.assertEqual(after_setup.returncode, 0, after_setup.stdout + after_setup.stderr)
        self.assertIn("Initial setup is already complete", after_setup.stdout)

    def test_doctor_reports_healthy_local_installation_without_printing_token(self):
        result = self.command("--doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[OK] Python version", result.stdout)
        self.assertIn("[OK] SQLite integrity: ok", result.stdout)
        self.assertIn("setup required", result.stdout)
        self.assertIn("first local account", result.stdout)
        self.assertIn("SUPERVISOR", result.stdout)


    def test_support_cli_does_not_mark_live_maintenance_as_interrupted(self):
        # The helper must not construct FarmWeaveService, whose normal server-start
        # recovery would otherwise classify a live server's RUNNING record as stale.
        database = Database(self.db_path)
        database.migrate()
        with database.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO maintenance_runs
                   (id,trigger_source,status,started_at,completed_at,duration_ms,expired_count,result_json,error_code,error_message)
                   VALUES('live-run','SCHEDULED','RUNNING','2026-12-17T10:00:00Z',NULL,0,0,'{}',NULL,NULL)"""
            )

        compatibility_result = self.command("--show-setup-token")
        self.assertEqual(compatibility_result.returncode, 0, compatibility_result.stdout + compatibility_result.stderr)
        self.assertIn("No setup token is required", compatibility_result.stdout)
        with database.connection() as conn:
            status_after_token = conn.execute("SELECT status FROM maintenance_runs WHERE id='live-run'").fetchone()[0]
        self.assertEqual(status_after_token, "RUNNING")

        doctor_result = self.command("--doctor")
        self.assertEqual(doctor_result.returncode, 0, doctor_result.stdout + doctor_result.stderr)
        with database.connection() as conn:
            status_after_doctor = conn.execute("SELECT status FROM maintenance_runs WHERE id='live-run'").fetchone()[0]
        self.assertEqual(status_after_doctor, "RUNNING")

    def test_legacy_setup_token_command_is_marked_compatibility_and_doctor_is_documented(self):
        result = self.command("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Legacy compatibility command", result.stdout)
        self.assertIn("--doctor", result.stdout)


if __name__ == "__main__":
    unittest.main()
