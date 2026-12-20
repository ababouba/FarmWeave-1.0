import json
import threading
import time
from pathlib import Path
import unittest

from app.operations.maintenance_worker import ScheduledMaintenanceWorker


class ScheduledMaintenanceWorkerTests(unittest.TestCase):
    def wait_for(self, predicate, timeout=2.5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return bool(predicate())

    def test_worker_runs_immediately_and_stops_cleanly(self):
        called = threading.Event()

        def sweep():
            called.set()
            return {"expired_count": 2}

        worker = ScheduledMaintenanceWorker(sweep, interval_seconds=1)
        worker.start()
        self.assertTrue(called.wait(1.0))
        status = worker.status()
        self.assertEqual(status["state"], "RUNNING")
        self.assertEqual(status["check_count"], 1)
        self.assertEqual(status["last_expired_count"], 2)
        self.assertEqual(status["total_expired_count"], 2)
        self.assertEqual(status["policy"], "MARK_UNKNOWN_NO_AUTOMATIC_RETRY")
        worker.stop()
        self.assertEqual(worker.status()["state"], "STOPPED")

    def test_worker_survives_sweep_error_and_recovers_on_next_cycle(self):
        calls = 0
        recovered = threading.Event()

        def sweep():
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("temporary database busy")
            recovered.set()
            return {"expired_count": 0}

        worker = ScheduledMaintenanceWorker(sweep, interval_seconds=1)
        worker.start()
        self.assertTrue(self.wait_for(lambda: worker.status()["state"] == "DEGRADED", 1.0))
        degraded = worker.status()
        self.assertIn("RuntimeError", degraded["last_error"])
        self.assertNotIn("temporary database busy", degraded["last_error"])
        self.assertTrue(recovered.wait(2.0))
        self.assertTrue(self.wait_for(lambda: worker.status()["state"] == "RUNNING", 1.0))
        status = worker.status()
        self.assertGreaterEqual(status["check_count"], 2)
        self.assertIsNone(status["last_error"])
        worker.stop()

    def test_worker_rejects_unsafe_intervals(self):
        for interval in (0, 0.5, 301, True, "5"):
            with self.subTest(interval=interval):
                with self.assertRaises(ValueError):
                    ScheduledMaintenanceWorker(lambda: {"expired_count": 0}, interval_seconds=interval)

    def test_worker_start_is_idempotent(self):
        calls = 0
        first_call = threading.Event()

        def sweep():
            nonlocal calls
            calls += 1
            first_call.set()
            return {"expired_count": 0}

        worker = ScheduledMaintenanceWorker(sweep, interval_seconds=1)
        worker.start()
        self.assertTrue(first_call.wait(1.0))
        worker.start()
        self.assertEqual(worker.status()["check_count"], 1)
        worker.stop()


    def test_worker_records_last_run_identity_and_duration(self):
        completed = threading.Event()
        def sweep():
            completed.set()
            return {"expired_count": 1, "maintenance_run": {"id": "MNT-1", "duration_ms": 23}}
        worker = ScheduledMaintenanceWorker(sweep, interval_seconds=1)
        worker.start()
        self.assertTrue(completed.wait(1.0))
        status = worker.status()
        self.assertEqual(status["last_run_id"], "MNT-1")
        self.assertEqual(status["last_duration_ms"], 23)
        worker.stop()

    def test_worker_rejects_malformed_sweep_result_and_reports_degraded(self):
        worker = ScheduledMaintenanceWorker(lambda: {"expired_count": True}, interval_seconds=1)
        worker.start()
        self.assertTrue(self.wait_for(lambda: worker.status()["state"] == "DEGRADED", 1.0))
        self.assertIn("ValueError", worker.status()["last_error"])
        worker.stop()


    def test_maintenance_run_contract_schema_is_valid_json_and_defines_statuses(self):
        schema_path = Path(__file__).resolve().parents[1] / "contracts" / "maintenance-run.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["title"], "FarmWeave Maintenance Run")
        self.assertEqual(set(schema["properties"]["status"]["enum"]), {"RUNNING", "SUCCEEDED", "FAILED", "INTERRUPTED"})
        self.assertEqual(set(schema["properties"]["trigger_source"]["enum"]), {"SCHEDULED", "MANUAL"})


if __name__ == "__main__":
    unittest.main()
