import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from app.repositories.database import Database, SCHEMA_SQL, SCHEMA_VERSION


class DatabaseMigrationTests(unittest.TestCase):
    def test_version_one_database_migrates_to_current_schema_without_losing_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                conn.executescript(SCHEMA_SQL)
                conn.execute("PRAGMA user_version = 1")
                conn.execute(
                    """INSERT INTO assets
                    (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    ("SENSOR-OLD", "Existing sensor", "sensor", "manual_only", "READ_ONLY_UNVERIFIED",
                     '["manual:review_only"]', "Field B", "MANUAL", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
                )
                conn.commit()

            database = Database(path)
            database.migrate()
            database.migrate()

            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertEqual(conn.execute("SELECT name FROM assets WHERE id='SENSOR-OLD'").fetchone()[0], "Existing sensor")
                table = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='sensor_ingest_receipts'"
                ).fetchone()
                self.assertIsNotNone(table)
                adapter_table = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='robot_adapters'"
                ).fetchone()
                integration_table = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='robot_integrations'"
                ).fetchone()
                self.assertIsNotNone(adapter_table)
                self.assertIsNotNone(integration_table)
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='auth_users'").fetchone())
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='auth_sessions'").fetchone())
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='mission_preflight_runs'"
                ).fetchone())
                agent_route_table = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='agent_model_routes'"
                ).fetchone()
                self.assertIsNotNone(agent_route_table)
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='command_event_receipts'"
                ).fetchone())
                runtime_table = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='model_runtime_settings'"
                ).fetchone()
                self.assertIsNotNone(runtime_table)
                runtime_columns = {row[1] for row in conn.execute("PRAGMA table_info(model_runtime_settings)")}
                self.assertTrue({"setting_key", "setting_value", "updated_by", "updated_at"}.issubset(runtime_columns))
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='maintenance_runs'"
                ).fetchone())
                for table in ("agent_runs", "agent_run_steps", "agent_run_events"):
                    self.assertIsNotNone(conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
                    ).fetchone())
                proposal_columns = {row[1] for row in conn.execute("PRAGMA table_info(proposals)").fetchall()}
                self.assertIn("orchestration_run_id", proposal_columns)
                for table in ("agent_chat_conversations", "agent_chat_messages", "agent_chat_attachments"):
                    self.assertIsNotNone(conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
                    ).fetchone())

    def test_version_two_database_migrates_to_current_schema_and_preserves_sensor_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                conn.executescript(SCHEMA_SQL)
                conn.execute(
                    """CREATE TABLE sensor_ingest_receipts (
                        source_id TEXT NOT NULL,
                        external_event_id TEXT NOT NULL,
                        observation_id TEXT NOT NULL,
                        payload_fingerprint TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        PRIMARY KEY(source_id, external_event_id)
                    )"""
                )
                conn.execute("PRAGMA user_version = 2")
                conn.execute(
                    """INSERT INTO assets
                    (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    ("SENSOR-V2", "Existing v2 sensor", "sensor", "manual_only", "READ_ONLY_UNVERIFIED",
                     '["manual:review_only"]', "Field C", "MANUAL", "2026-02-01T00:00:00Z", "2026-02-01T00:00:00Z"),
                )
                conn.commit()
            database = Database(path)
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertEqual(conn.execute("SELECT name FROM assets WHERE id='SENSOR-V2'").fetchone()[0], "Existing v2 sensor")
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sensor_ingest_receipts'").fetchone())
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='robot_integration_checks'").fetchone())
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='mission_preflight_runs'").fetchone())

    def test_version_three_database_migrates_to_current_schema_without_losing_integrations(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v3.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute(
                    """INSERT INTO assets
                    (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    ("UGV-V3", "Existing v3 robot", "ground_robot", "manual_only", "READ_ONLY_UNVERIFIED",
                     '["manual:review_only"]', "Field D", "MANUAL", "2026-03-01T00:00:00Z", "2026-03-01T00:00:00Z"),
                )
                conn.execute("DROP TABLE mission_preflight_runs")
                conn.execute("PRAGMA user_version = 3")
                conn.commit()

            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertEqual(conn.execute("SELECT name FROM assets WHERE id='UGV-V3'").fetchone()[0], "Existing v3 robot")
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='robot_integrations'"
                ).fetchone())
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='mission_preflight_runs'"
                ).fetchone())
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='command_event_receipts'"
                ).fetchone())


    def test_version_four_database_migrates_to_current_schema_and_preserves_mission_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v4.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("DROP TABLE command_event_receipts")
                conn.execute("PRAGMA user_version = 4")
                conn.commit()
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='command_event_receipts'"
                ).fetchone())
                self.assertIsNotNone(conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='mission_preflight_runs'"
                ).fetchone())

    def test_version_five_database_migrates_to_current_schema_and_creates_untrusted_agent_registry(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v5.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("PRAGMA user_version = 5")
                conn.commit()
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                columns = {row[1] for row in conn.execute("PRAGMA table_info(agent_candidates)")}
                self.assertTrue({"agent_name", "provider", "transport", "trust_status", "authority", "connected", "execution_enabled"}.issubset(columns))
                candidate_count = conn.execute("SELECT COUNT(*) FROM agent_candidates").fetchone()[0]
                self.assertEqual(candidate_count, 0)


    def test_version_six_database_migrates_to_current_schema_with_durable_monitor_ledger(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v6.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("DROP TABLE maintenance_runs")
                conn.execute("PRAGMA user_version = 6")
                conn.commit()
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                columns = {row[1] for row in conn.execute("PRAGMA table_info(maintenance_runs)")}
                self.assertTrue({"id", "trigger_source", "status", "started_at", "completed_at", "duration_ms", "expired_count", "result_json", "error_code", "error_message"}.issubset(columns))

    def test_version_seven_database_migrates_to_current_schema_with_heartbeat_and_conformance_ledgers(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v7.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("DROP TABLE device_heartbeats")
                conn.execute("DROP TABLE adapter_conformance_runs")
                conn.execute("PRAGMA user_version = 7")
                conn.commit()
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertIn("device_heartbeats", tables)
                self.assertIn("adapter_conformance_runs", tables)
                heartbeat_columns = {row[1] for row in conn.execute("PRAGMA table_info(device_heartbeats)")}
                self.assertTrue({"integration_id", "source_id", "external_event_id", "sequence_no", "evidence_class", "payload_fingerprint"}.issubset(heartbeat_columns))


    def test_version_eight_database_migrates_to_current_schema_with_default_dispatch_enabled(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v8.sqlite3"
            database = Database(path)
            database.migrate()
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("DROP TABLE site_control_state")
                conn.execute("PRAGMA user_version = 8")
                conn.commit()
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                row = conn.execute("SELECT dispatch_inhibited, reason FROM site_control_state WHERE id='global'").fetchone()
                self.assertEqual(row["dispatch_inhibited"], 0)
                self.assertEqual(row["reason"], "")


if __name__ == "__main__":
    unittest.main()

    def test_version_fourteen_database_migrates_agent_model_route_table(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v14.sqlite3"
            database = Database(path)
            database.migrate()
            with database.transaction(immediate=True) as conn:
                conn.execute("DROP TABLE agent_model_routes")
                conn.execute("PRAGMA user_version = 14")
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                table = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_model_routes'").fetchone()
                self.assertIsNotNone(table)
                columns = {row[1] for row in conn.execute("PRAGMA table_info(agent_model_routes)").fetchall()}
                self.assertEqual(columns, {"role_key", "provider_id", "model_id", "updated_by", "updated_at"})

    def test_version_nine_database_migrates_to_current_schema_with_auth_tables(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "farmweave-v9.sqlite3"
            database = Database(path)
            database.migrate()
            with database.transaction(immediate=True) as conn:
                conn.execute("DROP TABLE auth_login_attempts")
                conn.execute("DROP TABLE auth_bootstrap")
                conn.execute("DROP TABLE auth_sessions")
                conn.execute("DROP TABLE auth_users")
                conn.execute("PRAGMA user_version = 9")
            database.migrate()
            with database.connection() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                for name in ("auth_users", "auth_sessions", "auth_bootstrap", "auth_login_attempts"):
                    self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())
