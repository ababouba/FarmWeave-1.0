"""Bounded client for the user's NEXUS Enterprise AI Agent advisory API.

The remote NEXUS runtime is treated as an untrusted advisory source. Transport
is restricted to loopback HTTP or allowlisted HTTPS hosts, credentials are
server-side Basic Auth only, redirects are rejected, and response sizes/time
are bounded. It never forwards device commands or receives FarmWeave secrets.
"""
from __future__ import annotations

import base64
import json
import re
import socket
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit


MAX_RESPONSE_BYTES = 256_000


class NexusTransportError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_nexus_url(base_url: str, allowed_hosts: set[str] | None = None) -> str:
    parsed = urlsplit(str(base_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise NexusTransportError("NEXUS must use an absolute HTTP(S) base URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise NexusTransportError("NEXUS URL must not embed credentials, query strings or fragments.")
    if parsed.path not in {"", "/"}:
        raise NexusTransportError("NEXUS base URL must point to the service root.")
    host = parsed.hostname.lower()
    loopback = host in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not loopback:
        raise NexusTransportError("Remote NEXUS services must use HTTPS.")
    if not loopback and host not in {item.lower() for item in (allowed_hosts or set())}:
        raise NexusTransportError("Remote NEXUS host is not in FARMW_NEXUS_ALLOWED_HOSTS.")
    return f"{parsed.scheme}://{parsed.netloc}"


class NexusAdvisoryClient:
    def __init__(
        self,
        base_url: str,
        username: str = "",
        password: str = "",
        allowed_hosts: set[str] | None = None,
        timeout: float = 35.0,
        poll_interval: float = 0.5,
    ):
        self.base_url = validate_nexus_url(base_url, allowed_hosts)
        host = urlsplit(self.base_url).hostname.lower()
        loopback = host in {"localhost", "127.0.0.1", "::1"}
        if bool(username) != bool(password):
            raise NexusTransportError("Both NEXUS username and password must be supplied together.")
        if not loopback and (not username or not password):
            raise NexusTransportError("Remote NEXUS requires server-side Basic Auth credentials.")
        self.username = username
        self.password = password
        self.timeout = max(5.0, min(float(timeout), 55.0))
        self.poll_interval = max(0.2, min(float(poll_interval), 2.0))
        self.opener = urllib.request.build_opener(_NoRedirect())

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.username and self.password:
            token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        data = None if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise NexusTransportError("NEXUS response exceeded the 256 KiB limit.")
            value = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in {301, 302, 303, 307, 308}:
                raise NexusTransportError("NEXUS redirects are not followed.") from exc
            if exc.code in {401, 403}:
                raise NexusTransportError("NEXUS authentication was rejected.") from exc
            raise NexusTransportError(f"NEXUS returned HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, socket.timeout):
                raise NexusTransportError("NEXUS request timed out.") from exc
            raise NexusTransportError("NEXUS endpoint could not be reached.") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise NexusTransportError("NEXUS request timed out.") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise NexusTransportError("NEXUS returned invalid JSON.") from exc
        if not isinstance(value, dict):
            raise NexusTransportError("NEXUS response must be a JSON object.")
        return value

    def probe_service(self) -> dict[str, Any]:
        """Check NEXUS service/database reachability without invoking a model."""
        health = self._request("GET", "/api/health")
        agent = health.get("agent")
        if health.get("ok") is not True or health.get("database") != "up" or not isinstance(agent, dict):
            raise NexusTransportError("NEXUS health response did not confirm service and database readiness.")
        runtime_mode = agent.get("mode") if agent.get("mode") in {"live", "simulation"} else "unknown"
        version = str(agent.get("version") or "")[:40]
        keys = agent.get("keys") if isinstance(agent.get("keys"), dict) else {}
        try:
            available_keys = int(keys.get("available", 0) or 0)
        except (TypeError, ValueError, OverflowError):
            available_keys = 0
        return {
            "status": "SERVICE_REACHABLE",
            "database": "UP",
            "runtime_mode": runtime_mode,
            "agent_version": version,
            "available_provider_keys": max(0, min(1000, available_keys)),
            "model_inference_tested": False,
        }

    def run_advisory(self, task: str, mode: str = "debate") -> dict[str, Any]:
        created = self._request("POST", "/api/agent/runs", {
            "input": task[:4000],
            "mode": mode if mode in {"react", "plan_execute", "tot", "debate", "auto"} else "debate",
            "profile": "advisory",
            "title": "FarmWeave advisory review",
            "userId": "farmweave-bridge",
        })
        run_id = created.get("runId")
        if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id):
            raise NexusTransportError("NEXUS did not return a path-safe runId.")
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            detail = self._request("GET", f"/api/agent/runs/{run_id}")
            run = detail.get("run")
            if not isinstance(run, dict):
                raise NexusTransportError("NEXUS run detail did not contain a run object.")
            status = str(run.get("status", "")).lower()
            if status in {"completed", "failed", "cancelled"}:
                if status != "completed":
                    raise NexusTransportError(f"NEXUS advisory run ended with status {status}.")
                answer = run.get("answer")
                if not isinstance(answer, str) or not answer.strip():
                    raise NexusTransportError("NEXUS completed without an advisory answer.")
                return {
                    "run_id": run_id,
                    "thread_id": str(run.get("threadId") or created.get("threadId") or ""),
                    "mode": str(run.get("mode") or mode),
                    "status": status.upper(),
                    "answer": answer[:16000],
                    "confidence": run.get("confidence"),
                    "tokens_used": run.get("tokensUsed"),
                    "latency_ms": run.get("latencyMs"),
                    "llm_calls": run.get("llmCalls"),
                    "events_count": len(detail.get("events", [])) if isinstance(detail.get("events"), list) else 0,
                    "tools_count": len(detail.get("tools", [])) if isinstance(detail.get("tools"), list) else 0,
                }
            if status == "awaiting_approval":
                raise NexusTransportError("NEXUS advisory run unexpectedly requested an interactive approval; no approval is forwarded by FarmWeave.")
            time.sleep(self.poll_interval)
        raise NexusTransportError("NEXUS advisory run exceeded the configured polling deadline.")
