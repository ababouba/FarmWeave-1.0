"""Local guest demo-session tests for the loopback operator workspace."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from app.api.application import FarmWeaveApplication
from app.config import settings


class GuestDemoModeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self._db_patch = patch.object(settings, "DB_PATH", Path(self.temp_dir.name) / "demo.sqlite3")
        self._data_patch = patch.object(settings, "DATA_DIR", Path(self.temp_dir.name) / "data")
        self._demo_patch = patch.object(settings, "DEMO_MODE_ENABLED", True)
        self._provider_patch = patch.object(settings, "MODEL_PROVIDER", "mock")
        for item in (self._db_patch, self._data_patch, self._demo_patch, self._provider_patch):
            item.start()
        self.app = FarmWeaveApplication(auth_required=True)
        self.cookies: dict[str, str] = {}

    def tearDown(self):
        for item in (self._provider_patch, self._demo_patch, self._data_patch, self._db_patch):
            item.stop()
        self.temp_dir.cleanup()

    def request(self, path: str, method: str = "GET", body=None, csrf: bool = True, host: str = "127.0.0.1:8765"):
        raw = json.dumps(body or {}).encode("utf-8") if method in {"POST", "PUT", "PATCH"} else b""
        parsed = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed.path,
            "QUERY_STRING": parsed.query,
            "SERVER_NAME": "127.0.0.1",
            "SERVER_PORT": "8765",
            "HTTP_HOST": host,
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(raw),
            "CONTENT_LENGTH": str(len(raw)),
        }
        if self.cookies:
            environ["HTTP_COOKIE"] = "; ".join(f"{key}={value}" for key, value in self.cookies.items())
        if csrf and method not in {"GET", "HEAD", "OPTIONS"} and "fw_csrf" in self.cookies:
            environ["HTTP_X_CSRF_TOKEN"] = self.cookies["fw_csrf"]
        captured = {}

        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = headers

        captured["body"] = b"".join(self.app(environ, start_response))
        for header, value in captured.get("headers", []):
            if header.lower() == "set-cookie":
                cookie = SimpleCookie()
                cookie.load(value)
                for name, morsel in cookie.items():
                    if morsel["max-age"] == "0":
                        self.cookies.pop(name, None)
                    else:
                        self.cookies[name] = morsel.value
        return captured

    @staticmethod
    def data(response):
        return json.loads(response["body"].decode("utf-8")).get("data")

    def start_demo(self):
        status = self.data(self.request("/api/auth/status"))
        self.assertTrue(status["setup_required"])
        self.assertTrue(status["demo_mode_available"])
        self.assertFalse(status["authenticated"])
        started = self.request("/api/auth/demo", "POST", {}, csrf=False)
        self.assertEqual(started["status"], "200 OK")
        self.assertEqual(self.data(started)["user"]["role"], "DEMO")
        self.assertIn("fw_demo", self.cookies)
        self.assertIn("fw_csrf", self.cookies)

    def test_demo_button_route_opens_workspace_without_creating_account(self):
        self.start_demo()
        me = self.request("/api/auth/me")
        self.assertEqual(me["status"], "200 OK")
        self.assertEqual(self.data(me)["user"]["role"], "DEMO")
        with self.app.service.db.connection() as conn:
            users = conn.execute("SELECT COUNT(*) FROM auth_users WHERE is_active=1").fetchone()[0]
        self.assertEqual(users, 0)

    def test_demo_guest_cannot_probe_nexus_external_service(self):
        self.start_demo()
        response = self.request("/api/nexus/probe", "POST", {})
        self.assertEqual(response["status"], "403 Forbidden")

    def test_demo_guest_can_complete_simulated_mission_flow(self):
        self.start_demo()
        observation = self.data(self.request("/api/observations/simulate", "POST", {}))
        proposal = self.request("/api/agents/run", "POST", {"observation_id": observation["id"]})
        self.assertEqual(proposal["status"], "200 OK")
        mission = self.data(proposal)["mission"]
        self.assertEqual(mission["status"], "WAITING_APPROVAL")

        approved = self.request(f"/api/missions/{mission['id']}/approve", "POST", {"reason": "Guest simulator review"})
        self.assertEqual(approved["status"], "200 OK")
        self.assertEqual(self.data(approved)["status"], "READY")

        dispatched = self.request(f"/api/missions/{mission['id']}/dispatch", "POST", {})
        self.assertEqual(dispatched["status"], "200 OK")
        payload = self.data(dispatched)
        self.assertEqual(payload["dispatch_outcome"], "ACCEPTED_ASYNC")
        self.assertEqual(payload["status"], "ACCEPTED")
        self.assertTrue(payload["commands"])
        command_id = payload["commands"][0]["id"]
        self.assertTrue(payload["commands"][0]["simulator_step_available"])
        first_step = self.request(f"/api/robot-connect/commands/{command_id}/simulator/advance", "POST", {"sequence_no": 1})
        self.assertEqual(first_step["status"], "200 OK")
        self.assertEqual(self.data(first_step)["status"], "RUNNING")
        second_step = self.request(f"/api/robot-connect/commands/{command_id}/simulator/advance", "POST", {"sequence_no": 2})
        self.assertEqual(second_step["status"], "200 OK")
        self.assertEqual(self.data(second_step)["status"], "COMPLETED")

    def test_demo_guest_cannot_access_accounts_or_release_safety_inhibit(self):
        self.start_demo()
        self.assertEqual(self.request("/api/users")["status"], "403 Forbidden")
        self.assertEqual(
            self.request("/api/safety/dispatch-inhibit", "POST", {"enabled": False, "reason": "No supervisor"})["status"],
            "403 Forbidden",
        )
        enabled = self.request("/api/safety/dispatch-inhibit", "POST", {"enabled": True, "reason": "Demo safety test"})
        self.assertEqual(enabled["status"], "200 OK")

    def test_demo_guest_cannot_send_billable_model_generation_test(self):
        self.start_demo()
        response = self.request("/api/models/test-generation", "POST", {
            "scope": "chat", "provider_id": "openai", "model_id": "gpt-test",
        })
        self.assertEqual(response["status"], "403 Forbidden")
        activation = self.request("/api/models/activate", "POST", {
            "provider_id": "openrouter",
            "model_id": "nvidia/nemotron-3-ultra-550b-a55b:free",
            "enable_agent_models": False,
        })
        self.assertEqual(activation["status"], "403 Forbidden")
        self.assertEqual(self.request("/api/models/runtime-settings")["status"], "403 Forbidden")

    def test_demo_guest_cannot_call_external_agent_or_non_mock_model(self):
        self.start_demo()
        with patch.object(settings, "MODEL_PROVIDER", "openai"):
            self.assertEqual(self.request("/api/models/probe", "POST", {})["status"], "403 Forbidden")
            self.assertEqual(self.request("/api/models/advice", "POST", {"observation_id": "OBS-X"})["status"], "403 Forbidden")
        blocked = self.request("/api/agent-connect/candidates/candidate-x/test", "POST", {"observation_id": "OBS-X"})
        self.assertEqual(blocked["status"], "403 Forbidden")

    def test_demo_guest_cannot_approve_non_simulator_mission(self):
        self.start_demo()
        with patch.object(self.app.service, "get_mission", return_value={"id": "mission-manual", "asset": {"integration_mode": "manual_only", "status": "READ_ONLY_UNVERIFIED"}}):
            response = self.request("/api/missions/mission-manual/approve", "POST", {"reason": "Should be blocked"})
        self.assertEqual(response["status"], "403 Forbidden")
        self.assertEqual(self.data(response) if response["status"].startswith("2") else json.loads(response["body"])["error"]["code"], "demo_simulator_only")


    def test_demo_guest_cannot_reconcile_a_non_simulator_mission(self):
        self.start_demo()
        with patch.object(self.app.service, "get_mission", return_value={"id": "mission-manual", "asset": {"integration_mode": "manual_only", "status": "READ_ONLY_UNVERIFIED"}}):
            response = self.request("/api/missions/mission-manual/reconcile", "POST", {"action": "KEEP_UNKNOWN", "reason": "demo should not alter a physical record"})
        self.assertEqual(response["status"], "403 Forbidden")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "demo_simulator_only")

    def test_demo_guest_cannot_ingest_external_sensor_or_robot_reports(self):
        self.start_demo()
        external_observation = self.request("/api/sensor-connect/observations", "POST", {"source_id": "bridge-1"})
        self.assertEqual(external_observation["status"], "403 Forbidden")
        self.assertEqual(json.loads(external_observation["body"])["error"]["code"], "demo_external_ingress_blocked")
        heartbeat = self.request("/api/robot-connect/heartbeats", "POST", {"source_id": "bridge-1"})
        self.assertEqual(heartbeat["status"], "403 Forbidden")
        self.assertEqual(json.loads(heartbeat["body"])["error"]["code"], "demo_external_ingress_blocked")

    def test_demo_guest_cannot_modify_physical_integration_evidence(self):
        self.start_demo()
        response = self.request("/api/robot-connect/integrations/RI-1/checks", "POST", {"checks": []})
        self.assertEqual(response["status"], "403 Forbidden")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "demo_integration_evidence_blocked")

    def test_demo_session_requires_csrf_for_mutations_and_logout_invalidates_it(self):
        self.start_demo()
        csrf = self.cookies["fw_csrf"]
        self.assertEqual(self.request("/api/observations/simulate", "POST", {}, csrf=False)["status"], "403 Forbidden")
        logout = self.request("/api/auth/logout", "POST", {})
        self.assertEqual(logout["status"], "200 OK")
        self.assertNotIn("fw_demo", self.cookies)
        self.assertEqual(self.request("/api/auth/me")["status"], "401 Unauthorized")
        # A previously captured token remains invalid even if manually replayed.
        self.cookies["fw_demo"] = "invalid-replay"
        self.cookies["fw_csrf"] = csrf
        self.assertEqual(self.request("/api/auth/me")["status"], "401 Unauthorized")

    def test_demo_logout_returns_to_first_run_setup_but_preserves_local_records(self):
        self.start_demo()
        with self.app.service.db.connection() as conn:
            observations_before = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        created = self.request("/api/observations/simulate", "POST", {})
        self.assertEqual(created["status"], "201 Created")
        logout = self.request("/api/auth/logout", "POST", {})
        self.assertEqual(logout["status"], "200 OK")
        status = self.data(self.request("/api/auth/status"))
        self.assertTrue(status["setup_required"])
        self.assertTrue(status["demo_mode_available"])
        self.assertFalse(status["authenticated"])
        with self.app.service.db.connection() as conn:
            observations = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            accounts = conn.execute("SELECT COUNT(*) FROM auth_users WHERE is_active=1").fetchone()[0]
        self.assertEqual(observations, observations_before + 1)
        self.assertEqual(accounts, 0)

    def test_demo_session_is_ephemeral_and_expires(self):
        self.start_demo()
        token = self.cookies["fw_demo"]
        token_hash = self.app._demo_token_hash(token)
        with self.app._demo_sessions_lock:
            self.app._demo_sessions[token_hash]["expires_at"] = 0
        self.assertEqual(self.request("/api/auth/me")["status"], "401 Unauthorized")

    def test_demo_guest_sessions_have_a_bounded_in_memory_limit(self):
        with self.app._demo_sessions_lock:
            self.app._demo_sessions = {f"session-{index}": {"csrf_hash": "x", "expires_at": 9e99} for index in range(64)}
        response = self.request("/api/auth/demo", "POST", {}, csrf=False)
        self.assertEqual(response["status"], "429 Too Many Requests")
        self.assertEqual(json.loads(response["body"])["error"]["code"], "demo_session_limit")

    def test_demo_mode_can_be_disabled_by_configuration(self):
        app = self.app
        app.demo_mode_enabled = False
        response = self.request("/api/auth/demo", "POST", {}, csrf=False)
        self.assertEqual(response["status"], "404 Not Found")

    def test_demo_session_is_only_available_on_loopback_host(self):
        response = self.request("/api/auth/demo", "POST", {}, csrf=False, host="192.0.2.10:8765")
        self.assertEqual(response["status"], "403 Forbidden")


if __name__ == "__main__":
    unittest.main()
