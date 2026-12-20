import io
import json
import tempfile
import unittest
from urllib.parse import urlsplit
from pathlib import Path
from unittest.mock import patch

from app.api.application import FarmWeaveApplication
from app.gateways.robot.contracts import RobotDispatchResult
from app.config import settings


class WSGIHttpSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = None
        self._patcher = patch.object(settings, "DB_PATH", Path(self.temp_dir.name) / "http.sqlite3")
        self._patcher.start()
        self.app = FarmWeaveApplication(auth_required=False)

    def tearDown(self):
        self._patcher.stop()
        self.temp_dir.cleanup()

    def request(self, path, method="GET", body=None, origin=None, raw_body=None):
        if method == "POST":
            raw = raw_body if raw_body is not None else json.dumps(body or {}).encode("utf-8")
        else:
            raw = b""
        parsed_path = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed_path.path,
            "QUERY_STRING": parsed_path.query,
            "SERVER_NAME": "127.0.0.1",
            "SERVER_PORT": "8765",
            "HTTP_HOST": "127.0.0.1:8765",
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(raw),
            "CONTENT_LENGTH": str(len(raw)),
        }
        if origin:
            environ["HTTP_ORIGIN"] = origin
        captured = {}
        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = dict(headers)
        result = b"".join(self.app(environ, start_response))
        captured["body"] = result
        return captured

    def test_home_serves_browser_app_and_security_headers(self):
        response = self.request("/")
        self.assertEqual(response["status"], "200 OK")
        self.assertIn(b"FarmWeave", response["body"])
        self.assertEqual(response["headers"]["X-Frame-Options"], "DENY")
        self.assertIn("Content-Security-Policy", response["headers"])

    def test_browser_resources_are_served_and_html_uses_relative_assets(self):
        home = self.request("/")
        self.assertEqual(home["status"], "200 OK")
        html = home["body"].decode("utf-8")
        stylesheet = self.request("/css/styles.css")["body"].decode("utf-8")
        self.assertIn(".loading-state[hidden] { display: none !important; }", stylesheet)
        self.assertIn('href="css/styles.css"', html)
        self.assertIn('src="js/launch-guard.js"', html)
        self.assertIn('src="assets/brand/farmweave-mark.svg"', html)
        self.assertNotIn('href="/css/styles.css"', html)
        self.assertNotIn('src="/assets/brand/farmweave-mark.svg"', html)

        resources = (
            "/css/styles.css",
            "/js/launch-guard.js",
            "/js/main.js",
            "/js/navigation.js",
            "/js/api.js",
            "/js/i18n.js",
            "/js/views.js",
            "/assets/brand/farmweave-mark.svg",
            "/assets/brand/farmweave-mark-light.svg",
            "/assets/brand/farmweave-mark-mono.svg",
            "/assets/brand/favicon.svg",
        )
        for resource in resources:
            with self.subTest(resource=resource):
                response = self.request(resource)
                self.assertEqual(response["status"], "200 OK")
                self.assertGreater(len(response["body"]), 0)

    def test_safety_dispatch_inhibit_api_persists_and_blocks_dispatch(self):
        status = self.request("/api/safety/status")
        self.assertEqual(status["status"], "200 OK")
        initial = json.loads(status["body"])["data"]
        self.assertFalse(initial["dispatch_inhibited"])
        self.assertFalse(initial["physical_estop_available"])

        enabled = self.request("/api/safety/dispatch-inhibit", method="POST", body={
            "enabled": True, "reason": "Operator observed unsafe conditions",
        })
        self.assertEqual(enabled["status"], "200 OK")
        enabled_data = json.loads(enabled["body"])["data"]
        self.assertTrue(enabled_data["dispatch_inhibited"])
        self.assertEqual(enabled_data["scope"], "LOCAL_SOFTWARE_DISPATCH_ONLY")

        observation = self.app.service.list_observations()[0]
        mission = self.app.service.run_inspection_agent(observation["id"])["mission"]
        self.app.service.approve_mission(mission["id"], "Approved before software inhibit")
        dispatch = self.app.service.dispatch_mission(mission["id"])
        self.assertEqual(dispatch["dispatch_outcome"], "PRECHECK_BLOCKED")
        self.assertEqual(dispatch["commands"], [])

        invalid = self.request("/api/safety/dispatch-inhibit", method="POST", body={"enabled": 1, "reason": "not bool"})
        self.assertEqual(invalid["status"], "400 Bad Request")

    def test_safety_dispatch_inhibit_release_requires_rationale_and_is_audited(self):
        self.app.service.set_dispatch_inhibit(True, "Enable site dispatch block")
        response = self.request("/api/safety/dispatch-inhibit", method="POST", body={
            "enabled": False, "reason": "Inspection completed and local operator reviewed",
        })
        self.assertEqual(response["status"], "200 OK")
        self.assertFalse(json.loads(response["body"])["data"]["dispatch_inhibited"])
        audit = json.loads(self.request("/api/audit")["body"])["data"]
        self.assertTrue(any(row["action"] == "SOFTWARE_DISPATCH_INHIBIT_RELEASED" for row in audit))

    def test_health_endpoint(self):
        response = self.request("/api/health")
        self.assertEqual(response["status"], "200 OK")
        data = json.loads(response["body"])
        self.assertTrue(data["ok"])
        self.assertEqual(data["data"]["mode"], "LOCAL_DEMO")
        self.assertEqual(data["data"]["maintenance_monitor"]["state"], "NOT_STARTED")
        self.assertFalse(data["data"]["maintenance_monitor"]["enabled"])
        settings_response = self.request("/api/settings")
        self.assertEqual(settings_response["status"], "200 OK")
        settings_data = json.loads(settings_response["body"])["data"]
        self.assertEqual(settings_data["version"], settings.APP_VERSION)



    def test_settings_endpoint_exposes_only_test_agent_configured_flag(self):
        with patch.object(settings, "TEST_AGENT_BASE_URL", "http://127.0.0.1:8787"):
            response = self.request("/api/settings")
        self.assertEqual(response["status"], "200 OK")
        payload = json.loads(response["body"])["data"]
        self.assertTrue(payload["test_agent_gateway"]["configured"])
        serialized = json.dumps(payload)
        self.assertNotIn("127.0.0.1:8787", serialized)
        self.assertNotIn("FARMW_TEST_AGENT_TOKEN", serialized)

    def test_model_provider_probe_endpoint_returns_safe_mock_status_and_audits(self):
        response = self.request("/api/models/probe", method="POST", body={})
        self.assertEqual(response["status"], "200 OK")
        result = json.loads(response["body"])["data"]
        self.assertEqual(result["provider"], "mock")
        self.assertEqual(result["status"], "READY")
        self.assertTrue(result["reachable"])
        self.assertTrue(result["model_available"])
        self.assertNotIn("api_key", result)
        audit = json.loads(self.request("/api/audit")["body"])["data"]
        self.assertTrue(any(item["action"] == "MODEL_PROVIDER_PROBED" for item in audit))

    def test_model_generation_test_uses_synthetic_data_and_returns_safe_result(self):
        response = self.request("/api/models/test-generation", method="POST", body={
            "scope": "chat", "provider_id": "mock", "model_id": "farmweave-deterministic-mock",
        })
        self.assertEqual(response["status"], "200 OK")
        payload = json.loads(response["body"])["data"]
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["provider_id"], "mock")
        self.assertNotIn("api_key", json.dumps(payload))
        usage = json.loads(self.request("/api/models/usage")["body"])["data"]
        self.assertGreaterEqual(usage["totals"]["requests"], 1)
        with self.app.service.db.connection() as conn:
            row = conn.execute("SELECT operation,status FROM model_gateway_calls ORDER BY created_at DESC LIMIT 1").fetchone()
        self.assertEqual(tuple(row), ("generation_test", "SUCCEEDED"))

    def test_capability_endpoint_returns_versioned_simulator_scoped_manifests(self):
        response = self.request("/api/capabilities")
        self.assertEqual(response["status"], "200 OK")
        data = json.loads(response["body"])["data"]
        self.assertEqual(data["scope"], "LOCAL_SIMULATOR_ONLY")
        self.assertFalse(data["physical_control_enabled"])
        self.assertEqual(len(data["skills"]["definitions"]), 1)
        self.assertTrue(data["skills"]["definitions"][0]["runtime_available"])
        self.assertEqual(len(data["capabilities"]["definitions"]), 2)
        self.assertEqual(len(data["runtime_adapters"]), 1)

    def test_agent_candidate_endpoint_registers_unverified_metadata_only(self):
        payload = {
            "name": "HTTP Field Agent", "provider": "Example Provider", "version": "2.0.0",
            "transport": "A2A", "documentation_ref": "https://example.org/agent",
            "declared_capabilities": ["farmweave.read.observations"],
            "requested_permissions": ["read:observations", "propose:missions"],
        }
        response = self.request("/api/agent-connect/candidates", method="POST", body=payload)
        self.assertEqual(response["status"], "201 Created")
        candidate = json.loads(response["body"])["data"]
        self.assertEqual(candidate["trust_status"], "UNVERIFIED")
        self.assertEqual(candidate["authority"], "ADVISORY_ONLY")
        self.assertFalse(candidate["connected"])
        self.assertFalse(candidate["execution_enabled"])
        listed = json.loads(self.request("/api/agents")["body"])["data"]
        self.assertTrue(any(item["id"] == candidate["id"] and not item["connected"] for item in listed))


    def test_external_agent_test_route_returns_advisory_only_result(self):
        result = {
            "candidate_id": "agent-candidate-1", "agent_name": "Local REST Agent",
            "observation_id": "OBS-TEST-1",
            "result": {"decision": "NO_ACTION", "reason": "Test response", "requested_skill": None,
                       "authority": "ADVISORY_ONLY", "execution_enabled": False},
            "connected": False, "execution_enabled": False, "trust_status": "UNVERIFIED",
        }
        with patch.object(self.app.service, "test_external_rest_agent", return_value=result):
            response = self.request(
                "/api/agent-connect/candidates/agent-candidate-1/test", method="POST",
                body={"observation_id": "OBS-TEST-1"},
            )
        self.assertEqual(response["status"], "200 OK")
        data = json.loads(response["body"])["data"]
        self.assertEqual(data["result"]["authority"], "ADVISORY_ONLY")
        self.assertFalse(data["execution_enabled"])

    def test_agent_candidate_endpoint_rejects_endpoint_and_credentials(self):
        base = {
            "name": "Unsafe Agent", "provider": "Untrusted", "version": "1.0.0", "transport": "REST_ADAPTER",
            "declared_capabilities": ["farmweave.read.observations"],
        }
        response = self.request("/api/agent-connect/candidates", method="POST", body={**base, "endpoint": "https://agent.example"})
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "agent_connection_not_supported")
        response = self.request("/api/agent-connect/candidates", method="POST", body={**base, "token": "secret"})
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "agent_connection_not_supported")

    def test_maintenance_run_history_endpoint_exposes_persisted_cycles_and_validates_limit(self):
        result = self.app.service.run_maintenance_cycle("SCHEDULED", "2026-12-16T12:00:00Z")
        response = self.request("/api/runtime/maintenance/runs?limit=3")
        self.assertEqual(response["status"], "200 OK")
        data = json.loads(response["body"])["data"]
        self.assertEqual(data["summary"]["total_runs"], 1)
        self.assertEqual(data["runs"][0]["id"], result["maintenance_run"]["id"])
        invalid = self.request("/api/runtime/maintenance/runs?limit=1000")
        self.assertEqual(invalid["status"], "400 Bad Request")

    def test_execution_deadline_sweep_endpoint_marks_expired_command_unknown(self):
        observation = self.app.service.list_observations()[0]
        mission = self.app.service.run_inspection_agent(observation["id"])["mission"]
        self.app.service.approve_mission(mission["id"], "HTTP deadline sweep test")
        dispatched = self.app.service.dispatch_mission(mission["id"])
        command_id = dispatched["commands"][0]["id"]
        with self.app.service.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE commands SET expires_at=? WHERE id=?", ("2020-01-01T00:00:00Z", command_id))
        response = self.request("/api/runtime/maintenance/sweep-expired", method="POST", body={"now": "2026-12-16T12:00:00Z"})
        self.assertEqual(response["status"], "200 OK")
        result = json.loads(response["body"])["data"]
        self.assertEqual(result["expired_count"], 1)
        self.assertEqual(result["maintenance_run"]["trigger_source"], "MANUAL")
        self.assertEqual(self.app.service.list_maintenance_runs(5)["summary"]["total_runs"], 1)
        detail = self.app.service.get_mission(mission["id"])
        self.assertEqual(detail["status"], "UNKNOWN")
        self.assertEqual(detail["commands"][0]["status"], "UNKNOWN")

    def test_http_rejects_nonstandard_json_numbers_and_duplicate_keys(self):
        nonstandard = self.request(
            "/api/sensor-connect/observations",
            method="POST",
            raw_body=b'{"external_event_id":"x","value":NaN}',
        )
        self.assertEqual(nonstandard["status"], "400 Bad Request")
        self.assertEqual(json.loads(nonstandard["body"])["error"]["code"], "invalid_json")

        duplicate = self.request(
            "/api/assets", method="POST", raw_body=b'{"name":"A","name":"B"}'
        )
        self.assertEqual(duplicate["status"], "400 Bad Request")
        self.assertEqual(json.loads(duplicate["body"])["error"]["code"], "invalid_json")

    def test_cross_origin_request_is_rejected(self):
        response = self.request("/api/health", origin="https://example.org")
        self.assertEqual(response["status"], "403 Forbidden")
        data = json.loads(response["body"])
        self.assertEqual(data["error"]["code"], "origin_rejected")

    def _create_external_robot_integration(self):
        asset = self.app.service.create_asset({"name": "HTTP Field UGV", "asset_type": "ground_robot", "location": "Test row"})
        adapter = self.app.service.register_robot_adapter({
            "name": "HTTP ROS bridge", "protocol_family": "ROS2", "adapter_version": "0.1.0",
            "vendor": "HTTP test", "support_status": "UNASSESSED", "declared_capabilities": ["telemetry.read"],
        })
        integration = self.app.service.create_robot_integration({"asset_id": asset["id"], "adapter_id": adapter["id"], "notes": "HTTP heartbeat test"})
        return asset, adapter, integration

    def test_robot_heartbeat_http_ingress_is_unverified_and_idempotent(self):
        _, _, integration = self._create_external_robot_integration()
        payload = {
            "integration_id": integration["id"], "source_id": "http-bridge-01", "external_event_id": "http-hb-001",
            "sequence_no": 1, "connection_state": "ONLINE", "observed_at": "2026-12-17T01:00:00Z",
            "details": {"battery_percent": 75.0, "firmware_version": "field-fw-1"},
        }
        # Use the current service clock to keep this test independent of test-run time.
        from app.services.farmweave_service import utc_now
        payload["observed_at"] = utc_now()
        first = self.request("/api/robot-connect/heartbeats", method="POST", body=payload)
        self.assertEqual(first["status"], "201 Created")
        record = json.loads(first["body"])["data"]["heartbeat"]
        self.assertEqual(record["evidence_class"], "EXTERNAL_REPORTED")
        self.assertFalse(record["identity_authenticated"])
        replay = self.request("/api/robot-connect/heartbeats", method="POST", body=payload)
        self.assertEqual(replay["status"], "200 OK")
        self.assertTrue(json.loads(replay["body"])["data"]["duplicate"])
        status = self.request("/api/robot-connect/device-status")
        device = next(item for item in json.loads(status["body"])["data"]["devices"] if item["integration_id"] == integration["id"])
        self.assertEqual(device["liveness"], "RECENT_REPORT_ONLINE")
        self.assertFalse(device["physical_device_verified"])

    def test_robot_heartbeat_http_rejects_sequence_replay_and_simulator_ingress(self):
        _, _, integration = self._create_external_robot_integration()
        from app.services.farmweave_service import utc_now
        payload = {
            "integration_id": integration["id"], "source_id": "http-bridge-02", "external_event_id": "http-hb-010",
            "sequence_no": 3, "connection_state": "DEGRADED", "observed_at": utc_now(), "details": {},
        }
        self.assertEqual(self.request("/api/robot-connect/heartbeats", method="POST", body=payload)["status"], "201 Created")
        replay_sequence = dict(payload, external_event_id="http-hb-011")
        rejected = self.request("/api/robot-connect/heartbeats", method="POST", body=replay_sequence)
        self.assertEqual(rejected["status"], "409 Conflict")
        self.assertEqual(json.loads(rejected["body"])["error"]["code"], "heartbeat_sequence_replay")

    def test_adapter_conformance_http_is_read_only_and_persisted(self):
        response = self.request("/api/robot-connect/conformance/run", method="POST", body={"adapter_id": "adapter-sim-inspection-v1"})
        self.assertEqual(response["status"], "200 OK")
        result = json.loads(response["body"])["data"]
        self.assertEqual(result["status"], "PASS")
        self.assertFalse(result["dispatch_invoked"])
        self.assertFalse(result["execution_authorized"])
        history = self.request("/api/robot-connect/conformance?limit=5")
        self.assertEqual(history["status"], "200 OK")
        runs = json.loads(history["body"])["data"]
        self.assertEqual(runs[0]["id"], result["run_id"])

    def test_adapter_candidate_cannot_run_conformance_via_http(self):
        _, adapter, _ = self._create_external_robot_integration()
        response = self.request("/api/robot-connect/conformance/run", method="POST", body={"adapter_id": adapter["id"]})
        self.assertEqual(response["status"], "404 Not Found")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "runtime_adapter_not_found")

    def test_sensor_connect_rest_ingress_is_idempotent_and_unverified(self):
        payload = {
            "external_event_id": "http-event-001",
            "source_id": "http-bridge-field-a",
            "asset_id": "SENSOR-SIM-001",
            "observed_at": "2026-12-16T09:30:00Z",
            "quantity": "soil_moisture",
            "value": 0.33,
            "unit": "m3/m3",
            "quality_flags": [],
            "provenance": {"driver": "http-test"},
            "schema_version": "1.0.0",
        }
        first = self.request("/api/sensor-connect/observations", method="POST", body=payload)
        self.assertEqual(first["status"], "201 Created")
        data = json.loads(first["body"])["data"]
        self.assertFalse(data["duplicate"])
        self.assertEqual(data["observation"]["evidence_class"], "EXTERNAL_REPORTED")
        self.assertIn("received_at", data["observation"])

        replay = self.request("/api/sensor-connect/observations", method="POST", body=payload)
        self.assertEqual(replay["status"], "200 OK")
        replay_data = json.loads(replay["body"])["data"]
        self.assertTrue(replay_data["duplicate"])
        self.assertEqual(replay_data["observation"]["id"], data["observation"]["id"])

        conflict = dict(payload, value=0.88)
        rejected = self.request("/api/sensor-connect/observations", method="POST", body=conflict)
        self.assertEqual(rejected["status"], "409 Conflict")
        self.assertEqual(json.loads(rejected["body"])["error"]["code"], "ingest_idempotency_conflict")

    def test_robot_connect_api_registers_unverified_adapter_and_manual_integration(self):
        overview = self.request("/api/robot-connect")
        self.assertEqual(overview["status"], "200 OK")
        initial = json.loads(overview["body"])["data"]
        self.assertTrue(any(item["adapter_kind"] == "BUILT_IN_SIMULATOR" for item in initial["adapters"]))
        self.assertEqual(len(initial["runtime_adapters"]), 1)
        self.assertEqual(initial["runtime_adapters"][0]["execution_mode"], "SIMULATOR_ASYNC")
        self.assertFalse(initial["runtime_adapters"][0]["physical_device_connected"])

        adapter_response = self.request("/api/robot-connect/adapters", method="POST", body={
            "name": "HTTP ROS adapter", "protocol_family": "ROS2", "adapter_version": "0.1.0",
            "declared_capabilities": ["inspect_zone"],
        })
        self.assertEqual(adapter_response["status"], "201 Created")
        adapter = json.loads(adapter_response["body"])["data"]
        self.assertEqual(adapter["lifecycle_status"], "REGISTERED_UNVERIFIED")
        after_candidate = json.loads(self.request("/api/robot-connect")["body"])["data"]
        self.assertEqual(len(after_candidate["runtime_adapters"]), 1)
        self.assertNotIn(adapter["id"], [item["adapter_id"] for item in after_candidate["runtime_adapters"]])

        asset_response = self.request("/api/assets", method="POST", body={"name": "HTTP robot", "asset_type": "ground_robot"})
        asset = json.loads(asset_response["body"])["data"]
        integration_response = self.request("/api/robot-connect/integrations", method="POST", body={
            "asset_id": asset["id"], "adapter_id": adapter["id"],
        })
        self.assertEqual(integration_response["status"], "201 Created")
        integration = json.loads(integration_response["body"])["data"]
        self.assertEqual(integration["lifecycle_status"], "MANUAL_ONLY")
        self.assertEqual(integration["control_scope"], "NO_WRITE")

        blocked_review = self.request(f"/api/robot-connect/integrations/{integration['id']}/review", method="POST", body={
            "decision": "APPROVE", "reason": "Should not pass an empty gate",
        })
        self.assertEqual(blocked_review["status"], "409 Conflict")
        self.assertEqual(json.loads(blocked_review["body"])["error"]["code"], "robot_acceptance_gate_incomplete")

    def test_robot_connect_http_ten_check_gate_and_review_keep_no_write(self):
        adapter_response = self.request("/api/robot-connect/adapters", method="POST", body={
            "name": "HTTP acceptance candidate", "protocol_family": "ROS2", "adapter_version": "0.1.0",
        })
        self.assertEqual(adapter_response["status"], "201 Created")
        adapter = json.loads(adapter_response["body"])["data"]
        asset_response = self.request("/api/assets", method="POST", body={
            "name": "HTTP acceptance robot", "asset_type": "ground_robot",
        })
        asset = json.loads(asset_response["body"])["data"]
        integration_response = self.request("/api/robot-connect/integrations", method="POST", body={
            "asset_id": asset["id"], "adapter_id": adapter["id"],
        })
        integration = json.loads(integration_response["body"])["data"]
        evidence = {
            "identity_firmware_confirmed": "DOCUMENTARY",
            "interface_legal_access_verified": "DOCUMENTARY",
            "capabilities_operating_domain_documented": "DOCUMENTARY",
            "read_write_permissions_established": "SECURITY_TEST",
            "data_semantics_documented": "CONFORMANCE_TEST",
            "adapter_conformance_tests_passed": "CONFORMANCE_TEST",
            "authentication_secrets_handled": "SECURITY_TEST",
            "failure_recovery_tested": "FAULT_TEST",
            "safety_boundary_defined": "SAFETY_REVIEW",
            "real_integration_test_passed": "VENDOR_SANDBOX",
        }
        checks = [{
            "check_key": key, "status": "PASS", "evidence_class": evidence_class,
            "evidence_ref": f"http-test:{key}", "notes": "HTTP route integration test",
        } for key, evidence_class in evidence.items()]
        checked = self.request(
            f"/api/robot-connect/integrations/{integration['id']}/checks", method="POST", body={"checks": checks},
        )
        self.assertEqual(checked["status"], "200 OK")
        self.assertEqual(json.loads(checked["body"])["data"]["lifecycle_status"], "READY_FOR_REVIEW")
        reviewed = self.request(
            f"/api/robot-connect/integrations/{integration['id']}/review", method="POST",
            body={"decision": "APPROVE", "reason": "All ten checks reviewed in the HTTP test."},
        )
        self.assertEqual(reviewed["status"], "200 OK")
        final = json.loads(reviewed["body"])["data"]
        self.assertEqual(final["lifecycle_status"], "OPERATOR_REVIEWED")
        self.assertEqual(final["control_scope"], "NO_WRITE")

    def test_mission_rest_actions_require_approval_then_dispatch(self):
        observation_response = self.request("/api/observations/simulate", method="POST")
        self.assertEqual(observation_response["status"], "201 Created")
        observation = json.loads(observation_response["body"])["data"]
        self.assertEqual(observation["evidence_class"], "SIMULATED")

        agent_response = self.request("/api/agents/run", method="POST", body={"observation_id": observation["id"]})
        self.assertEqual(agent_response["status"], "200 OK")
        proposal = json.loads(agent_response["body"])["data"]
        self.assertTrue(proposal["created"])
        mission_id = proposal["mission"]["id"]

        blocked = self.request(f"/api/missions/{mission_id}/dispatch", method="POST")
        self.assertEqual(blocked["status"], "409 Conflict")

        approved = self.request(
            f"/api/missions/{mission_id}/approve",
            method="POST",
            body={"reason": "Automated HTTP integration test"},
        )
        self.assertEqual(approved["status"], "200 OK")
        self.assertEqual(json.loads(approved["body"])["data"]["status"], "READY")

        preflight = self.request(f"/api/missions/{mission_id}/preflight")
        self.assertEqual(preflight["status"], "200 OK")
        preflight_data = json.loads(preflight["body"])["data"]
        self.assertTrue(preflight_data["can_dispatch"])
        self.assertEqual(preflight_data["status"], "PASS")
        self.assertEqual(len(preflight_data["checks"]), 15)
        self.assertFalse(preflight_data["physical_control_enabled"])

        dispatched = self.request(f"/api/missions/{mission_id}/dispatch", method="POST")
        self.assertEqual(dispatched["status"], "200 OK")
        mission = json.loads(dispatched["body"])["data"]
        self.assertEqual(mission["status"], "ACCEPTED")
        self.assertEqual(mission["dispatch_outcome"], "ACCEPTED_ASYNC")
        self.assertEqual(len(mission["commands"]), 1)
        command_id = mission["commands"][0]["id"]
        self.assertEqual(len(mission["commands"][0]["acknowledgements"]), 1)
        self.assertEqual(mission["commands"][0]["execution_events"], [])
        self.assertTrue(mission["commands"][0]["simulator_step_available"])
        self.assertEqual(mission["preflight_runs"][0]["status"], "PASS")

        running = self.request(f"/api/robot-connect/commands/{command_id}/simulator/advance", method="POST", body={"sequence_no": 1})
        self.assertEqual(running["status"], "200 OK")
        running_mission = json.loads(running["body"])["data"]
        self.assertEqual(running_mission["status"], "RUNNING")
        self.assertEqual(running_mission["commands"][0]["execution_events"][0]["sequence_no"], 1)

        completed = self.request(f"/api/robot-connect/commands/{command_id}/simulator/advance", method="POST", body={"sequence_no": 2})
        self.assertEqual(completed["status"], "200 OK")
        mission = json.loads(completed["body"])["data"]
        self.assertEqual(mission["status"], "COMPLETED")
        self.assertEqual(len(mission["commands"][0]["execution_events"]), 2)
        self.assertEqual([event["sequence_no"] for event in mission["commands"][0]["execution_events"]], [1, 2])
        self.assertFalse(mission["commands"][0]["simulator_step_available"])
        self.assertEqual(mission["evidence"][0]["evidence_class"], "SIMULATED")

        replay = self.request(f"/api/missions/{mission_id}/dispatch", method="POST")
        self.assertEqual(replay["status"], "200 OK")
        replayed_mission = json.loads(replay["body"])["data"]
        self.assertTrue(replayed_mission["dispatch_replayed"])
        self.assertEqual(replayed_mission["dispatch_outcome"], "COMPLETED")
        self.assertEqual(len(replayed_mission["commands"]), 1)

    def test_simulator_event_route_rejects_nonexistent_command(self):
        response = self.request("/api/robot-connect/commands/missing-command/simulator/advance", method="POST", body={"sequence_no": 1})
        self.assertEqual(response["status"], "404 Not Found")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "command_not_found")

    def test_unknown_mission_can_be_reconciled_through_http_without_retry(self):
        observation = self.app.service.list_observations()[0]
        proposal = self.app.service.run_inspection_agent(observation["id"])
        mission_id = proposal["mission"]["id"]
        self.app.service.approve_mission(mission_id, "HTTP test approval")
        invalid_result = RobotDispatchResult(
            acknowledgement_id="http-unknown-ack",
            acknowledgement_state="ACCEPTED",
            acknowledgement_source=self.app.service.robot.adapter_id,
            acknowledgement_details={"test": True},
            execution_events=[{
                "id": "http-out-of-sequence", "state": "COMPLETED",
                "occurred_at": "2026-12-16T09:00:00+00:00", "payload": {"test": True},
            }],
        )
        with patch.object(self.app.service.robot, "dispatch", return_value=invalid_result):
            unknown = self.app.service.dispatch_mission(mission_id)
        self.assertEqual(unknown["status"], "UNKNOWN")

        missing_ref = self.request(f"/api/missions/{mission_id}/reconcile", method="POST", body={
            "action": "NOT_EXECUTED_CONFIRMED", "reason": "Operator checked the field log.",
        })
        self.assertEqual(missing_ref["status"], "400 Bad Request")

        reconciled = self.request(f"/api/missions/{mission_id}/reconcile", method="POST", body={
            "action": "NOT_EXECUTED_CONFIRMED", "reason": "Operator checked the field log.",
            "evidence_ref": "field-log:http-test:12",
        })
        self.assertEqual(reconciled["status"], "200 OK")
        mission = json.loads(reconciled["body"])["data"]
        self.assertEqual(mission["status"], "BLOCKED")
        self.assertEqual(mission["evidence"][-1]["verification_status"], "OPERATOR_REPORTED_UNVERIFIED")
        retry = self.request(f"/api/missions/{mission_id}/dispatch", method="POST")
        self.assertEqual(retry["status"], "409 Conflict")
        self.assertEqual(json.loads(retry["body"])["error"]["code"], "dispatch_not_allowed")


if __name__ == "__main__":
    unittest.main()
