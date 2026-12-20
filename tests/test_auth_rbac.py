import io
import json
import tempfile
import unittest
from contextlib import closing
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from app.api.application import FarmWeaveApplication
from app.config import settings


class LocalAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_patcher = patch.object(settings, "DB_PATH", self.root / "auth.sqlite3")
        self.data_patcher = patch.object(settings, "DATA_DIR", self.root / "data")
        self.db_patcher.start()
        self.data_patcher.start()
        self.app = FarmWeaveApplication(auth_required=True)
        self.bootstrap_token = self.app.prepare_auth_bootstrap()
        self.assertIsNone(self.bootstrap_token)
        self.cookies = {}
        self.csrf = ""

    def tearDown(self):
        self.db_patcher.stop()
        self.data_patcher.stop()
        self.temp.cleanup()

    def request(self, path, method="GET", body=None, csrf=True, remote_addr="127.0.0.1"):
        raw = json.dumps(body or {}).encode("utf-8") if method in {"POST", "PUT", "PATCH"} else b""
        parsed = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed.path,
            "QUERY_STRING": parsed.query,
            "SERVER_NAME": "127.0.0.1",
            "SERVER_PORT": "8765",
            "HTTP_HOST": "127.0.0.1:8765",
            "REMOTE_ADDR": remote_addr,
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(raw),
            "CONTENT_LENGTH": str(len(raw)),
        }
        if self.cookies:
            environ["HTTP_COOKIE"] = "; ".join(f"{key}={value}" for key, value in self.cookies.items())
        if method not in {"GET", "HEAD", "OPTIONS"} and csrf and self.csrf:
            environ["HTTP_X_CSRF_TOKEN"] = self.csrf
        captured = {"headers": []}

        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = list(headers)
            captured["header_map"] = {k: v for k, v in headers if k != "Set-Cookie"}
            captured["set_cookies"] = [v for k, v in headers if k.lower() == "set-cookie"]

        captured["body"] = b"".join(self.app(environ, start_response))
        return captured

    def accept_cookies(self, response):
        for item in response.get("set_cookies", []):
            cookie = SimpleCookie()
            cookie.load(item)
            for key, morsel in cookie.items():
                if morsel.value:
                    self.cookies[key] = morsel.value
                else:
                    self.cookies.pop(key, None)
        self.csrf = self.cookies.get("fw_csrf", "")

    def bootstrap(self):
        response = self.request("/api/auth/bootstrap", "POST", {
            "username": "site.supervisor",
            "display_name": "Site Supervisor",
            "password": "Correct-Horse-Battery-2026!",
        }, csrf=False)
        self.assertEqual(response["status"], "201 Created")
        self.last_bootstrap_response = response
        self.accept_cookies(response)
        return json.loads(response["body"])["data"]["user"]

    def test_first_run_setup_without_token_creates_one_supervisor_and_session(self):
        status = json.loads(self.request("/api/auth/status")["body"])["data"]
        self.assertTrue(status["setup_required"])
        self.assertFalse(status["authenticated"])
        user = self.bootstrap()
        self.assertEqual(user["role"], "SUPERVISOR")
        self.assertTrue(self.cookies.get("fw_session"))
        self.assertFalse((self.root / "data" / "bootstrap-token.txt").exists())
        self.assertTrue(self.cookies.get("fw_csrf"))
        cookie_headers = "\n".join(self.last_bootstrap_response.get("set_cookies", []))
        self.assertIn("HttpOnly", cookie_headers)
        self.assertIn("SameSite=Strict", cookie_headers)
        self.assertIn("Max-Age=28800", cookie_headers)
        session_rows = self.app.auth.list_users()
        self.assertEqual(session_rows[0]["role"], "SUPERVISOR")
        me = json.loads(self.request("/api/auth/me")["body"])["data"]["user"]
        self.assertEqual(me["username"], "site.supervisor")
        repeated = self.request("/api/auth/bootstrap", "POST", {
            "token": self.bootstrap_token, "username": "second.supervisor", "password": "Correct-Horse-Battery-2026!",
        }, csrf=False)
        self.assertEqual(repeated["status"], "409 Conflict")

    def test_first_local_signup_without_token_is_supervisor_and_cannot_be_repeated(self):
        status = json.loads(self.request("/api/auth/status")["body"])["data"]
        self.assertEqual(status["first_account_role"], "SUPERVISOR")
        created = self.request("/api/auth/bootstrap", "POST", {
            "username": "first.owner", "display_name": "Farm Owner",
            "password": "A-Long-Local-Password-2026!",
        }, csrf=False)
        self.assertEqual(created["status"], "201 Created")
        user = json.loads(created["body"])["data"]["user"]
        self.assertEqual(user["role"], "SUPERVISOR")
        second = self.request("/api/auth/bootstrap", "POST", {
            "username": "second.owner", "password": "Another-Long-Password-2026!",
        }, csrf=False)
        self.assertEqual(second["status"], "409 Conflict")
        self.assertEqual(json.loads(second["body"])["error"]["code"], "bootstrap_already_completed")

    def test_legacy_expired_token_is_invalidated_and_does_not_block_first_account(self):
        token_path = self.root / "data" / "bootstrap-token.txt"
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text("obsolete-expired-token\n", encoding="utf-8")
        with self.app.service.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO auth_bootstrap(id,token_hash,expires_at,consumed_at,created_at)
                   VALUES('global','legacy-hash','2000-01-01T00:00:00Z',NULL,'2000-01-01T00:00:00Z')
                   ON CONFLICT(id) DO UPDATE SET token_hash=excluded.token_hash,
                   expires_at=excluded.expires_at,consumed_at=NULL,created_at=excluded.created_at"""
            )
        self.app.prepare_auth_bootstrap()
        self.assertFalse(token_path.exists())
        with self.app.service.db.connection() as conn:
            row = conn.execute("SELECT consumed_at FROM auth_bootstrap WHERE id='global'").fetchone()
        self.assertIsNotNone(row["consumed_at"])
        user, _headers = self.app.auth.bootstrap(None, "recovered.owner", "A-Long-Recovery-Password-2026!", "Recovered Owner")
        self.assertEqual(user["role"], "SUPERVISOR")

    def test_concurrent_first_signup_creates_exactly_one_supervisor(self):
        def create(username):
            try:
                user, _headers = self.app.auth.bootstrap(None, username, "A-Long-Concurrent-Password-2026!", username)
                return ("created", user["role"])
            except Exception as exc:
                return ("rejected", getattr(exc, "code", "unexpected_error"))

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, ["first.owner", "second.owner"]))
        self.assertEqual(sum(result[0] == "created" for result in results), 1)
        self.assertEqual(sum(result == ("rejected", "bootstrap_already_completed") for result in results), 1)
        active = [row for row in self.app.auth.list_users() if row["is_active"]]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["role"], "SUPERVISOR")

    def test_api_requires_session_and_post_requires_csrf(self):
        unauthorized = self.request("/api/overview")
        self.assertEqual(unauthorized["status"], "401 Unauthorized")
        self.bootstrap()
        csrf_missing = self.request("/api/observations/simulate", "POST", {}, csrf=False)
        self.assertEqual(csrf_missing["status"], "403 Forbidden")
        accepted = self.request("/api/observations/simulate", "POST", {})
        self.assertEqual(accepted["status"], "201 Created")
        # CSRF protection applies to every unsafe method, not only POST.
        patch_without_csrf = self.request("/api/safety/dispatch-inhibit", "PATCH", {"enabled": False}, csrf=False)
        self.assertEqual(patch_without_csrf["status"], "403 Forbidden")
        self.assertIn("object-src 'none'", patch_without_csrf["header_map"].get("Content-Security-Policy", ""))


    def test_nexus_health_probe_is_supervisor_only(self):
        self.bootstrap()
        with patch.object(self.app.service, "probe_nexus_service", return_value={
            "status": "SERVICE_REACHABLE", "database": "UP", "model_inference_tested": False,
        }) as probe:
            allowed = self.request("/api/nexus/probe", "POST", {})
            self.assertEqual(allowed["status"], "200 OK")
            probe.assert_called_once()

        self.request("/api/auth/logout", "POST", {})
        login = self.request("/api/auth/login", "POST", {
            "username": "site.supervisor", "password": "Correct-Horse-Battery-2026!",
        }, csrf=False)
        self.assertEqual(login["status"], "200 OK")
        self.accept_cookies(login)
        created = self.request("/api/users", "POST", {
            "username": "probe.operator", "display_name": "Probe Operator",
            "role": "OPERATOR", "password": "Operator-Password-2026!",
        })
        self.assertEqual(created["status"], "201 Created")
        self.request("/api/auth/logout", "POST", {})
        login = self.request("/api/auth/login", "POST", {
            "username": "probe.operator", "password": "Operator-Password-2026!",
        }, csrf=False)
        self.assertEqual(login["status"], "200 OK")
        self.accept_cookies(login)
        with patch.object(self.app.service, "probe_nexus_service") as probe:
            denied = self.request("/api/nexus/probe", "POST", {})
            self.assertEqual(denied["status"], "403 Forbidden")
            probe.assert_not_called()

    def test_first_supervisor_signup_is_rejected_for_non_loopback_host(self):
        raw = json.dumps({
            "username": "remote.claim", "password": "A-Long-Remote-Password-2026!",
        }).encode("utf-8")
        environ = {
            "REQUEST_METHOD": "POST", "PATH_INFO": "/api/auth/bootstrap", "QUERY_STRING": "",
            "SERVER_NAME": "farmweave.example", "SERVER_PORT": "8765", "HTTP_HOST": "farmweave.example:8765",
            "REMOTE_ADDR": "127.0.0.1", "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw)),
        }
        captured = {}
        def start_response(status, headers, exc_info=None):
            captured["status"] = status
        self.app(environ, start_response)
        self.assertEqual(captured["status"], "403 Forbidden")
        self.assertTrue(self.app.auth.bootstrap_status()["setup_required"])

    def test_loopback_host_restriction_rejects_dns_rebinding_hosts(self):
        environ = {
            "REQUEST_METHOD": "GET", "PATH_INFO": "/api/health", "QUERY_STRING": "",
            "SERVER_NAME": "farmweave.example", "SERVER_PORT": "8765", "HTTP_HOST": "farmweave.example:8765",
            "REMOTE_ADDR": "127.0.0.1", "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(b"{}"), "CONTENT_LENGTH": "0",
        }
        captured = {}
        def start_response(status, headers, exc_info=None):
            captured["status"] = status
        self.app(environ, start_response)
        self.assertEqual(captured["status"], "403 Forbidden")

    def test_operator_cannot_approve_or_release_inhibit_but_can_enable_it(self):
        supervisor = self.bootstrap()
        robot_asset = self.app.service.create_asset({"name": "RBAC test UGV", "asset_type": "ground_robot", "location": "Test zone"})
        adapter = self.app.service.register_robot_adapter({
            "name": "RBAC ROS candidate", "protocol_family": "ROS2", "adapter_version": "0.1.0",
            "vendor": "RBAC test", "support_status": "UNASSESSED", "declared_capabilities": ["telemetry.read"],
        })
        integration = self.app.service.create_robot_integration({"asset_id": robot_asset["id"], "adapter_id": adapter["id"], "notes": "RBAC test only"})
        created = self.request("/api/users", "POST", {
            "username": "field.operator", "display_name": "Field Operator",
            "role": "OPERATOR", "password": "Operator-Password-2026!",
        })
        self.assertEqual(created["status"], "201 Created")
        operator_user = json.loads(created["body"])["data"]
        supervisor_cookies, supervisor_csrf = dict(self.cookies), self.csrf

        self.cookies = {}
        self.csrf = ""
        login = self.request("/api/auth/login", "POST", {
            "username": "field.operator", "password": "Operator-Password-2026!",
        }, csrf=False)
        self.assertEqual(login["status"], "200 OK")
        self.accept_cookies(login)
        operator_csrf = self.csrf

        mission = self.app.service.run_inspection_agent(self.app.service.list_observations()[0]["id"])["mission"]
        denied_approval = self.request(f"/api/missions/{mission['id']}/approve", "POST", {"reason": "Operator must not approve"})
        self.assertEqual(denied_approval["status"], "403 Forbidden")
        denied_robot_review = self.request(
            f"/api/robot-connect/integrations/{integration['id']}/review", "POST",
            {"decision": "REJECT", "reason": "Operator must not review", "reviewed_by": "forged-name"},
        )
        self.assertEqual(denied_robot_review["status"], "403 Forbidden")

        enabled = self.request("/api/safety/dispatch-inhibit", "POST", {"enabled": True, "reason": "Unsafe local condition"})
        self.assertEqual(enabled["status"], "200 OK")
        released = self.request("/api/safety/dispatch-inhibit", "POST", {"enabled": False, "reason": "Attempted operator release"})
        self.assertEqual(released["status"], "403 Forbidden")

        self.cookies = supervisor_cookies
        self.csrf = supervisor_csrf
        approved = self.request(f"/api/missions/{mission['id']}/approve", "POST", {"reason": "Supervisor approval"})
        self.assertEqual(approved["status"], "200 OK")
        reviewed = self.request(
            f"/api/robot-connect/integrations/{integration['id']}/review", "POST",
            {"decision": "REJECT", "reason": "Supervisor review", "reviewed_by": "forged-name"},
        )
        self.assertEqual(reviewed["status"], "200 OK")
        self.assertEqual(json.loads(reviewed["body"])["data"]["reviewed_by"], f"user:{supervisor['id']}")
        released = self.request("/api/safety/dispatch-inhibit", "POST", {"enabled": False, "reason": "Supervisor reviewed local stop"})
        self.assertEqual(released["status"], "200 OK")
        audit = json.loads(self.request("/api/audit")["body"])["data"]
        self.assertTrue(any(item["actor_id"] == f"user:{supervisor['id']}" and item["action"] == "HUMAN_APPROVAL_RECORDED" for item in audit))

    def test_login_rate_limit_and_logout_revoke_session(self):
        self.bootstrap()
        self.cookies = {}
        self.csrf = ""
        response = None
        for _ in range(5):
            response = self.request("/api/auth/login", "POST", {"username": "site.supervisor", "password": "wrong-password"}, csrf=False, remote_addr="192.0.2.10")
        self.assertEqual(response["status"], "401 Unauthorized")
        limited = self.request("/api/auth/login", "POST", {"username": "site.supervisor", "password": "wrong-password"}, csrf=False, remote_addr="192.0.2.10")
        self.assertEqual(limited["status"], "429 Too Many Requests")

        login = self.request("/api/auth/login", "POST", {"username": "site.supervisor", "password": "Correct-Horse-Battery-2026!"}, csrf=False, remote_addr="192.0.2.11")
        self.assertEqual(login["status"], "200 OK")
        self.accept_cookies(login)
        logout = self.request("/api/auth/logout", "POST", {})
        self.assertEqual(logout["status"], "200 OK")
        self.accept_cookies(logout)
        self.assertEqual(self.request("/api/overview")["status"], "401 Unauthorized")

    def test_last_supervisor_cannot_be_deactivated_and_password_reset_revokes_sessions(self):
        supervisor = self.bootstrap()
        last = self.request(f"/api/users/{supervisor['id']}/deactivate", "POST", {})
        self.assertEqual(last["status"], "409 Conflict")
        operator = self.app.auth.create_user(supervisor, "another.operator", "Another-Password-2026!", "OPERATOR")
        supervisor_cookies, supervisor_csrf = dict(self.cookies), self.csrf
        self.cookies, self.csrf = {}, ""
        operator_login = self.request("/api/auth/login", "POST", {
            "username": "another.operator", "password": "Another-Password-2026!",
        }, csrf=False)
        self.assertEqual(operator_login["status"], "200 OK")
        self.accept_cookies(operator_login)
        old_session_cookies = dict(self.cookies)
        self.cookies, self.csrf = supervisor_cookies, supervisor_csrf
        reset = self.request(f"/api/users/{operator['id']}/password", "POST", {"password": "New-Operator-Password-2026!"})
        self.assertEqual(reset["status"], "200 OK")
        self.cookies, self.csrf = old_session_cookies, old_session_cookies.get("fw_csrf", "")
        self.assertEqual(self.request("/api/overview")["status"], "401 Unauthorized")
        self.assertEqual(self.app.auth.get_user(operator["id"])["role"], "OPERATOR")

    def test_user_can_change_own_password_and_all_old_sessions_are_revoked(self):
        self.bootstrap()
        old_session = dict(self.cookies)
        response = self.request("/api/auth/change-password", "POST", {
            "current_password": "wrong-current-password",
            "new_password": "New-Strong-Password-2026!",
        })
        self.assertEqual(response["status"], "401 Unauthorized")
        changed = self.request("/api/auth/change-password", "POST", {
            "current_password": "Correct-Horse-Battery-2026!",
            "new_password": "New-Strong-Password-2026!",
        })
        self.assertEqual(changed["status"], "200 OK")
        self.assertTrue(any("Max-Age=0" in item for item in changed.get("set_cookies", [])))
        self.cookies, self.csrf = old_session, old_session.get("fw_csrf", "")
        self.assertEqual(self.request("/api/overview")["status"], "401 Unauthorized")
        self.cookies, self.csrf = {}, ""
        login_old = self.request("/api/auth/login", "POST", {
            "username": "site.supervisor", "password": "Correct-Horse-Battery-2026!",
        }, csrf=False)
        self.assertEqual(login_old["status"], "401 Unauthorized")
        login_new = self.request("/api/auth/login", "POST", {
            "username": "site.supervisor", "password": "New-Strong-Password-2026!",
        }, csrf=False)
        self.assertEqual(login_new["status"], "200 OK")

    def test_evidence_ledger_human_reviews_are_supervisor_only(self):
        supervisor = self.bootstrap()
        created_source = self.request("/api/evidence-ledger/sources", "POST", {
            "source_type": "OPERATOR_NOTE", "evidence_class": "USER_PROVIDED",
            "title": "RBAC ledger source", "content": "Review authorization test.",
        })
        self.assertEqual(created_source["status"], "201 Created")
        source_id = json.loads(created_source["body"])["data"]["id"]
        self.request("/api/users", "POST", {
            "username": "ledger.operator", "display_name": "Ledger Operator",
            "role": "OPERATOR", "password": "Ledger-Operator-Password-2026!",
        })
        self.request("/api/auth/logout", "POST", {})
        self.cookies, self.csrf = {}, ""
        login = self.request("/api/auth/login", "POST", {
            "username": "ledger.operator", "password": "Ledger-Operator-Password-2026!",
        }, csrf=False)
        self.assertEqual(login["status"], "200 OK")
        self.accept_cookies(login)
        denied = self.request(f"/api/evidence-ledger/sources/{source_id}/review", "POST", {
            "status": "HUMAN_REVIEWED", "reason": "Operator should not self-verify evidence.",
        })
        self.assertEqual(denied["status"], "403 Forbidden")
        self.assertEqual(json.loads(denied["body"])["error"]["code"], "role_forbidden")

    def test_expired_session_is_rejected(self):
        self.bootstrap()
        with self.app.service.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE auth_sessions SET expires_at='2000-01-01T00:00:00Z'")
        self.assertEqual(self.request("/api/overview")["status"], "401 Unauthorized")


if __name__ == "__main__":
    unittest.main()
