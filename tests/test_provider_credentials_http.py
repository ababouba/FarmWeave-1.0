import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from app.api.application import FarmWeaveApplication
from app.config import settings


class ProviderCredentialsHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.patches = [
            patch.object(settings, "DB_PATH", root / "db" / "test.sqlite3"),
            patch.object(settings, "DATA_DIR", root / "data"),
            patch.object(settings, "AUTH_REQUIRED", False),
        ]
        for item in self.patches:
            item.start()
        self.app = FarmWeaveApplication(auth_required=False)

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def request(self, path, method="GET", body=None, *, cookies="", csrf=""):
        raw = json.dumps(body or {}).encode("utf-8") if method in {"POST", "PUT", "PATCH"} else b""
        parsed = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed.path,
            "QUERY_STRING": parsed.query,
            "SERVER_NAME": "127.0.0.1",
            "SERVER_PORT": "8765",
            "HTTP_HOST": "127.0.0.1:8765",
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(raw),
            "CONTENT_LENGTH": str(len(raw)),
        }
        if cookies:
            environ["HTTP_COOKIE"] = cookies
        if csrf:
            environ["HTTP_X_CSRF_TOKEN"] = csrf
        captured = {}
        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = dict(headers)
        captured["body"] = b"".join(self.app(environ, start_response))
        return captured

    def test_save_key_updates_catalog_and_never_returns_or_audits_secret(self):
        sentinel = "sk-live-api-secret-MUST-NEVER-APPEAR"
        saved = self.request("/api/models/providers/credentials", "POST", {
            "provider_id": "openai", "api_key": sentinel, "base_url": "",
        })
        self.assertEqual(saved["status"], "200 OK")
        self.assertNotIn(sentinel.encode(), saved["body"])
        result = json.loads(saved["body"])["data"]
        self.assertTrue(result["api_key_present"])
        catalog = self.request("/api/models/providers")
        payload = json.loads(catalog["body"])["data"]
        openai = next(item for item in payload["providers"] if item["id"] == "openai")
        self.assertTrue(openai["configured"])
        self.assertTrue(openai["api_key_present"])
        self.assertEqual(openai["credential_source"], "LOCAL_VAULT")
        self.assertNotIn(sentinel, catalog["body"].decode())
        audit = self.request("/api/audit")
        self.assertNotIn(sentinel, audit["body"].decode())
        self.assertNotIn(sentinel.encode(), self.app.service.db.db_path.read_bytes())

    def test_delete_local_provider_key_removes_configured_status(self):
        self.request("/api/models/providers/credentials", "POST", {"provider_id": "deepseek", "api_key": "secret-123"})
        deleted = self.request("/api/models/providers/deepseek/credentials", "DELETE")
        self.assertEqual(deleted["status"], "200 OK")
        catalog = json.loads(self.request("/api/models/providers")["body"])["data"]
        deepseek = next(item for item in catalog["providers"] if item["id"] == "deepseek")
        self.assertFalse(deepseek["configured"])
        self.assertFalse(deepseek["api_key_present"])

    def test_credential_write_is_supervisor_only(self):
        # Reconfigure the test app with auth enabled and simulate an authenticated operator.
        self.app.auth_required = True
        self.app.auth.authenticate = lambda _token: {"id": "operator-1", "username": "operator", "role": "OPERATOR", "display_name": "Operator", "session_hash": "", "csrf_hash": ""}
        self.app.auth.verify_csrf = lambda *_args: True
        response = self.request(
            "/api/models/providers/credentials", "POST",
            {"provider_id": "openai", "api_key": "not-saved"},
            cookies="fw_session=session; fw_csrf=csrf", csrf="csrf",
        )
        self.assertEqual(response["status"], "403 Forbidden")
        self.assertNotIn(b"not-saved", response["body"])

    def test_provider_catalog_is_supervisor_only_when_authentication_is_enabled(self):
        self.app.auth_required = True
        self.app.auth.authenticate = lambda _token: {"id": "operator-1", "username": "operator", "role": "OPERATOR", "display_name": "Operator", "session_hash": "", "csrf_hash": ""}
        response = self.request("/api/models/providers", cookies="fw_session=session")
        self.assertEqual(response["status"], "403 Forbidden")

    def test_demo_guest_cannot_read_provider_catalog_or_model_list(self):
        self.app.auth_required = True
        self.app.auth.authenticate = lambda _token: None
        self.app._authenticate_demo = lambda _token: {"id": "demo-guest", "username": "demo", "role": "DEMO", "display_name": "Demo", "session_hash": "demo", "csrf_hash": "csrf"}
        catalog = self.request("/api/models/providers", cookies="fw_demo=demo-token; fw_csrf=csrf")
        models = self.request("/api/models/providers/openai/models", cookies="fw_demo=demo-token; fw_csrf=csrf")
        self.assertEqual(catalog["status"], "403 Forbidden")
        self.assertEqual(models["status"], "403 Forbidden")

    def test_demo_guest_cannot_write_provider_credentials(self):
        self.app.auth_required = True
        self.app.auth.authenticate = lambda _token: None
        self.app._authenticate_demo = lambda _token: {"id": "demo-guest", "username": "demo", "role": "DEMO", "display_name": "Demo", "session_hash": "demo", "csrf_hash": "csrf"}
        self.app.auth.verify_csrf = lambda *_args: True
        response = self.request(
            "/api/models/providers/credentials", "POST",
            {"provider_id": "openai", "api_key": "not-saved"},
            cookies="fw_demo=demo-token; fw_csrf=csrf", csrf="csrf",
        )
        self.assertEqual(response["status"], "403 Forbidden")
        self.assertNotIn(b"not-saved", response["body"])

    def test_per_agent_model_route_can_be_saved_read_and_reset(self):
        listed = self.request("/api/models/agent-routes")
        self.assertEqual(listed["status"], "200 OK")
        routes = json.loads(listed["body"])["data"]["routes"]
        self.assertGreaterEqual(len(routes), 10)
        crop = next(item for item in routes if item["role_key"] == "crop_specialist")
        self.assertTrue(crop["inherited_from_agents_route"])

        saved = self.request("/api/models/agent-routes", "POST", {
            "role_key": "crop_specialist", "provider_id": "mock", "model_id": "farmweave-deterministic-mock",
        })
        self.assertEqual(saved["status"], "200 OK")
        saved_route = json.loads(saved["body"])["data"]
        self.assertFalse(saved_route["inherited_from_agents_route"])
        self.assertEqual(saved_route["provider_id"], "mock")

        reset = self.request("/api/models/agent-routes/crop_specialist", "DELETE")
        self.assertEqual(reset["status"], "200 OK")
        self.assertTrue(json.loads(reset["body"])["data"]["inherited_from_agents_route"])

    def test_per_agent_model_routes_are_supervisor_only_and_demo_blocked(self):
        self.app.auth_required = True
        self.app.auth.authenticate = lambda _token: {"id": "operator-1", "username": "operator", "role": "OPERATOR", "display_name": "Operator", "session_hash": "", "csrf_hash": ""}
        response = self.request("/api/models/agent-routes")
        self.assertEqual(response["status"], "403 Forbidden")

        self.app.auth.authenticate = lambda _token: None
        self.app._authenticate_demo = lambda _token: {"id": "demo-guest", "username": "demo", "role": "DEMO", "display_name": "Demo", "session_hash": "demo", "csrf_hash": "csrf"}
        response = self.request("/api/models/agent-routes", cookies="fw_demo=demo-token; fw_csrf=csrf")
        self.assertEqual(response["status"], "403 Forbidden")

    def test_invalid_remote_http_base_url_is_rejected(self):
        response = self.request("/api/models/providers/credentials", "POST", {
            "provider_id": "custom", "api_key": "secret", "base_url": "http://remote.example.test/v1",
        })
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertNotIn(b"secret", response["body"])


if __name__ == "__main__":
    unittest.main()
