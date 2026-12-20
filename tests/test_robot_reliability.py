import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService, ServiceError, utc_now
from app.gateways.robot.conformance import run_adapter_conformance


class RobotReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = FarmWeaveService(Database(Path(self.temp.name) / "farmweave.sqlite3"))

    def tearDown(self):
        self.temp.cleanup()

    def create_external_integration(self):
        asset = self.service.create_asset({"name": "Test UGV", "asset_type": "ground_robot", "location": "Test plot"})
        adapter = self.service.register_robot_adapter({
            "name": "Example ROS bridge", "protocol_family": "ROS2", "adapter_version": "0.1.0",
            "vendor": "Test", "support_status": "UNASSESSED", "declared_capabilities": ["telemetry.read"],
        })
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"], "notes": "Read-only heartbeat test."})
        return asset, adapter, integration

    def heartbeat_payload(self, integration_id, **overrides):
        payload = {
            "integration_id": integration_id,
            "source_id": "test-bridge-01",
            "external_event_id": "hb-event-001",
            "sequence_no": 1,
            "connection_state": "ONLINE",
            "observed_at": utc_now(),
            "details": {"battery_percent": 82.5, "uptime_seconds": 120},
        }
        payload.update(overrides)
        return payload

    def test_external_heartbeat_is_persisted_as_unverified_and_idempotent(self):
        _, _, integration = self.create_external_integration()
        payload = self.heartbeat_payload(integration["id"])
        first = self.service.ingest_robot_heartbeat(payload)
        replay = self.service.ingest_robot_heartbeat(payload)
        self.assertFalse(first["duplicate"])
        self.assertTrue(replay["duplicate"])
        self.assertEqual(first["heartbeat"]["evidence_class"], "EXTERNAL_REPORTED")
        self.assertFalse(first["heartbeat"]["identity_authenticated"])
        self.assertEqual(first["heartbeat"]["id"], replay["heartbeat"]["id"])

    def test_heartbeat_reused_event_id_with_changed_payload_is_conflict(self):
        _, _, integration = self.create_external_integration()
        payload = self.heartbeat_payload(integration["id"])
        self.service.ingest_robot_heartbeat(payload)
        changed = dict(payload, connection_state="DEGRADED")
        with self.assertRaises(ServiceError) as caught:
            self.service.ingest_robot_heartbeat(changed)
        self.assertEqual(caught.exception.code, "heartbeat_idempotency_conflict")

    def test_heartbeat_sequence_must_increase_per_source_and_integration(self):
        _, _, integration = self.create_external_integration()
        first = self.heartbeat_payload(integration["id"])
        self.service.ingest_robot_heartbeat(first)
        replay = dict(first, external_event_id="hb-event-002", sequence_no=1)
        with self.assertRaises(ServiceError) as caught:
            self.service.ingest_robot_heartbeat(replay)
        self.assertEqual(caught.exception.code, "heartbeat_sequence_replay")

    def test_heartbeat_rejects_unknown_fields_and_unsafe_detail_values(self):
        _, _, integration = self.create_external_integration()
        payload = self.heartbeat_payload(integration["id"], endpoint="http://127.0.0.1:9000")
        with self.assertRaises(ServiceError):
            self.service.ingest_robot_heartbeat(payload)
        payload = self.heartbeat_payload(integration["id"], details={"battery_percent": float("nan")})
        with self.assertRaises(ServiceError):
            self.service.ingest_robot_heartbeat(payload)

    def test_heartbeat_rejects_future_observed_time(self):
        _, _, integration = self.create_external_integration()
        future = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        with self.assertRaises(ServiceError) as caught:
            self.service.ingest_robot_heartbeat(self.heartbeat_payload(integration["id"], observed_at=future))
        self.assertEqual(caught.exception.code, "future_heartbeat")

    def test_status_is_reported_recent_or_stale_and_never_verified(self):
        _, _, integration = self.create_external_integration()
        payload = self.heartbeat_payload(integration["id"])
        self.service.ingest_robot_heartbeat(payload)
        recent = self.service.device_status_overview(stale_after_seconds=60)
        device = next(item for item in recent["devices"] if item["integration_id"] == integration["id"])
        self.assertEqual(device["liveness"], "RECENT_REPORT_ONLINE")
        self.assertFalse(device["identity_authenticated"])
        self.assertFalse(device["physical_device_verified"])

        stale_now = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
        stale = self.service.device_status_overview(stale_after_seconds=60, now=stale_now)
        stale_device = next(item for item in stale["devices"] if item["integration_id"] == integration["id"])
        self.assertEqual(stale_device["liveness"], "STALE_REPORT")

    def test_delayed_old_heartbeat_does_not_look_fresh_just_because_it_was_received_now(self):
        _, _, integration = self.create_external_integration()
        old_observed = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        payload = self.heartbeat_payload(integration["id"], observed_at=old_observed)
        self.service.ingest_robot_heartbeat(payload)
        status = self.service.device_status_overview(stale_after_seconds=60)
        device = next(item for item in status["devices"] if item["integration_id"] == integration["id"])
        self.assertEqual(device["liveness"], "STALE_REPORT")
        self.assertLess(device["receive_age_seconds"], 5)
        self.assertGreater(device["age_seconds"], 60)

    def test_heartbeat_rejects_timezone_naive_observed_time(self):
        _, _, integration = self.create_external_integration()
        with self.assertRaises(ServiceError) as caught:
            self.service.ingest_robot_heartbeat(self.heartbeat_payload(integration["id"], observed_at="2026-12-17T01:00:00"))
        self.assertEqual(caught.exception.code, "invalid_heartbeat_time")

    def test_no_heartbeat_is_unknown_and_simulator_external_ingress_is_rejected(self):
        _, _, external_integration = self.create_external_integration()
        status = self.service.device_status_overview()
        external_status = next(item for item in status["devices"] if item["integration_id"] == external_integration["id"])
        self.assertEqual(external_status["liveness"], "NO_HEARTBEAT")
        simulator_integrations = self.service.robot_connect_overview()["integrations"]
        simulator_integration = next(item for item in simulator_integrations if item["lifecycle_status"] == "SIMULATOR_ONLY")
        with self.assertRaises(ServiceError) as caught:
            self.service.ingest_robot_heartbeat(self.heartbeat_payload(simulator_integration["id"]))
        self.assertEqual(caught.exception.code, "simulator_heartbeat_rejected")

    def test_conformance_runs_read_only_against_allowlisted_simulator(self):
        result = self.service.run_robot_adapter_conformance("adapter-sim-inspection-v1")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["checks_passed"], result["checks_total"])
        self.assertFalse(result["dispatch_invoked"])
        self.assertFalse(result["transport_connection_opened"])
        self.assertFalse(result["execution_authorized"])
        history = self.service.list_robot_adapter_conformance_runs(5)
        self.assertEqual(history[0]["id"], result["run_id"])

    def test_candidate_adapter_cannot_be_run_until_in_process_allowlisted(self):
        _, candidate, _ = self.create_external_integration()
        with self.assertRaises(ServiceError) as caught:
            self.service.run_robot_adapter_conformance(candidate["id"])
        self.assertEqual(caught.exception.code, "runtime_adapter_not_found")

    def test_conformance_module_never_invokes_dispatch(self):
        class ReadOnlyFake:
            adapter_id = "fake"
            adapter_version = "1.0.0"
            asset_id = "asset-1"
            supported_skills = {"inspect"}
            capabilities = {"inspect"}
            execution_mode = "SIMULATOR_ASYNC"
            dispatch_called = False

            def supports_asset(self, asset_id):
                return asset_id == self.asset_id

            def health_snapshot(self, asset_id):
                from app.gateways.robot.contracts import RobotHealthSnapshot
                return RobotHealthSnapshot(self.adapter_id, asset_id, "SIMULATOR_READY", utc_now(), "SIMULATED", False, {})

            def dispatch(self, *args, **kwargs):
                self.dispatch_called = True
                raise AssertionError("dispatch must not run during conformance")

        fake = ReadOnlyFake()
        report = run_adapter_conformance(fake)
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(fake.dispatch_called)
        self.assertFalse(report["dispatch_invoked"])


if __name__ == "__main__":
    unittest.main()
