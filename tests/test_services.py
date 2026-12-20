import tempfile
from contextlib import contextmanager
from dataclasses import replace
import json
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from app.gateways.robot.contracts import RobotDispatchResult

from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService, ServiceError, utc_now


class FarmWeaveServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.service = FarmWeaveService(Database(Path(self.temp_dir.name) / "farmweave-test.sqlite3"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_seeded_assets_are_simulated_or_manual_only(self):
        assets = self.service.list_assets()
        self.assertEqual(len(assets), 3)
        self.assertTrue(any(asset["integration_mode"] == "simulator" for asset in assets))
        manual = next(asset for asset in assets if asset["id"] == "IRR-CTRL-READONLY")
        self.assertEqual(manual["integration_mode"], "manual_only")
        self.assertNotIn("write", " ".join(manual["capabilities"]))

    def test_simulated_sensor_preserves_provenance_and_evidence_class(self):
        observation = self.service.create_simulated_observation()
        self.assertEqual(observation["evidence_class"], "SIMULATED")
        self.assertIn("SIMULATED_SOURCE", observation["quality_flags"])
        self.assertIsNone(observation["calibration_ref"])
        self.assertIn("driver", observation["provenance"])
        self.assertNotEqual(observation["observed_at"], "")
        self.assertNotEqual(observation["received_at"], "")

    def test_settings_exposes_sensor_adapter_contract_without_physical_claims(self):
        settings = self.service.settings_summary()
        sensor = settings["sensor_adapters"][0]
        self.assertEqual(sensor["adapter_id"], self.service.sensor.adapter_id)
        self.assertEqual(sensor["conformance"]["status"], "PASS")
        self.assertFalse(sensor["conformance"]["read_invoked"])
        self.assertFalse(sensor["conformance"]["physical_device_verified"])
        self.assertFalse(sensor["physical_device_connected"])
        self.assertEqual(sensor["supported_quantities"], ["soil_moisture"])

    def test_sensor_read_is_outside_sqlite_write_transaction(self):
        original_transaction = self.service.db.transaction
        transaction_state = {"active": False}

        @contextmanager
        def tracked_transaction(*args, **kwargs):
            with original_transaction(*args, **kwargs) as conn:
                transaction_state["active"] = True
                try:
                    yield conn
                finally:
                    transaction_state["active"] = False

        original_read = self.service.sensor.read_observation

        def tracked_read():
            self.assertFalse(transaction_state["active"])
            return original_read()

        with patch.object(self.service.db, "transaction", tracked_transaction):
            with patch.object(self.service.sensor, "read_observation", side_effect=tracked_read):
                result = self.service.create_simulated_observation()
        self.assertEqual(result["evidence_class"], "SIMULATED")

    def test_sensor_service_rejects_invalid_adapter_output_before_persistence(self):
        sample = self.service.sensor.read_observation()
        invalid_sample = replace(sample, source_id="wrong-sensor-source")
        original_count = len(self.service.list_observations())
        with patch.object(self.service.sensor, "read_observation", return_value=invalid_sample):
            with self.assertRaises(ServiceError) as error:
                self.service.create_simulated_observation()
        self.assertEqual(error.exception.code, "sensor_adapter_contract_violation")
        self.assertEqual(len(self.service.list_observations()), original_count)

    def external_payload(self, **overrides):
        payload = {
            "external_event_id": "event-0001",
            "source_id": "bridge-field-a",
            "asset_id": "SENSOR-SIM-001",
            "observed_at": utc_now(),
            "quantity": "soil_moisture",
            "value": 0.31,
            "unit": "m3/m3",
            "location": {"zone": "Field A / Bed 03"},
            "calibration_ref": None,
            "quality_flags": ["SOURCE_REPORTED_OK"],
            "provenance": {"driver": "test-bridge", "version": "0.1.0"},
            "schema_version": "1.0.0",
        }
        payload.update(overrides)
        return payload

    def test_external_sensor_ingress_is_stored_as_unverified_and_audited(self):
        result = self.service.ingest_external_observation(self.external_payload())
        observation = result["observation"]
        self.assertFalse(result["duplicate"])
        self.assertEqual(observation["evidence_class"], "EXTERNAL_REPORTED")
        self.assertIn("EXTERNAL_REPORTED_SOURCE", observation["quality_flags"])
        self.assertEqual(observation["provenance"]["farmweave_ingress"]["source_identity"], "UNVERIFIED")
        self.assertEqual(observation["provenance"]["source_reported"]["driver"], "test-bridge")
        manual_asset = self.service.create_asset({"name": "External soil probe", "asset_type": "sensor"})
        self.assertEqual(manual_asset["integration_mode"], "manual_only")
        self.assertEqual(manual_asset["capabilities"], ["manual:review_only"])
        self.assertIn(
            "ASSET_REGISTERED_MANUAL_ONLY",
            [item["action"] for item in self.service.list_audit()],
        )

    def test_external_sensor_ingress_is_idempotent_and_rejects_conflicts(self):
        payload = self.external_payload()
        first = self.service.ingest_external_observation(payload)
        reordered = dict(reversed(list(payload.items())))
        reordered["provenance"] = dict(reversed(list(payload["provenance"].items())))
        replay = self.service.ingest_external_observation(reordered)
        self.assertFalse(first["duplicate"])
        self.assertTrue(replay["duplicate"])
        self.assertEqual(first["observation"]["id"], replay["observation"]["id"])
        self.assertEqual(
            len([item for item in self.service.list_observations() if item["evidence_class"] == "EXTERNAL_REPORTED"]),
            1,
        )
        conflicting = dict(payload, value=0.99)
        with self.assertRaises(ServiceError) as error:
            self.service.ingest_external_observation(conflicting)
        self.assertEqual(error.exception.code, "ingest_idempotency_conflict")

    def test_external_sensor_ingress_rejects_naive_time_non_finite_and_unknown_fields(self):
        with self.assertRaises(ServiceError) as naive:
            self.service.ingest_external_observation(self.external_payload(observed_at="2026-12-16T08:00:00"))
        self.assertEqual(naive.exception.code, "timezone_required")
        with self.assertRaises(ServiceError) as non_finite:
            self.service.ingest_external_observation(self.external_payload(external_event_id="event-2", value=float("nan")))
        self.assertEqual(non_finite.exception.code, "invalid_observation_value")
        with self.assertRaises(ServiceError) as unknown:
            self.service.ingest_external_observation(self.external_payload(external_event_id="event-3", evidence_class="PRODUCTION"))
        self.assertEqual(unknown.exception.code, "unknown_observation_fields")

    def test_external_sensor_ingress_rejects_nonstandard_json_metadata(self):
        with self.assertRaises(ServiceError) as provenance_error:
            self.service.ingest_external_observation(
                self.external_payload(external_event_id="event-nan-provenance", provenance={"value": float("nan")})
            )
        self.assertEqual(provenance_error.exception.code, "invalid_observation_provenance")

        with self.assertRaises(ServiceError) as location_error:
            self.service.ingest_external_observation(
                self.external_payload(external_event_id="event-inf-location", location={"latitude": float("inf")})
            )
        self.assertEqual(location_error.exception.code, "invalid_observation_location")

    def test_external_sensor_ingress_requires_a_registered_sensor_asset(self):
        with self.assertRaises(ServiceError) as missing:
            self.service.ingest_external_observation(self.external_payload(asset_id="NO-SUCH-ASSET"))
        self.assertEqual(missing.exception.code, "sensor_asset_not_found")
        with self.assertRaises(ServiceError) as wrong_type:
            self.service.ingest_external_observation(self.external_payload(asset_id="UGV-SIM-001"))
        self.assertEqual(wrong_type.exception.code, "asset_not_sensor")

    def test_demo_inspection_agent_does_not_trigger_from_external_reported_observations(self):
        external = self.service.ingest_external_observation(self.external_payload())["observation"]
        result = self.service.run_inspection_agent(external["id"])
        self.assertFalse(result["created"])
        self.assertIn("simulator observations", result["proposal"]["reason"].lower())

    def test_agent_proposal_requires_human_approval(self):
        observation = self.service.list_observations()[0]
        result = self.service.run_inspection_agent(observation["id"])
        self.assertTrue(result["created"])
        mission = result["mission"]
        self.assertEqual(mission["status"], "WAITING_APPROVAL")
        self.assertTrue(mission["proposal"]["output"]["requires_human_approval"])
        with self.assertRaises(ServiceError) as error:
            self.service.dispatch_mission(mission["id"])
        self.assertEqual(error.exception.code, "dispatch_not_allowed")

    def test_same_observation_does_not_create_duplicate_missions(self):
        observation = self.service.list_observations()[0]
        first = self.service.run_inspection_agent(observation["id"])
        second = self.service.run_inspection_agent(observation["id"])
        self.assertTrue(first["created"])
        self.assertTrue(second["existing"])
        self.assertEqual(first["mission"]["id"], second["mission"]["id"])
        self.assertEqual(len(self.service.list_missions()), 1)

    def test_preflight_passes_for_fresh_approved_simulated_inspection(self):
        mission_id = self._create_ready_simulated_mission()
        preflight = self.service.mission_preflight(mission_id)
        self.assertTrue(preflight["can_dispatch"])
        self.assertEqual(preflight["status"], "PASS")
        self.assertEqual(len(preflight["checks"]), 15)
        self.assertTrue(all(check["status"] == "PASS" for check in preflight["checks"]))
        self.assertFalse(preflight["physical_control_enabled"])
        self.assertEqual(preflight["scope"], "LOCAL_SIMULATOR_ONLY")

    def test_preflight_blocks_stale_observation_and_dispatch_creates_no_command(self):
        mission_id = self._create_ready_simulated_mission()
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE observations SET received_at=? WHERE id=(SELECT source_observation_id FROM missions WHERE id=?)",
                ("2020-01-01T00:00:00Z", mission_id),
            )
        preflight = self.service.mission_preflight(mission_id)
        self.assertFalse(preflight["can_dispatch"])
        self.assertIn("observation_freshness", preflight["failed_checks"])
        result = self.service.dispatch_mission(mission_id)
        self.assertEqual(result["dispatch_outcome"], "PRECHECK_BLOCKED")
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["commands"], [])
        self.assertEqual(result["preflight"]["status"], "BLOCKED")
        self.assertEqual(len(result["preflight_runs"]), 1)
        self.assertEqual(result["preflight_runs"][0]["status"], "BLOCKED")

    def test_preflight_blocks_observation_timestamp_far_in_the_future(self):
        mission_id = self._create_ready_simulated_mission()
        future = datetime.now(timezone.utc).replace(microsecond=0).timestamp() + 120
        future_time = datetime.fromtimestamp(future, timezone.utc).isoformat().replace("+00:00", "Z")
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE observations SET received_at=? WHERE id=(SELECT source_observation_id FROM missions WHERE id=?)",
                (future_time, mission_id),
            )
        result = self.service.mission_preflight(mission_id)
        self.assertFalse(result["can_dispatch"])
        self.assertIn("observation_freshness", result["failed_checks"])

    def test_preflight_blocks_unknown_skill_and_unexpected_parameters(self):
        mission_id = self._create_ready_simulated_mission()
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE tasks SET parameters_json=? WHERE mission_id=?",
                (json.dumps({"zone": "Field A", "mode": "SIMULATED", "speed": 2}), mission_id),
            )
        result = self.service.mission_preflight(mission_id)
        self.assertFalse(result["can_dispatch"])
        self.assertIn("skill_contract", result["failed_checks"])

    def test_dispatch_persists_passed_preflight_before_command(self):
        mission_id = self._create_ready_simulated_mission()
        result = self.service.dispatch_mission(mission_id)
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["dispatch_outcome"], "ACCEPTED_ASYNC")
        self.assertTrue(result["awaiting_execution_events"])
        self.assertEqual(result["preflight_runs"][0]["status"], "PASS")
        with self.service.db.connection() as conn:
            run = conn.execute("SELECT status,checks_json FROM mission_preflight_runs WHERE mission_id=?", (mission_id,)).fetchone()
            command = conn.execute("SELECT id FROM commands WHERE mission_id=?", (mission_id,)).fetchone()
        self.assertEqual(run["status"], "PASS")
        self.assertIsNotNone(command)
        self.assertEqual(len(json.loads(run["checks_json"])), 15)

    def test_human_approval_then_dispatch_records_distinct_command_ack_and_execution(self):
        observation = self.service.list_observations()[0]
        mission = self.service.run_inspection_agent(observation["id"])["mission"]
        approved = self.service.approve_mission(mission["id"], "Test approval")
        self.assertEqual(approved["status"], "READY")
        completed = self.service.dispatch_mission(mission["id"])
        self.assertEqual(completed["status"], "ACCEPTED")
        command = completed["commands"][0]
        self.assertEqual(command["status"], "ACKNOWLEDGED")
        self.assertEqual(len(command["acknowledgements"]), 1)
        self.assertEqual(command["acknowledgements"][0]["state"], "ACCEPTED")
        self.assertEqual(command["execution_events"], [])
        self.assertEqual(completed["evidence"], [])
        running = self.service.advance_simulated_execution(command["id"], 1)
        self.assertEqual(running["status"], "RUNNING")
        self.assertEqual(running["commands"][0]["status"], "RUNNING")
        finished = self.service.advance_simulated_execution(command["id"], 2)
        self.assertEqual(finished["status"], "COMPLETED")
        command = finished["commands"][0]
        self.assertEqual([event["state"] for event in command["execution_events"]], ["RUNNING", "COMPLETED"])
        self.assertEqual([event["sequence_no"] for event in command["execution_events"]], [1, 2])
        self.assertEqual(finished["evidence"][0]["evidence_class"], "SIMULATED")
        completed = finished
        self.assertEqual(completed["evidence"][0]["verification_status"], "SIMULATOR_CONFIRMED_NOT_PHYSICAL")
        self.assertEqual([event["to_state"] for event in completed["events"] if event["event_type"] == "STATE_TRANSITION"][-1], "COMPLETED")


    def test_capability_overview_matches_skill_requirements_to_allowlisted_simulator(self):
        overview = self.service.capability_overview()
        self.assertEqual(overview["scope"], "LOCAL_SIMULATOR_ONLY")
        self.assertFalse(overview["physical_control_enabled"])
        skill = next(item for item in overview["skills"]["definitions"] if item["skill_id"] == "inspect_zone")
        self.assertTrue(skill["runtime_available"])
        self.assertEqual(skill["runtime_compatible_adapters"], [self.service.robot.adapter_id])
        self.assertTrue(skill["required_capabilities"])
        self.assertTrue(all(item["evidence_class"] == "SIMULATED" for item in overview["capabilities"]["definitions"]))

    def test_preflight_blocks_when_runtime_adapter_lacks_required_capability(self):
        mission_id = self._create_ready_simulated_mission()
        original = set(self.service.robot.capabilities)
        try:
            self.service.robot.capabilities = {"farmweave.simulation.visual_inspection"}
            result = self.service.mission_preflight(mission_id)
            self.assertFalse(result["can_dispatch"])
            self.assertIn("adapter_capability_contract", result["failed_checks"])
        finally:
            self.service.robot.capabilities = original

    def _agent_candidate_payload(self, **overrides):
        payload = {
            "name": "Field Advisory Agent", "provider": "Example Lab", "version": "1.2.0",
            "transport": "A2A", "documentation_ref": "https://example.org/agent-docs",
            "declared_capabilities": ["farmweave.read.observations", "farmweave.propose.missions"],
            "requested_permissions": ["read:observations", "propose:missions"],
        }
        payload.update(overrides)
        return payload

    def test_agent_candidate_registration_is_metadata_only_and_never_connected(self):
        created = self.service.register_agent_candidate(self._agent_candidate_payload())
        self.assertEqual(created["lifecycle_status"], "REGISTERED_UNVERIFIED")
        self.assertEqual(created["trust_status"], "UNVERIFIED")
        self.assertEqual(created["authority"], "ADVISORY_ONLY")
        self.assertFalse(created["connected"])
        self.assertFalse(created["execution_enabled"])
        listed = self.service.list_agents()
        candidate = next(item for item in listed if item["id"] == created["id"])
        self.assertFalse(candidate["connected"])
        self.assertFalse(candidate["execution_enabled"])
        self.assertIn("Metadata-only", candidate["note"])

    def test_agent_candidate_registration_rejects_endpoint_credentials_and_unknown_permissions(self):
        with self.assertRaises(ServiceError) as endpoint:
            self.service.register_agent_candidate(self._agent_candidate_payload(endpoint="https://agent.example/api"))
        self.assertEqual(endpoint.exception.code, "agent_connection_not_supported")
        with self.assertRaises(ServiceError) as token:
            self.service.register_agent_candidate(self._agent_candidate_payload(api_key="secret"))
        self.assertEqual(token.exception.code, "agent_connection_not_supported")
        with self.assertRaises(ServiceError) as permission:
            self.service.register_agent_candidate(self._agent_candidate_payload(requested_permissions=["execute:robot"]))
        self.assertEqual(permission.exception.code, "agent_permission_not_allowed")
        with self.assertRaises(ServiceError) as cap:
            self.service.register_agent_candidate(self._agent_candidate_payload(declared_capabilities=["Execute-Command"]))
        self.assertEqual(cap.exception.code, "invalid_agent_capabilities")

    def test_agent_candidate_duplicate_identity_is_rejected(self):
        payload = self._agent_candidate_payload()
        self.service.register_agent_candidate(payload)
        with self.assertRaises(ServiceError) as duplicate:
            self.service.register_agent_candidate(payload)
        self.assertEqual(duplicate.exception.status, 409)
        self.assertEqual(duplicate.exception.code, "agent_candidate_duplicate")


    def test_scheduled_maintenance_cycle_persists_success_and_history(self):
        result = self.service.run_maintenance_cycle("SCHEDULED", "2026-12-16T12:00:00Z")
        self.assertEqual(result["expired_count"], 0)
        self.assertEqual(result["maintenance_run"]["status"], "SUCCEEDED")
        history = self.service.list_maintenance_runs(5)
        self.assertEqual(history["summary"]["total_runs"], 1)
        self.assertEqual(history["runs"][0]["trigger_source"], "SCHEDULED")
        self.assertEqual(history["runs"][0]["status"], "SUCCEEDED")

    def test_failed_maintenance_cycle_is_persisted_without_exposing_exception_details(self):
        from unittest.mock import patch
        with patch.object(self.service, "sweep_expired_commands", side_effect=RuntimeError("db path=/private/path")):
            with self.assertRaises(RuntimeError):
                self.service.run_maintenance_cycle("SCHEDULED")
        history = self.service.list_maintenance_runs(5)
        self.assertEqual(history["runs"][0]["status"], "FAILED")
        self.assertEqual(history["runs"][0]["error_code"], "RuntimeError")
        self.assertNotIn("/private/path", history["runs"][0]["error_message"])

    def test_interrupted_maintenance_cycle_is_recovered_after_restart(self):
        run_id = "MNT-INTERRUPTED-001"
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO maintenance_runs (id,trigger_source,status,started_at,result_json) VALUES (?,?,?,?,?)",
                (run_id, "SCHEDULED", "RUNNING", "2026-12-16T11:00:00Z", "{}"),
            )
        restarted = FarmWeaveService(self.service.db)
        history = restarted.list_maintenance_runs(5)
        run = next(item for item in history["runs"] if item["id"] == run_id)
        self.assertEqual(run["status"], "INTERRUPTED")
        self.assertEqual(run["error_code"], "PROCESS_RESTART")
        self.assertEqual(history["summary"]["interrupted_runs"], 1)

    def test_maintenance_run_trigger_and_history_limit_are_validated(self):
        with self.assertRaises(ServiceError) as trigger:
            self.service.run_maintenance_cycle("REMOTE")
        self.assertEqual(trigger.exception.code, "invalid_maintenance_trigger")
        for limit in (0, 101, True, "5"):
            with self.subTest(limit=limit):
                with self.assertRaises(ServiceError):
                    self.service.list_maintenance_runs(limit)

    def test_execution_deadline_sweep_moves_overdue_acknowledged_command_to_unknown(self):
        mission_id = self._create_ready_simulated_mission()
        dispatched = self.service.dispatch_mission(mission_id)
        self.assertEqual(dispatched["status"], "ACCEPTED")
        command_id = dispatched["commands"][0]["id"]
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE commands SET expires_at=? WHERE id=?", ("2020-01-01T00:00:00Z", command_id))
        result = self.service.sweep_expired_commands("2026-12-16T12:00:00Z")
        self.assertEqual(result["expired_count"], 1)
        self.assertEqual(result["policy"], "MARK_UNKNOWN_NO_AUTOMATIC_RETRY")
        mission = self.service.get_mission(mission_id)
        self.assertEqual(mission["status"], "UNKNOWN")
        self.assertEqual(mission["commands"][0]["status"], "UNKNOWN")
        self.assertEqual(mission["tasks"][0]["status"], "UNKNOWN")
        repeated = self.service.sweep_expired_commands("2026-12-16T12:01:00Z")
        self.assertEqual(repeated["expired_count"], 0)

    def test_execution_deadline_sweep_leaves_non_expired_command_unchanged(self):
        mission_id = self._create_ready_simulated_mission()
        dispatched = self.service.dispatch_mission(mission_id)
        command_id = dispatched["commands"][0]["id"]
        result = self.service.sweep_expired_commands("2020-01-01T00:00:00Z")
        self.assertEqual(result["expired_count"], 0)
        self.assertEqual(self.service.get_mission(mission_id)["commands"][0]["status"], "ACKNOWLEDGED")

    def _create_ready_simulated_mission(self):
        observation = self.service.list_observations()[0]
        mission = self.service.run_inspection_agent(observation["id"])["mission"]
        self.service.approve_mission(mission["id"], "Test approval")
        return mission["id"]

    def test_software_dispatch_inhibit_blocks_new_command_and_records_audit(self):
        mission_id = self._create_ready_simulated_mission()
        enabled = self.service.set_dispatch_inhibit(True, "Operator observed unsafe field conditions")
        self.assertTrue(enabled["dispatch_inhibited"])
        self.assertEqual(enabled["scope"], "LOCAL_SOFTWARE_DISPATCH_ONLY")
        self.assertFalse(enabled["physical_estop_available"])
        preflight = self.service.mission_preflight(mission_id)
        self.assertFalse(preflight["can_dispatch"])
        self.assertIn("dispatch_inhibit", preflight["failed_checks"])
        result = self.service.dispatch_mission(mission_id)
        self.assertEqual(result["dispatch_outcome"], "PRECHECK_BLOCKED")
        self.assertEqual(result["status"], "READY")
        self.assertEqual(result["commands"], [])
        self.assertTrue(self.service.safety_status()["dispatch_inhibited"])
        self.assertIn("SOFTWARE_DISPATCH_INHIBIT_ENABLED", [row["action"] for row in self.service.list_audit()])

    def test_software_dispatch_inhibit_persists_across_restart_and_release_is_audited(self):
        self.service.set_dispatch_inhibit(True, "Temporary operator safety hold")
        restarted = FarmWeaveService(Database(self.service.db.db_path))
        self.assertTrue(restarted.safety_status()["dispatch_inhibited"])
        released = restarted.set_dispatch_inhibit(False, "Reviewed local conditions and released hold")
        self.assertFalse(released["dispatch_inhibited"])
        actions = [row["action"] for row in restarted.list_audit()]
        self.assertIn("SOFTWARE_DISPATCH_INHIBIT_ENABLED", actions)
        self.assertIn("SOFTWARE_DISPATCH_INHIBIT_RELEASED", actions)

    def test_software_dispatch_inhibit_requires_boolean_and_reason(self):
        with self.assertRaises(ServiceError) as wrong_type:
            self.service.set_dispatch_inhibit(1, "Reason is long enough")
        self.assertEqual(wrong_type.exception.code, "invalid_dispatch_inhibit")
        with self.assertRaises(ServiceError) as no_reason:
            self.service.set_dispatch_inhibit(True, "short")
        self.assertEqual(no_reason.exception.code, "dispatch_inhibit_reason_required")

    def test_startup_recovers_inflight_requested_command_as_unknown_without_retry(self):
        mission_id = self._create_ready_simulated_mission()
        with self.service.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            task = conn.execute("SELECT * FROM tasks WHERE mission_id=?", (mission_id,)).fetchone()
            conn.execute("UPDATE missions SET status='DISPATCHED' WHERE id=?", (mission_id,))
            conn.execute("UPDATE tasks SET status='DISPATCHED' WHERE id=?", (task["id"],))
            conn.execute(
                """INSERT INTO commands
                (id,mission_id,task_id,asset_id,adapter_id,skill,parameters_json,status,idempotency_key,expires_at,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "command-crash-test", mission_id, task["id"], mission["assigned_asset_id"],
                    self.service.robot.adapter_id, task["skill"], task["parameters_json"], "REQUESTED",
                    f"mission:{mission_id}:task:{task['id']}:dispatch:v1", utc_now(), utc_now(),
                ),
            )

        restarted = FarmWeaveService(Database(self.service.db.db_path))
        recovered = restarted.get_mission(mission_id)
        self.assertEqual(recovered["status"], "UNKNOWN")
        self.assertEqual(recovered["tasks"][0]["status"], "UNKNOWN")
        self.assertEqual(recovered["commands"][0]["status"], "UNKNOWN")
        audit = next(item for item in restarted.list_audit() if item["action"] == "COMMAND_RECOVERED_UNKNOWN")
        self.assertFalse(audit["details"]["retry_allowed"])
        replay = restarted.dispatch_mission(mission_id)
        self.assertEqual(replay["status"], "UNKNOWN")
        self.assertTrue(replay["dispatch_replayed"])
        with restarted.db.connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM commands WHERE mission_id=?", (mission_id,)).fetchone()[0], 1)


    def test_execution_deadline_sweep_also_handles_stuck_requested_command(self):
        mission_id = self._create_ready_simulated_mission()
        dispatched = self.service.dispatch_mission(mission_id)
        command_id = dispatched["commands"][0]["id"]
        task_id = dispatched["tasks"][0]["id"]
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE commands SET status='REQUESTED',expires_at=? WHERE id=?", ("2020-01-01T00:00:00Z", command_id))
            conn.execute("UPDATE missions SET status='DISPATCHED' WHERE id=?", (mission_id,))
            conn.execute("UPDATE tasks SET status='DISPATCHED' WHERE id=?", (task_id,))
        result = self.service.sweep_expired_commands("2026-12-16T12:00:00Z")
        self.assertEqual(result["expired_count"], 1)
        detail = self.service.get_mission(mission_id)
        self.assertEqual(detail["status"], "UNKNOWN")
        self.assertEqual(detail["commands"][0]["status"], "UNKNOWN")

    def test_startup_recovers_running_command_as_unknown_without_retry(self):
        mission_id = self._create_ready_simulated_mission()
        dispatched = self.service.dispatch_mission(mission_id)
        command_id = dispatched["commands"][0]["id"]
        running = self.service.advance_simulated_execution(command_id, 1)
        self.assertEqual(running["status"], "RUNNING")
        restarted = FarmWeaveService(Database(self.service.db.db_path))
        recovered = restarted.get_mission(mission_id)
        self.assertEqual(recovered["status"], "UNKNOWN")
        self.assertEqual(recovered["commands"][0]["status"], "UNKNOWN")
        self.assertEqual(recovered["tasks"][0]["status"], "UNKNOWN")
        self.assertEqual(restarted.dispatch_mission(mission_id)["status"], "UNKNOWN")
        with restarted.db.connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM commands WHERE mission_id=?", (mission_id,)).fetchone()[0], 1)

    def test_dispatch_is_idempotent_after_completed_simulated_execution(self):
        mission_id = self._create_ready_simulated_mission()
        first = self.service.dispatch_mission(mission_id)
        second = self.service.dispatch_mission(mission_id)

        self.assertEqual(first["status"], "ACCEPTED")
        self.assertEqual(first["dispatch_outcome"], "ACCEPTED_ASYNC")
        self.assertFalse(first["dispatch_replayed"])
        self.assertTrue(second["dispatch_replayed"])
        self.assertEqual(second["dispatch_outcome"], "ACKNOWLEDGED")
        self.assertEqual(first["commands"][0]["id"], second["commands"][0]["id"])
        self.service.advance_simulated_execution(first["commands"][0]["id"], 1)
        completed = self.service.advance_simulated_execution(first["commands"][0]["id"], 2)
        self.assertEqual(completed["status"], "COMPLETED")
        replay_after_completion = self.service.dispatch_mission(mission_id)
        self.assertTrue(replay_after_completion["dispatch_replayed"])
        self.assertEqual(replay_after_completion["status"], "COMPLETED")
        with self.service.db.connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM commands WHERE mission_id=?", (mission_id,)).fetchone()[0], 1)

    def test_async_execution_events_are_sequential_idempotent_and_audited(self):
        mission_id = self._create_ready_simulated_mission()
        accepted = self.service.dispatch_mission(mission_id)
        command_id = accepted["commands"][0]["id"]
        running = self.service.advance_simulated_execution(command_id, 1)
        self.assertEqual(running["status"], "RUNNING")
        first_event = running["commands"][0]["execution_events"][0]
        self.assertEqual(first_event["sequence_no"], 1)

        replayed = self.service.ingest_execution_event(
            command_id, self.service.robot.adapter_id, {
                "id": first_event["id"], "sequence_no": 1, "state": "RUNNING",
                "occurred_at": first_event["occurred_at"], "payload": first_event["payload"],
            },
        )
        self.assertTrue(replayed["event_duplicate"])
        self.assertEqual(len(replayed["commands"][0]["execution_events"]), 1)

        conflict = {
            "id": first_event["id"], "sequence_no": 1, "state": "RUNNING",
            "occurred_at": first_event["occurred_at"], "payload": {"changed": True},
        }
        with self.assertRaises(ServiceError) as error:
            self.service.ingest_execution_event(command_id, self.service.robot.adapter_id, conflict)
        self.assertEqual(error.exception.code, "event_idempotency_conflict")

        repeated_first = self.service.advance_simulated_execution(command_id, 1)
        self.assertTrue(repeated_first["event_duplicate"])
        self.assertEqual(repeated_first["status"], "RUNNING")
        completed = self.service.advance_simulated_execution(command_id, 2)
        self.assertEqual(completed["status"], "COMPLETED")
        with self.assertRaises(ServiceError) as no_more:
            self.service.advance_simulated_execution(command_id, 3)
        self.assertEqual(no_more.exception.code, "no_pending_simulator_events")
        audit_actions = [item["action"] for item in self.service.list_audit()]
        self.assertIn("EXECUTION_EVENT_INGESTED", audit_actions)

    def test_async_event_ingress_rejects_wrong_adapter_out_of_order_and_untrusted_adapter(self):
        mission_id = self._create_ready_simulated_mission()
        accepted = self.service.dispatch_mission(mission_id)
        command_id = accepted["commands"][0]["id"]
        invalid = {
            "id": "late-event-2", "sequence_no": 2, "state": "RUNNING",
            "occurred_at": utc_now(), "payload": {},
        }
        with self.assertRaises(ServiceError) as mismatch:
            self.service.ingest_execution_event(command_id, "unregistered-adapter", invalid)
        self.assertEqual(mismatch.exception.code, "adapter_source_mismatch")
        with self.assertRaises(ServiceError) as order:
            self.service.ingest_execution_event(command_id, self.service.robot.adapter_id, invalid)
        self.assertEqual(order.exception.code, "invalid_execution_event")
        with self.assertRaises(ServiceError) as malformed:
            self.service.ingest_execution_event(command_id, self.service.robot.adapter_id, ["not", "an", "object"])
        self.assertEqual(malformed.exception.code, "invalid_execution_event")
        self.assertEqual(self.service.get_mission(mission_id)["status"], "ACCEPTED")

    def test_invalid_adapter_execution_sequence_fails_closed_to_unknown(self):
        mission_id = self._create_ready_simulated_mission()
        invalid_result = RobotDispatchResult(
            acknowledgement_id="ack-invalid-sequence",
            acknowledgement_state="ACCEPTED",
            acknowledgement_source=self.service.robot.adapter_id,
            acknowledgement_details={"test": True},
            execution_events=[{
                "id": "event-only-completed", "state": "COMPLETED",
                "occurred_at": utc_now(), "payload": {"test": True},
            }],
        )
        with patch.object(self.service.robot, "dispatch", return_value=invalid_result) as dispatch:
            mission = self.service.dispatch_mission(mission_id)
            replay = self.service.dispatch_mission(mission_id)

        self.assertEqual(mission["status"], "UNKNOWN")
        self.assertEqual(mission["dispatch_outcome"], "UNKNOWN")
        self.assertTrue(mission["commands"][0]["status"] == "UNKNOWN")
        self.assertTrue(replay["dispatch_replayed"])
        self.assertEqual(replay["status"], "UNKNOWN")
        dispatch.assert_called_once()
        with self.service.db.connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM evidence WHERE mission_id=?", (mission_id,)).fetchone()[0], 0)

    def test_adapter_acknowledgement_source_mismatch_fails_closed(self):
        mission_id = self._create_ready_simulated_mission()
        valid = self.service.robot.dispatch("command-test", "inspect_zone", {})
        invalid = RobotDispatchResult(
            acknowledgement_id=valid.acknowledgement_id,
            acknowledgement_state=valid.acknowledgement_state,
            acknowledgement_source="unregistered-adapter",
            acknowledgement_details=valid.acknowledgement_details,
            execution_events=valid.execution_events,
        )
        with patch.object(self.service.robot, "dispatch", return_value=invalid):
            mission = self.service.dispatch_mission(mission_id)
        self.assertEqual(mission["status"], "UNKNOWN")
        self.assertEqual(mission["commands"][0]["status"], "UNKNOWN")
        self.assertEqual(mission["commands"][0]["acknowledgements"], [])

    def test_explicit_adapter_rejection_records_failure_without_execution_evidence(self):
        mission_id = self._create_ready_simulated_mission()
        rejected = RobotDispatchResult(
            acknowledgement_id="ack-rejected-test",
            acknowledgement_state="REJECTED",
            acknowledgement_source=self.service.robot.adapter_id,
            acknowledgement_details={"reason": "simulator policy rejected"},
            execution_events=[],
        )
        with patch.object(self.service.robot, "dispatch", return_value=rejected):
            mission = self.service.dispatch_mission(mission_id)
        self.assertEqual(mission["status"], "FAILED")
        self.assertEqual(mission["commands"][0]["status"], "REJECTED")
        self.assertEqual(mission["commands"][0]["acknowledgements"][0]["state"], "REJECTED")
        self.assertEqual(mission["evidence"], [])


    def _create_unknown_simulated_mission(self):
        mission_id = self._create_ready_simulated_mission()
        invalid_result = RobotDispatchResult(
            acknowledgement_id="ack-unknown-reconcile",
            acknowledgement_state="ACCEPTED",
            acknowledgement_source=self.service.robot.adapter_id,
            acknowledgement_details={"test": True},
            execution_events=[{
                "id": "event-out-of-sequence", "state": "COMPLETED",
                "occurred_at": utc_now(), "payload": {"test": True},
            }],
        )
        with patch.object(self.service.robot, "dispatch", return_value=invalid_result):
            unknown = self.service.dispatch_mission(mission_id)
        self.assertEqual(unknown["status"], "UNKNOWN")
        return mission_id

    def test_reconcile_unknown_as_not_executed_blocks_without_enabling_retry(self):
        mission_id = self._create_unknown_simulated_mission()
        result = self.service.reconcile_mission(mission_id, {
            "action": "NOT_EXECUTED_CONFIRMED", "reason": "Operator checked the local work log.",
            "evidence_ref": "work-log:field-01:entry-17",
        })
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["tasks"][0]["status"], "BLOCKED")
        self.assertTrue(result["reconciliation_recorded"])
        evidence = result["evidence"][-1]
        self.assertEqual(evidence["evidence_class"], "EXTERNAL_REPORTED")
        self.assertEqual(evidence["verification_status"], "OPERATOR_REPORTED_UNVERIFIED")
        self.assertEqual(evidence["source_id"], "work-log:field-01:entry-17")
        self.assertEqual(result["commands"][0]["status"], "UNKNOWN")
        with self.assertRaises(ServiceError) as dispatch_error:
            self.service.dispatch_mission(mission_id)
        self.assertEqual(dispatch_error.exception.code, "dispatch_not_allowed")
        with self.assertRaises(ServiceError) as second_reconcile:
            self.service.reconcile_mission(mission_id, {"action": "KEEP_UNKNOWN", "reason": "Second review"})
        self.assertEqual(second_reconcile.exception.code, "reconciliation_not_allowed")

    def test_reconcile_unknown_as_failed_records_unverified_operator_reference(self):
        mission_id = self._create_unknown_simulated_mission()
        result = self.service.reconcile_mission(mission_id, {
            "action": "EXECUTION_FAILED_CONFIRMED", "reason": "Operator verified a failed outcome.",
            "evidence_ref": "inspection-report:2026-12-16:04",
        })
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["tasks"][0]["status"], "FAILED")
        self.assertEqual(result["evidence"][-1]["verification_status"], "OPERATOR_REPORTED_UNVERIFIED")
        audit = next(item for item in self.service.list_audit() if item["action"] == "MISSION_RECONCILED_WITH_UNVERIFIED_REFERENCE")
        self.assertFalse(audit["details"]["automatic_retry"])

    def test_keep_unknown_records_operator_review_without_changing_state(self):
        mission_id = self._create_unknown_simulated_mission()
        result = self.service.reconcile_mission(mission_id, {
            "action": "KEEP_UNKNOWN", "reason": "No independent evidence is available yet.",
        })
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertTrue(result["reconciliation_recorded"])
        self.assertEqual(result["commands"][0]["status"], "UNKNOWN")
        self.assertEqual(result["evidence"], [])
        self.assertEqual(result["decisions"][-1]["decision"], "KEEP_UNKNOWN")

    def test_reconciliation_requires_reason_and_evidence_for_terminal_decision(self):
        mission_id = self._create_unknown_simulated_mission()
        with self.assertRaises(ServiceError) as missing_reason:
            self.service.reconcile_mission(mission_id, {"action": "KEEP_UNKNOWN", "reason": "  "})
        self.assertEqual(missing_reason.exception.code, "invalid_reconciliation_reason")
        with self.assertRaises(ServiceError) as missing_ref:
            self.service.reconcile_mission(mission_id, {"action": "NOT_EXECUTED_CONFIRMED", "reason": "Checked"})
        self.assertEqual(missing_ref.exception.code, "reconciliation_evidence_required")
        with self.assertRaises(ServiceError) as invalid_action:
            self.service.reconcile_mission(mission_id, {"action": "COMPLETED", "reason": "Checked", "evidence_ref": "ref"})
        self.assertEqual(invalid_action.exception.code, "invalid_reconciliation_action")

    def test_rejection_is_recorded_and_cancels_mission(self):
        observation = self.service.list_observations()[0]
        mission = self.service.run_inspection_agent(observation["id"])["mission"]
        rejected = self.service.reject_mission(mission["id"], "Not appropriate")
        self.assertEqual(rejected["status"], "CANCELLED")
        self.assertEqual(rejected["decisions"][0]["decision"], "REJECTED")
        with self.assertRaises(ServiceError):
            self.service.dispatch_mission(mission["id"])

    def test_manual_asset_registration_never_grants_control_capability(self):
        asset = self.service.create_asset({"name": "My field robot", "asset_type": "ground_robot"})
        self.assertEqual(asset["integration_mode"], "manual_only")
        self.assertEqual(asset["status"], "READ_ONLY_UNVERIFIED")
        self.assertEqual(asset["capabilities"], ["manual:review_only"])

    def test_robot_connect_registers_candidate_and_keeps_control_disabled(self):
        adapter = self.service.register_robot_adapter({
            "name": "ROS 2 Bridge Candidate",
            "protocol_family": "ROS2",
            "adapter_version": "0.1.0",
            "vendor": "Lab integrator",
            "support_status": "UNASSESSED",
            "documentation_ref": "design-note:ros2-bridge",
            "declared_capabilities": ["inspect_zone", "navigate_to_waypoint"],
        })
        self.assertEqual(adapter["lifecycle_status"], "REGISTERED_UNVERIFIED")
        self.assertEqual(adapter["adapter_kind"], "EXTERNAL_CANDIDATE")

        asset = self.service.create_asset({"name": "Research UGV", "asset_type": "ground_robot"})
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"]})
        self.assertEqual(integration["lifecycle_status"], "MANUAL_ONLY")
        self.assertEqual(integration["control_scope"], "NO_WRITE")
        self.assertEqual(integration["checks_passed"], 0)
        with self.assertRaises(ServiceError) as review_before_gate:
            self.service.review_robot_integration(integration["id"], {"decision": "APPROVE", "reason": "Premature"})
        self.assertEqual(review_before_gate.exception.code, "robot_acceptance_gate_incomplete")

    def test_robot_connect_acceptance_requires_ten_checks_and_non_simulated_real_test(self):
        adapter = self.service.register_robot_adapter({
            "name": "Documented Robot Adapter", "protocol_family": "ROS2", "adapter_version": "1.2.0",
            "declared_capabilities": ["inspect_zone"],
        })
        asset = self.service.create_asset({"name": "Field UGV", "asset_type": "ground_robot"})
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"]})
        checks = [
            ("identity_firmware_confirmed", "DOCUMENTARY"),
            ("interface_legal_access_verified", "DOCUMENTARY"),
            ("capabilities_operating_domain_documented", "DOCUMENTARY"),
            ("read_write_permissions_established", "DOCUMENTARY"),
            ("data_semantics_documented", "DOCUMENTARY"),
            ("adapter_conformance_tests_passed", "CONFORMANCE_TEST"),
            ("authentication_secrets_handled", "SECURITY_TEST"),
            ("failure_recovery_tested", "FAULT_TEST"),
            ("safety_boundary_defined", "SAFETY_REVIEW"),
            ("real_integration_test_passed", "VENDOR_SANDBOX"),
        ]
        submitted = [
            {"check_key": key, "status": "PASS", "evidence_class": evidence,
             "evidence_ref": f"evidence:{key}", "notes": "Reviewed test artifact"}
            for key, evidence in checks
        ]
        updated = self.service.update_robot_integration_checks(integration["id"], {"checks": submitted})
        self.assertEqual(updated["lifecycle_status"], "READY_FOR_REVIEW")
        self.assertEqual(updated["checks_passed"], 10)
        self.assertEqual(updated["control_scope"], "NO_WRITE")
        reviewed = self.service.review_robot_integration(
            integration["id"], {"decision": "APPROVE", "reason": "Evidence package reviewed by operator."}
        )
        self.assertEqual(reviewed["lifecycle_status"], "OPERATOR_REVIEWED")
        self.assertEqual(reviewed["control_scope"], "NO_WRITE")
        audit_actions = [item["action"] for item in self.service.list_audit()]
        self.assertIn("ROBOT_INTEGRATION_OPERATOR_REVIEWED", audit_actions)

    def test_robot_connect_rejects_simulated_evidence_for_real_integration_test(self):
        adapter = self.service.register_robot_adapter({
            "name": "Unverified adapter", "protocol_family": "MAVLINK", "adapter_version": "0.1.0",
        })
        asset = self.service.create_asset({"name": "UAV candidate", "asset_type": "uav"})
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"]})
        with self.assertRaises(ServiceError) as error:
            self.service.update_robot_integration_checks(integration["id"], {"checks": [{
                "check_key": "real_integration_test_passed", "status": "PASS", "evidence_class": "SIMULATED",
                "evidence_ref": "sim-run-123",
            }]})
        self.assertEqual(error.exception.code, "real_integration_evidence_required")

    def test_robot_connect_enforces_evidence_class_by_acceptance_check(self):
        adapter = self.service.register_robot_adapter({
            "name": "Evidence mapping adapter", "protocol_family": "ROS2", "adapter_version": "0.1.0",
        })
        asset = self.service.create_asset({"name": "Evidence mapping robot", "asset_type": "ground_robot"})
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"]})
        with self.assertRaises(ServiceError) as caught:
            self.service.update_robot_integration_checks(integration["id"], {"checks": [{
                "check_key": "authentication_secrets_handled", "status": "PASS",
                "evidence_class": "DOCUMENTARY", "evidence_ref": "doc:credentials-policy",
            }]})
        self.assertEqual(caught.exception.code, "robot_check_evidence_mismatch")

    def test_simulator_protocol_label_cannot_be_registered_as_external_adapter(self):
        with self.assertRaises(ServiceError) as caught:
            self.service.register_robot_adapter({
                "name": "Untrusted simulator candidate", "protocol_family": "SIMULATOR", "adapter_version": "0.1.0",
            })
        self.assertEqual(caught.exception.code, "unsupported_robot_protocol")

    def test_robot_connect_rejects_simulated_evidence_for_every_physical_acceptance_check(self):
        adapter = self.service.register_robot_adapter({
            "name": "Evidence boundary adapter", "protocol_family": "CUSTOM", "adapter_version": "0.1.0",
        })
        asset = self.service.create_asset({"name": "Evidence boundary robot", "asset_type": "ground_robot"})
        integration = self.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"]})
        with self.assertRaises(ServiceError) as caught:
            self.service.update_robot_integration_checks(integration["id"], {"checks": [{
                "check_key": "identity_firmware_confirmed", "status": "PASS",
                "evidence_class": "SIMULATED", "evidence_ref": "simulated:identity",
            }]})
        self.assertEqual(caught.exception.code, "simulated_evidence_cannot_pass_physical_gate")

    def test_builtin_simulator_adapter_remains_simulator_only_for_any_asset(self):
        asset = self.service.create_asset({"name": "Physical candidate robot", "asset_type": "ground_robot"})
        integration = self.service.create_robot_integration({
            "asset_id": asset["id"], "adapter_id": "adapter-sim-inspection-v1",
        })
        self.assertEqual(integration["lifecycle_status"], "SIMULATOR_ONLY")
        self.assertEqual(integration["control_scope"], "NO_WRITE")
        self.assertEqual(integration["evidence_level"], "SIMULATED")
        with self.assertRaises(ServiceError) as caught:
            self.service.review_robot_integration(integration["id"], {"decision": "APPROVE", "reason": "No physical adapter"})
        self.assertEqual(caught.exception.code, "simulator_not_physically_approvable")

    def test_robot_connect_does_not_allow_sensor_assets_or_accept_simulator_as_physical(self):
        adapter = self.service.register_robot_adapter({
            "name": "Custom adapter", "protocol_family": "CUSTOM", "adapter_version": "0.1.0",
        })
        with self.assertRaises(ServiceError) as wrong_asset:
            self.service.create_robot_integration({"asset_id": "SENSOR-SIM-001", "adapter_id": adapter["id"]})
        self.assertEqual(wrong_asset.exception.code, "asset_not_robotic")

        overview = self.service.robot_connect_overview()
        simulator = next(item for item in overview["integrations"] if item["lifecycle_status"] == "SIMULATOR_ONLY")
        with self.assertRaises(ServiceError) as sim_review:
            self.service.review_robot_integration(simulator["id"], {"decision": "APPROVE", "reason": "No"})
        self.assertEqual(sim_review.exception.code, "simulator_not_physically_approvable")

    def test_stale_observation_does_not_trigger_agent_proposal(self):
        observation = self.service.list_observations()[0]
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE observations SET received_at='2020-01-01T00:00:00Z' WHERE id=?",
                (observation["id"],),
            )
        result = self.service.run_inspection_agent(observation["id"])
        self.assertFalse(result["created"])
        self.assertIn("stale", result["proposal"]["reason"].lower())

    def test_model_gateway_defaults_to_mock_and_is_advisory(self):
        observation = self.service.list_observations()[0]
        status = self.service.model_status()
        self.assertEqual(status["provider"], "mock")
        advice = self.service.model_advice(observation["id"])
        self.assertTrue(advice["advisory_only"])
        self.assertEqual(advice["evidence_class"], "SIMULATED")


if __name__ == "__main__":
    unittest.main()
