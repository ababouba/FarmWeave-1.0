"""Minimal WSGI HTTP application with same-origin JSON API and static frontend."""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import ipaddress
import hashlib
import secrets
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from typing import Any, Callable

from app.config import settings
from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService, ServiceError
from app.security.auth import AuthManager
from app.services.agent_chat import AgentChatService, owner_key
from app.services.evidence_ledger import EvidenceLedgerService
from app.gateways.model.providers import ProviderUnavailable


LOGGER = logging.getLogger("farmweave.http")
MAX_BODY_BYTES = 1_000_000


class FarmWeaveApplication:
    def __init__(self, auth_required: bool | None = None):
        self.service = FarmWeaveService(Database(settings.DB_PATH))
        self.agent_chat = AgentChatService(self.service.db, settings.DATA_DIR, model_gateway=self.service.model_gateway)
        self.evidence_ledger = EvidenceLedgerService(self.service.db)
        self.auth_required = settings.AUTH_REQUIRED if auth_required is None else bool(auth_required)
        self.auth = AuthManager(self.service.db, settings.DATA_DIR)
        self.demo_mode_enabled = bool(settings.DEMO_MODE_ENABLED)
        self._demo_sessions: dict[str, dict[str, Any]] = {}
        self._demo_sessions_lock = threading.Lock()
        self.maintenance_worker = None
        mimetypes.add_type("application/javascript", ".js")
        mimetypes.add_type("image/svg+xml", ".svg")
        mimetypes.add_type("application/manifest+json", ".webmanifest")

    def prepare_auth_bootstrap(self) -> str | None:
        if not self.auth_required:
            return None
        return self.auth.prepare_bootstrap()

    @staticmethod
    def _cookies(environ: dict[str, Any]) -> dict[str, str]:
        cookie = SimpleCookie()
        try:
            cookie.load(environ.get("HTTP_COOKIE", ""))
        except Exception:
            return {}
        return {key: morsel.value for key, morsel in cookie.items()}

    def _require_role(self, user: dict[str, Any], allowed: set[str]) -> None:
        if user.get("role") not in allowed:
            raise ServiceError("This action requires a supervisor account.", 403, "role_forbidden")

    @staticmethod
    def _demo_token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _create_demo_session(self) -> tuple[dict[str, Any], list[tuple[str, str]]]:
        """Create an ephemeral guest session; no account or password is stored."""
        if not self.demo_mode_enabled or not self.auth_required:
            raise ServiceError("Guest demo mode is disabled.", 404, "demo_mode_disabled")
        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        token_hash = self._demo_token_hash(session_token)
        csrf_hash = self._demo_token_hash(csrf_token)
        expires_at = time.time() + 8 * 60 * 60
        with self._demo_sessions_lock:
            # Expired sessions are discarded opportunistically.
            now = time.time()
            self._demo_sessions = {key: value for key, value in self._demo_sessions.items() if value["expires_at"] > now}
            if len(self._demo_sessions) >= 64:
                raise ServiceError("Too many active guest demo sessions on this local server. Sign out an existing guest session first.", 429, "demo_session_limit")
            self._demo_sessions[token_hash] = {"csrf_hash": csrf_hash, "expires_at": expires_at}
        user = {
            "id": "demo-guest", "username": "demo", "display_name": "Demo guest",
            "role": "DEMO", "session_hash": token_hash, "csrf_hash": csrf_hash, "demo": True,
        }
        headers = [
            ("Set-Cookie", f"fw_demo={session_token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={8 * 60 * 60}"),
            ("Set-Cookie", f"fw_csrf={csrf_token}; Path=/; SameSite=Strict; Max-Age={8 * 60 * 60}"),
            ("Set-Cookie", "fw_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"),
        ]
        with self.service.db.transaction(immediate=True) as conn:
            self.service._audit(conn, "demo:guest", "DEMO_SESSION_STARTED", "workspace", "local", {"scope": "LOCAL_SIMULATOR_ONLY"})
        return user, headers

    def _authenticate_demo(self, token: str) -> dict[str, Any] | None:
        if not token or not self.demo_mode_enabled:
            return None
        token_hash = self._demo_token_hash(token)
        now = time.time()
        with self._demo_sessions_lock:
            record = self._demo_sessions.get(token_hash)
            if not record:
                return None
            if record["expires_at"] <= now:
                self._demo_sessions.pop(token_hash, None)
                return None
            return {
                "id": "demo-guest", "username": "demo", "display_name": "Demo guest",
                "role": "DEMO", "session_hash": token_hash, "csrf_hash": record["csrf_hash"], "demo": True,
            }

    def _logout_demo(self, user: dict[str, Any]) -> list[tuple[str, str]]:
        # Guest conversations and their uploaded bytes are temporary by design.
        self.agent_chat.delete_owner_data(owner_key(user))
        self.evidence_ledger.delete_owner_data(owner_key(user))
        with self._demo_sessions_lock:
            self._demo_sessions.pop(user.get("session_hash", ""), None)
        with self.service.db.transaction(immediate=True) as conn:
            self.service._audit(conn, "demo:guest", "DEMO_SESSION_ENDED", "workspace", "local", {})
        return [
            ("Set-Cookie", "fw_demo=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"),
            ("Set-Cookie", "fw_csrf=; Path=/; SameSite=Strict; Max-Age=0"),
        ]

    def _require_demo_simulated_mission(self, mission_id: str) -> None:
        mission = self.service.get_mission(mission_id)
        asset = mission.get("asset") or {}
        if asset.get("integration_mode") != "simulator" or asset.get("status") != "READY_SIMULATED":
            raise ServiceError("Guest demo mode can approve or dispatch simulator missions only.", 403, "demo_simulator_only")

    def _require_demo_simulated_command(self, command_id: str) -> None:
        with self.service.db.connection() as conn:
            row = conn.execute("SELECT mission_id FROM commands WHERE id=?", (command_id,)).fetchone()
        if row is None:
            raise ServiceError("Command was not found.", 404, "command_not_found")
        self._require_demo_simulated_mission(str(row["mission_id"]))

    @staticmethod
    def _json(start_response: Callable, status: str, payload: dict[str, Any], headers: list[tuple[str, str]] | None = None):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        response_headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ]
        if headers:
            response_headers.extend(headers)
        start_response(status, response_headers)
        return [body]

    @staticmethod
    def _read_json(environ: dict[str, Any]) -> dict[str, Any]:
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError as exc:
            raise ServiceError("Invalid Content-Length header.", 400, "invalid_request") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ServiceError("Request body is too large.", 413, "request_too_large")
        raw = environ["wsgi.input"].read(length) if length else b"{}"
        def reject_nonstandard_constant(value: str):
            raise ValueError(f"Non-standard JSON numeric constant: {value}")

        def reject_duplicate_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"Duplicate JSON object key: {key}")
                result[key] = value
            return result

        try:
            data = json.loads(
                raw.decode("utf-8"),
                parse_constant=reject_nonstandard_constant,
                object_pairs_hook=reject_duplicate_keys,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise ServiceError("Request body must be strict UTF-8 JSON without duplicate keys or non-standard numeric values.", 400, "invalid_json") from exc
        if not isinstance(data, dict):
            raise ServiceError("JSON request body must be an object.", 400, "invalid_json_shape")
        return data

    @staticmethod
    def _read_binary(environ: dict[str, Any], max_bytes: int = 15 * 1024 * 1024) -> bytes:
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError as exc:
            raise ServiceError("Invalid Content-Length header.", 400, "invalid_request") from exc
        if length <= 0:
            raise ServiceError("An attachment body is required.", 400, "empty_attachment")
        if length > max_bytes:
            raise ServiceError("The attachment exceeds the 15 MB upload limit.", 413, "attachment_too_large")
        raw = environ["wsgi.input"].read(length)
        if len(raw) != length:
            raise ServiceError("The attachment upload was incomplete.", 400, "incomplete_attachment")
        return raw

    @staticmethod
    def _binary(start_response: Callable, status: str, content: bytes, mime_type: str, filename: str):
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)[:100] or "attachment"
        headers = [
            ("Content-Type", mime_type),
            ("Content-Length", str(len(content))),
            ("Content-Disposition", f'inline; filename="{safe_name}"'),
            ("Cache-Control", "private, no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        start_response(status, headers)
        return [content]

    @staticmethod
    def _check_origin(environ: dict[str, Any]) -> None:
        host = environ.get("HTTP_HOST", "")
        parsed_host = urlsplit(f"//{host}")
        hostname = (parsed_host.hostname or "").lower()
        local_host = hostname == "localhost"
        try:
            local_host = local_host or ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            pass
        if not local_host:
            raise ServiceError("Only loopback Host headers are accepted by this local build.", 403, "host_rejected")
        origin = environ.get("HTTP_ORIGIN")
        if not origin:
            return
        parsed = urlsplit(origin)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.netloc.lower() != host.lower():
            raise ServiceError("Cross-origin requests are not allowed.", 403, "origin_rejected")

    def _api(self, environ: dict[str, Any], start_response: Callable):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/")
        self._check_origin(environ)
        upload_route = method == "POST" and path.startswith("/api/agent-chat/conversations/") and path.endswith("/attachments")
        raw_upload = None
        body = self._read_json(environ) if method in {"POST", "PUT", "PATCH"} and not upload_route else {}
        cookies = self._cookies(environ)
        session_token = cookies.get("fw_session", "")
        current_user = self.auth.authenticate(session_token) if self.auth_required else {
            "id": "local_operator", "username": "local_operator", "display_name": "Local operator",
            "role": "SUPERVISOR", "session_hash": "", "csrf_hash": "",
        }
        if self.auth_required and not current_user:
            current_user = self._authenticate_demo(cookies.get("fw_demo", ""))

        # Minimal public authentication surface. Health intentionally remains public
        # and returns no secrets or user information.
        if path == "/api/auth/status" and method == "GET":
            setup = self.auth.bootstrap_status() if self.auth_required else {"setup_required": False, "authentication_required": False}
            status_data = setup | {
                "authenticated": bool(current_user),
                "user": ({k: current_user[k] for k in ("id", "username", "display_name", "role")} if current_user else None),
                "demo_mode_available": bool(self.auth_required and self.demo_mode_enabled),
            }
            return self._json(start_response, "200 OK", {"ok": True, "data": status_data})
        if path == "/api/auth/demo" and method == "POST":
            user, cookie_headers = self._create_demo_session()
            safe_user = {k: user[k] for k in ("id", "username", "display_name", "role")}
            return self._json(start_response, "200 OK", {"ok": True, "data": {"user": safe_user, "scope": "LOCAL_SIMULATOR_ONLY"}}, cookie_headers)
        if path == "/api/auth/bootstrap" and method == "POST":
            if not self.auth_required:
                raise ServiceError("Authentication is disabled in this test instance.", 404, "route_not_found")
            user, cookie_headers = self.auth.bootstrap(body.get("token"), body.get("username"), body.get("password"), body.get("display_name"))
            cookie_headers.append(("Set-Cookie", "fw_demo=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"))
            return self._json(start_response, "201 Created", {"ok": True, "data": {"user": user}}, cookie_headers)
        if path == "/api/auth/login" and method == "POST":
            if not self.auth_required:
                raise ServiceError("Authentication is disabled in this test instance.", 404, "route_not_found")
            user, cookie_headers = self.auth.login(body.get("username"), body.get("password"), environ.get("REMOTE_ADDR", ""))
            cookie_headers.append(("Set-Cookie", "fw_demo=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"))
            return self._json(start_response, "200 OK", {"ok": True, "data": {"user": user}}, cookie_headers)
        if path == "/api/auth/me" and method == "GET":
            if not current_user:
                raise ServiceError("Sign in is required.", 401, "authentication_required")
            return self._json(start_response, "200 OK", {"ok": True, "data": {"user": {k: current_user[k] for k in ("id", "username", "display_name", "role")}}})
        if path == "/api/health" and method == "GET":
            health = self.service.health()
            health["maintenance_monitor"] = (
                self.maintenance_worker.status() if self.maintenance_worker else {"state": "NOT_STARTED", "enabled": False}
            )
            return self._json(start_response, "200 OK", {"ok": True, "data": health})

        if self.auth_required:
            if not current_user:
                raise ServiceError("Sign in is required.", 401, "authentication_required")
            if method not in {"GET", "HEAD", "OPTIONS"}:
                csrf_cookie = cookies.get("fw_csrf", "")
                csrf_header = environ.get("HTTP_X_CSRF_TOKEN", "")
                if not self.auth.verify_csrf(current_user, csrf_cookie, csrf_header):
                    raise ServiceError("The request CSRF token is missing or invalid.", 403, "csrf_rejected")

        if upload_route:
            raw_upload = self._read_binary(environ)

        if path == "/api/auth/change-password" and method == "POST":
            if not self.auth_required or not current_user:
                raise ServiceError("Sign in is required.", 401, "authentication_required")
            if current_user.get("role") == "DEMO":
                raise ServiceError("Demo guest sessions do not have stored accounts or passwords.", 403, "demo_account_unavailable")
            headers = self.auth.change_password(current_user, body.get("current_password"), body.get("new_password"))
            return self._json(start_response, "200 OK", {"ok": True, "data": {"password_changed": True}}, headers)
        if path == "/api/auth/logout" and method == "POST":
            if not current_user:
                raise ServiceError("Sign in is required.", 401, "authentication_required")
            if current_user.get("role") == "DEMO":
                headers = self._logout_demo(current_user)
            else:
                headers = self.auth.logout(current_user) if self.auth_required else []
            return self._json(start_response, "200 OK", {"ok": True, "data": {"logged_out": True}}, headers)
        if path == "/api/users" and method == "GET":
            self._require_role(current_user, {"SUPERVISOR"})
            return self._json(start_response, "200 OK", {"ok": True, "data": self.auth.list_users()})
        if path == "/api/users" and method == "POST":
            self._require_role(current_user, {"SUPERVISOR"})
            user = self.auth.create_user(current_user, body.get("username"), body.get("password"), body.get("role"), body.get("display_name"))
            return self._json(start_response, "201 Created", {"ok": True, "data": user})
        if path.startswith("/api/users/") and method == "POST":
            self._require_role(current_user, {"SUPERVISOR"})
            parts = [part for part in path.strip("/").split("/") if part]
            if len(parts) == 4 and parts[:2] == ["api", "users"]:
                user_id, action = parts[2], parts[3]
                if action == "deactivate":
                    result = self.auth.deactivate_user(current_user, user_id)
                elif action == "password":
                    result = self.auth.set_password(current_user, user_id, body.get("password"))
                else:
                    raise ServiceError("Unknown user action.", 404, "route_not_found")
                return self._json(start_response, "200 OK", {"ok": True, "data": result})

        if path == "/api/overview" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.overview()})
        if self.auth_required and method == "GET":
            if path == "/api/models/providers" or (path.startswith("/api/models/providers/") and path.endswith("/models")) or path in {"/api/models/usage", "/api/models/agent-routes", "/api/models/runtime-settings"}:
                self._require_role(current_user, {"SUPERVISOR"})

        if self.auth_required and method not in {"GET", "HEAD", "OPTIONS"}:
            if method == "POST" and path == "/api/safety/dispatch-inhibit" and body.get("enabled") is False:
                self._require_role(current_user, {"SUPERVISOR"})
            if method == "POST" and path == "/api/nexus/probe":
                self._require_role(current_user, {"SUPERVISOR"})
            if method == "POST" and path in {"/api/models/probe", "/api/models/routes", "/api/models/test-generation", "/api/models/providers/credentials", "/api/models/agent-routes", "/api/models/activate"}:
                self._require_role(current_user, {"SUPERVISOR"})
            if method == "DELETE" and (path.startswith("/api/models/providers/") and path.endswith("/credentials") or path.startswith("/api/models/agent-routes/")):
                self._require_role(current_user, {"SUPERVISOR"})
            if method == "POST" and path.startswith("/api/missions/") and path.rsplit("/", 1)[-1] in {"approve", "reject"}:
                if current_user.get("role") == "DEMO":
                    demo_mission_id = path.strip("/").split("/")[-2]
                    self._require_demo_simulated_mission(demo_mission_id)
                else:
                    self._require_role(current_user, {"SUPERVISOR"})
            if method == "POST" and path.startswith("/api/robot-connect/integrations/") and path.endswith("/review"):
                self._require_role(current_user, {"SUPERVISOR"})
            if method == "POST" and (path.startswith("/api/evidence-ledger/sources/") and path.endswith("/review") or path.startswith("/api/evidence-ledger/claims/") and path.endswith("/review") or path.startswith("/api/evidence-ledger/conflicts/") and path.endswith("/disposition")):
                self._require_role(current_user, {"SUPERVISOR"})

        if current_user and current_user.get("role") == "DEMO":
            # Guest mode is a local simulator workspace: it must never ingest unverified
            # external device reports or alter physical integration assessment records.
            if method == "POST" and path in {"/api/sensor-connect/observations", "/api/robot-connect/heartbeats"}:
                raise ServiceError("Guest demo mode accepts built-in simulated data only; external device ingress is disabled.", 403, "demo_external_ingress_blocked")
            if method == "POST" and path.startswith("/api/robot-connect/integrations/") and path.endswith("/checks"):
                raise ServiceError("Guest demo mode cannot modify physical integration evidence.", 403, "demo_integration_evidence_blocked")
            # Guest mode must never trigger outbound calls to a configured external agent or real model provider.
            if path.startswith("/api/agent-connect/candidates/") and path.endswith("/test"):
                raise ServiceError("External agent connections are disabled in guest demo mode.", 403, "demo_external_connection_blocked")
            if path in {"/api/models/probe", "/api/models/advice", "/api/models/routes", "/api/models/test-generation", "/api/models/providers/credentials", "/api/models/agent-routes", "/api/models/activate", "/api/models/runtime-settings"} or path.startswith("/api/models/agent-routes/") or (path.startswith("/api/models/providers/") and path.endswith(("/models", "/credentials"))):
                raise ServiceError("Guest demo mode cannot access or configure external model providers.", 403, "demo_external_model_blocked")
            if path.startswith("/api/agent-chat/conversations/") and path.endswith("/team-run"):
                raise ServiceError("Guest DEMO cannot launch a multi-agent model workflow.", 403, "demo_external_model_blocked")
            if method == "POST" and (path.startswith("/api/evidence-ledger/sources/") and path.endswith("/review") or path.startswith("/api/evidence-ledger/claims/") and path.endswith("/review") or path.startswith("/api/evidence-ledger/conflicts/") and path.endswith("/disposition")):
                raise ServiceError("Guest DEMO can record temporary evidence but cannot make verification or review decisions.", 403, "demo_evidence_review_blocked")
            if method == "POST" and path == "/api/evidence-ledger/sources" and str(body.get("evidence_class", "USER_PROVIDED")).upper() not in {"SIMULATED", "USER_PROVIDED", "AI_GENERATED"}:
                raise ServiceError("Guest DEMO accepts simulated, user-provided or AI-generated evidence labels only.", 403, "demo_evidence_class_blocked")

        # Evidence ledger: sources, structured claims and human conflict dispositions.
        ledger_owner = owner_key(current_user)
        ledger_actor = ledger_owner
        if path == "/api/evidence-ledger" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.evidence_ledger.list_all(ledger_owner)})
        if path == "/api/evidence-ledger/sources" and method == "POST":
            result = self.evidence_ledger.create_source(ledger_owner, ledger_actor, body)
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        if path == "/api/evidence-ledger/claims" and method == "POST":
            result = self.evidence_ledger.create_claim(ledger_owner, ledger_actor, body)
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        ledger_segments = [part for part in path.strip("/").split("/") if part]
        if len(ledger_segments) == 5 and ledger_segments[:2] == ["api", "evidence-ledger"] and method == "POST":
            kind, record_id, action = ledger_segments[2], ledger_segments[3], ledger_segments[4]
            if kind == "sources" and action == "review":
                result = self.evidence_ledger.review_source(ledger_owner, ledger_actor, record_id, body.get("status"), body.get("reason"))
                return self._json(start_response, "200 OK", {"ok": True, "data": result})
            if kind == "claims" and action == "review":
                result = self.evidence_ledger.review_claim(ledger_owner, ledger_actor, record_id, body.get("status"), body.get("reason"))
                return self._json(start_response, "200 OK", {"ok": True, "data": result})
            if kind == "conflicts" and action == "disposition":
                result = self.evidence_ledger.resolve_conflict(ledger_owner, ledger_actor, record_id, body.get("action"), body.get("rationale"))
                return self._json(start_response, "200 OK", {"ok": True, "data": result})

        # User-owned shared memory. Records are explicit user saves and remain
        # unverified; they are retrieved only inside the same account workspace.
        if path == "/api/agent-chat/memory" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.agent_chat.collaboration.list_memory(owner_key(current_user))})
        if path == "/api/agent-chat/memory" and method == "POST":
            return self._json(start_response, "201 Created", {"ok": True, "data": self.agent_chat.collaboration.create_memory(owner_key(current_user), body)})
        if path.startswith("/api/agent-chat/memory/") and method == "DELETE":
            memory_id = path.rsplit("/", 1)[-1]
            return self._json(start_response, "200 OK", {"ok": True, "data": self.agent_chat.collaboration.delete_memory(owner_key(current_user), memory_id)})

        # Persistent advisory chat. Every record and attachment is scoped to the
        # authenticated account (and to a unique ephemeral DEMO session).
        if path == "/api/agent-chat/profiles" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.agent_chat.profiles()})
        if path == "/api/agent-chat/conversations" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.agent_chat.list_conversations(owner_key(current_user))})
        if path == "/api/agent-chat/conversations" and method == "POST":
            result = self.agent_chat.create_conversation(owner_key(current_user), str(body.get("agent_key", "team")))
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        if path.startswith("/api/agent-chat/attachments/"):
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 5 and segments[:3] == ["api", "agent-chat", "attachments"]:
                attachment_id, action = segments[3], segments[4]
                if action == "content" and method == "GET":
                    content, mime_type, filename = self.agent_chat.attachment_content(owner_key(current_user), attachment_id)
                    return self._binary(start_response, "200 OK", content, mime_type, filename)
                if action == "transcribe" and method == "POST":
                    result = self.agent_chat.transcribe_attachment(
                        owner_key(current_user), attachment_id, allow_external=current_user.get("role") != "DEMO"
                    )
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
                if action == "discard" and method == "DELETE":
                    result = self.agent_chat.discard_attachment(owner_key(current_user), attachment_id)
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/agent-chat/conversations/"):
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 4 and segments[:3] == ["api", "agent-chat", "conversations"]:
                conversation_id = segments[3]
                if method == "DELETE":
                    result = self.agent_chat.delete_conversation(owner_key(current_user), conversation_id)
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
                if method == "GET":
                    return self._json(start_response, "200 OK", {"ok": True, "data": self.agent_chat.get_conversation(owner_key(current_user), conversation_id)})
                if method == "PATCH":
                    result = self.agent_chat.update_agent(owner_key(current_user), conversation_id, str(body.get("agent_key", "team")))
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
            if len(segments) == 5 and segments[:3] == ["api", "agent-chat", "conversations"]:
                conversation_id, action = segments[3], segments[4]
                if action == "team-plan" and method == "POST":
                    result = self.agent_chat.collaboration.preview_plan(owner_key(current_user), conversation_id)
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
                if action == "team-run" and method == "POST":
                    result = self.agent_chat.collaboration.run_team_review(
                        owner_key(current_user), conversation_id, current_user.get("role", "OPERATOR")
                    )
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})
                if action == "attachments" and method == "POST":
                    filename = unquote(environ.get("HTTP_X_FILE_NAME", "attachment"))
                    declared_mime = environ.get("CONTENT_TYPE", "application/octet-stream")
                    result = self.agent_chat.save_attachment(owner_key(current_user), conversation_id, filename, declared_mime, raw_upload or b"")
                    return self._json(start_response, "201 Created", {"ok": True, "data": result})
                if action == "messages" and method == "POST":
                    result = self.agent_chat.send_message(
                        owner_key(current_user), current_user.get("role", "OPERATOR"), conversation_id,
                        str(body.get("content", "")), body.get("attachment_ids") if isinstance(body.get("attachment_ids"), list) else [],
                    )
                    return self._json(start_response, "200 OK", {"ok": True, "data": result})

        if path == "/api/settings" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.settings_summary()})
        if path == "/api/safety/status" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.safety_status()})
        if path == "/api/safety/dispatch-inhibit" and method == "POST":
            result = self.service.set_dispatch_inhibit(body.get("enabled"), body.get("reason"), actor=("demo:guest" if current_user.get("role") == "DEMO" else (f"user:{current_user['id']}" if self.auth_required else "local_operator")))
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/assets" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_assets()})
        if path == "/api/assets" and method == "POST":
            asset = self.service.create_asset(body)
            return self._json(start_response, "201 Created", {"ok": True, "data": asset})
        if path == "/api/observations" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_observations()})
        if path == "/api/sensor-connect/observations" and method == "POST":
            result = self.service.ingest_external_observation(body)
            status = "200 OK" if result.get("duplicate") else "201 Created"
            return self._json(start_response, status, {"ok": True, "data": result})
        if path == "/api/observations/simulate" and method == "POST":
            observation = self.service.create_simulated_observation()
            return self._json(start_response, "201 Created", {"ok": True, "data": observation})
        if path == "/api/agents" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_agents()})
        if path == "/api/agent-orchestration" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.agent_orchestration_overview()})
        if path == "/api/nexus/probe" and method == "POST":
            actor_id = f"user:{current_user['id']}" if self.auth_required else "local_operator"
            result = self.service.probe_nexus_service(actor_id)
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/agent-orchestration/runs" and method == "GET":
            query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False)
            try:
                limit = int(query.get("limit", ["10"])[0])
            except (TypeError, ValueError) as exc:
                raise ServiceError("Agent orchestration history limit must be an integer.", 400, "invalid_limit") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_agent_orchestration_runs(limit)})
        if path.startswith("/api/agent-orchestration/runs/") and method == "GET":
            run_id = path.rstrip("/").split("/")[-1]
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.get_agent_orchestration_run(run_id)})
        if path == "/api/agent-connect/candidates" and method == "POST":
            result = self.service.register_agent_candidate(body)
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        if path.startswith("/api/agent-connect/candidates/") and path.endswith("/test") and method == "POST":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 5 and segments[:3] == ["api", "agent-connect", "candidates"]:
                result = self.service.test_external_rest_agent(segments[3], str(body.get("observation_id", "")))
                return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/capabilities" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.capability_overview()})
        if path == "/api/runtime/maintenance/sweep-expired" and method == "POST":
            result = self.service.run_maintenance_cycle("MANUAL", body.get("now"))
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/runtime/maintenance/runs" and method == "GET":
            query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False)
            raw_limit = query.get("limit", ["25"])[0]
            try:
                limit = int(raw_limit)
            except (TypeError, ValueError) as exc:
                raise ServiceError("Maintenance history limit must be an integer.", 400, "invalid_limit") from exc
            result = self.service.list_maintenance_runs(limit)
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/agents/run" and method == "POST":
            actor_id = "demo:guest" if current_user.get("role") == "DEMO" else (
                f"user:{current_user['id']}" if self.auth_required else "local_operator"
            )
            result = self.service.run_inspection_agent(
                str(body.get("observation_id", "")),
                actor_id=actor_id,
                allow_model_agents=current_user.get("role") != "DEMO",
            )
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/missions" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_missions()})
        if path == "/api/audit" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_audit()})
        if path == "/api/robot-connect" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.robot_connect_overview()})
        if path == "/api/robot-connect/device-status" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.device_status_overview()})
        if path == "/api/robot-connect/heartbeats" and method == "POST":
            result = self.service.ingest_robot_heartbeat(body)
            status = "200 OK" if result.get("duplicate") else "201 Created"
            return self._json(start_response, status, {"ok": True, "data": result})
        if path == "/api/robot-connect/conformance" and method == "GET":
            query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False)
            try:
                limit = int(query.get("limit", ["10"])[0])
            except (TypeError, ValueError) as exc:
                raise ServiceError("Conformance history limit must be an integer.", 400, "invalid_limit") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.list_robot_adapter_conformance_runs(limit)})
        if path == "/api/robot-connect/conformance/run" and method == "POST":
            adapter_id = body.get("adapter_id")
            if not isinstance(adapter_id, str) or not adapter_id.strip():
                raise ServiceError("adapter_id is required.", 400, "invalid_adapter_id")
            result = self.service.run_robot_adapter_conformance(adapter_id.strip())
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/robot-connect/adapters" and method == "POST":
            result = self.service.register_robot_adapter(body)
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        if path == "/api/robot-connect/integrations" and method == "POST":
            result = self.service.create_robot_integration(body)
            return self._json(start_response, "201 Created", {"ok": True, "data": result})
        if path.startswith("/api/robot-connect/integrations/") and method == "POST":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 5 and segments[3]:
                integration_id, action = segments[3], segments[4]
                if action == "checks":
                    result = self.service.update_robot_integration_checks(integration_id, body)
                elif action == "review":
                    review_payload = dict(body)
                    review_payload["reviewed_by"] = (f"user:{current_user['id']}" if self.auth_required else str(body.get("reviewed_by", "local_operator")))
                    result = self.service.review_robot_integration(integration_id, review_payload)
                else:
                    raise ServiceError("Unknown robot integration action.", 404, "route_not_found")
                return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/robot-connect/commands/") and method == "POST":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 6 and segments[:3] == ["api", "robot-connect", "commands"] and segments[4:] == ["simulator", "advance"]:
                if current_user.get("role") == "DEMO":
                    self._require_demo_simulated_command(segments[3])
                result = self.service.advance_simulated_execution(segments[3], body.get("sequence_no"))
                return self._json(start_response, "200 OK", {"ok": True, "data": result})

        if path == "/api/models/status" and method == "GET":
            status_query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False)
            scope = (status_query.get("scope", ["default"])[0] or "default").strip()
            try:
                status = self.service.model_status(scope)
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_model_status_scope") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": status})
        if path == "/api/models/runtime-settings" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.model_runtime_settings()})
        if path == "/api/models/activate" and method == "POST":
            enabled = body.get("enable_agent_models", False)
            if not isinstance(enabled, bool):
                raise ServiceError("enable_agent_models must be a boolean.", 400, "invalid_model_activation_options")
            try:
                result = self.service.activate_model_provider(
                    str(body.get("provider_id", "")), str(body.get("model_id", "")), enabled,
                    f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 503, "model_activation_failed") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/providers" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.model_provider_catalog()})
        if path == "/api/models/agent-routes" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.model_agent_routes()})
        if path == "/api/models/agent-routes" and method == "POST":
            try:
                result = self.service.select_model_agent_route(
                    str(body.get("role_key", "")), str(body.get("provider_id", "")), str(body.get("model_id", "")),
                    f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_agent_model_route") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/models/agent-routes/") and method == "DELETE":
            role_key = path.rsplit("/", 1)[-1]
            try:
                result = self.service.clear_model_agent_route(
                    role_key, f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_agent_model_route") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/providers/credentials" and method == "POST":
            try:
                result = self.service.save_model_provider_credentials(
                    str(body.get("provider_id", "")), str(body.get("api_key", "")),
                    str(body.get("base_url", "")), f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_provider_credentials") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/models/providers/") and path.endswith("/credentials") and method == "DELETE":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) != 5 or segments[:3] != ["api", "models", "providers"] or segments[4] != "credentials":
                raise ServiceError("Provider credential route was not found.", 404, "route_not_found")
            provider_id = segments[3]
            try:
                result = self.service.remove_model_provider_credentials(
                    provider_id, f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_provider_credentials") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/models/providers/") and path.endswith("/models") and method == "GET":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) != 5:
                raise ServiceError("Provider route was not found.", 404, "route_not_found")
            provider_id = segments[3]
            try:
                result = self.service.discover_model_provider_models(provider_id)
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 503, "provider_discovery_unavailable") from exc
            with self.service.db.transaction(immediate=True) as conn:
                self.service._audit(conn, f"user:{current_user['id']}", "MODEL_PROVIDER_MODELS_DISCOVERED", "model_provider", provider_id, {"models_listed": result.get("models_listed", len(result.get("models", [])))})
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/routes" and method == "POST":
            try:
                result = self.service.select_model_route(
                    str(body.get("scope", "")), str(body.get("provider_id", "")),
                    str(body.get("model_id", "")), f"user:{current_user['id']}" if self.auth_required else "local_operator",
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 400, "invalid_model_route") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/probe" and method == "POST":
            result = self.service.probe_model_provider(str(body.get("provider_id")) if body.get("provider_id") else None, str(body.get("scope", "default")))
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/test-generation" and method == "POST":
            try:
                result = self.service.test_model_generation(
                    str(body.get("scope", "")), str(body.get("provider_id", "")), str(body.get("model_id", ""))
                )
            except ProviderUnavailable as exc:
                raise ServiceError(str(exc), 503, "model_generation_test_failed") from exc
            return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path == "/api/models/usage" and method == "GET":
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.model_usage_summary()})
        if path == "/api/models/advice" and method == "POST":
            result = self.service.model_advice(str(body.get("observation_id", "")))
            return self._json(start_response, "200 OK", {"ok": True, "data": result})

        if path.startswith("/api/missions/") and path.endswith("/preflight") and method == "GET":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 4 and segments[:2] == ["api", "missions"]:
                result = self.service.mission_preflight(segments[2])
                return self._json(start_response, "200 OK", {"ok": True, "data": result})
        if path.startswith("/api/missions/") and method == "GET":
            mission_id = path.rstrip("/").split("/")[-1]
            return self._json(start_response, "200 OK", {"ok": True, "data": self.service.get_mission(mission_id)})

        if path.startswith("/api/missions/") and method == "POST":
            segments = [part for part in path.strip("/").split("/") if part]
            if len(segments) == 4:
                _, _, mission_id, action = segments
                if action == "approve":
                    actor_id = "demo:guest" if current_user.get("role") == "DEMO" else (f"user:{current_user['id']}" if self.auth_required else "local_operator")
                    result = self.service.approve_mission(mission_id, str(body.get("reason", "")), actor_id=actor_id)
                elif action == "reject":
                    actor_id = "demo:guest" if current_user.get("role") == "DEMO" else (f"user:{current_user['id']}" if self.auth_required else "local_operator")
                    result = self.service.reject_mission(mission_id, str(body.get("reason", "")), actor_id=actor_id)
                elif action == "dispatch":
                    if current_user.get("role") == "DEMO":
                        self._require_demo_simulated_mission(mission_id)
                    result = self.service.dispatch_mission(mission_id)
                elif action == "reconcile":
                    if current_user.get("role") == "DEMO":
                        self._require_demo_simulated_mission(mission_id)
                    result = self.service.reconcile_mission(mission_id, body)
                else:
                    raise ServiceError("Unknown mission action.", 404, "route_not_found")
                return self._json(start_response, "200 OK", {"ok": True, "data": result})

        raise ServiceError("API route was not found.", 404, "route_not_found")

    def _static(self, environ: dict[str, Any], start_response: Callable):
        path = environ.get("PATH_INFO", "/")
        if path == "/":
            relative = "index.html"
        else:
            relative = path.lstrip("/")
        candidate = (settings.WEB_DIR / relative).resolve()
        try:
            candidate.relative_to(settings.WEB_DIR.resolve())
        except ValueError:
            return self._json(start_response, "404 Not Found", {"ok": False, "error": {"code": "not_found", "message": "Not found."}})
        if not candidate.is_file():
            return self._json(start_response, "404 Not Found", {"ok": False, "error": {"code": "not_found", "message": "Not found."}})
        try:
            body = candidate.read_bytes()
        except OSError:
            LOGGER.exception("Failed to read static asset %s", candidate)
            return self._json(start_response, "500 Internal Server Error", {"ok": False, "error": {"code": "asset_error", "message": "Static asset could not be read."}})
        content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/manifest+json", "image/svg+xml"}:
            content_type += "; charset=utf-8"
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-cache"),
        ]
        start_response("200 OK", headers)
        return [body]

    def __call__(self, environ: dict[str, Any], start_response: Callable):
        path = environ.get("PATH_INFO", "/")
        method = environ.get("REQUEST_METHOD", "GET").upper()
        security_headers = [
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "same-origin"),
            ("Permissions-Policy", "camera=(), microphone=(self), geolocation=()"),
            ("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"),
        ]
        original_start = start_response

        def secured_start(status: str, headers: list[tuple[str, str]], exc_info=None):
            return original_start(status, headers + security_headers, exc_info)

        try:
            if path.startswith("/api/"):
                if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    return self._json(secured_start, "405 Method Not Allowed", {"ok": False, "error": {"code": "method_not_allowed", "message": "Method not allowed."}}, [("Allow", "GET, POST, PUT, PATCH, DELETE")])
                response = self._api(environ, secured_start)
                return response
            if method != "GET":
                return self._json(secured_start, "405 Method Not Allowed", {"ok": False, "error": {"code": "method_not_allowed", "message": "Method not allowed."}}, [("Allow", "GET")])
            return self._static(environ, secured_start)
        except ServiceError as exc:
            return self._json(
                secured_start,
                f"{exc.status} {self._reason(exc.status)}",
                {"ok": False, "error": {"code": exc.code, "message": exc.message}},
            )
        except Exception:
            LOGGER.exception("Unhandled request error: %s %s", method, path)
            return self._json(
                secured_start,
                "500 Internal Server Error",
                {"ok": False, "error": {"code": "internal_error", "message": "An unexpected server error occurred."}},
            )

    @staticmethod
    def _reason(status: int) -> str:
        return {
            400: "Bad Request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Not Found",
            409: "Conflict",
            413: "Payload Too Large",
            429: "Too Many Requests",
            503: "Service Unavailable",
        }.get(status, "Error")


class LazyFarmWeaveApplication:
    """WSGI-compatible lazy application that avoids import-time database recovery.

    Importing this module must not create a second service instance. This proxy
    preserves the conventional ``application`` WSGI entry point while creating
    the concrete application only when the first request arrives.
    """

    def __init__(self):
        self._instance: FarmWeaveApplication | None = None
        self._lock = threading.Lock()

    def _get_instance(self) -> FarmWeaveApplication:
        if self._instance is None:
            with self._lock:
                if self._instance is None:
                    self._instance = FarmWeaveApplication(auth_required=settings.AUTH_REQUIRED)
        return self._instance

    def __call__(self, environ: dict[str, Any], start_response: Callable):
        return self._get_instance()(environ, start_response)

    def __getattr__(self, name: str):
        # Retain compatibility for WSGI launchers that inspect application attrs.
        return getattr(self._get_instance(), name)


application = LazyFarmWeaveApplication()
