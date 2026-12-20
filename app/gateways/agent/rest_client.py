"""Bounded REST test-agent client. Responses are advisory data, never commands."""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit


MAX_RESPONSE_BYTES = 256_000


class AgentTransportError(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validate_endpoint(base_url: str, allowed_hosts: set[str]) -> str:
    parsed = urlsplit(str(base_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AgentTransportError("A configured absolute HTTP(S) test-agent endpoint is required.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise AgentTransportError("Test-agent endpoint must not contain credentials, query or fragment values.")
    host = parsed.hostname.lower()
    is_loopback = host in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not is_loopback:
        raise AgentTransportError("Non-loopback test agents must use HTTPS.")
    if not is_loopback and host not in allowed_hosts:
        raise AgentTransportError("Remote test-agent host is not in FARMW_AGENT_ALLOWED_HOSTS.")
    return str(base_url).rstrip("/")


class ExternalRestAgentClient:
    def __init__(self, base_url: str, expected_agent_id: str, allowed_hosts: set[str] | None = None,
                 token: str = "", timeout: float = 8.0):
        self.base_url = _validate_endpoint(base_url, {host.lower() for host in (allowed_hosts or set())})
        parsed = urlsplit(self.base_url)
        is_loopback = parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
        if not is_loopback and not token:
            raise AgentTransportError("A bearer token is required for a non-loopback test agent.")
        self.expected_agent_id = expected_agent_id
        self.token = token
        self.timeout = max(1.0, min(float(timeout), 20.0))

    def propose(self, request_payload: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            f"{self.base_url}/propose",
            data=json.dumps(request_payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise AgentTransportError("Test-agent response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise AgentTransportError(f"Test agent returned HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, socket.timeout):
                raise AgentTransportError("Test-agent request timed out.") from exc
            raise AgentTransportError("Test-agent endpoint could not be reached.") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise AgentTransportError("Test-agent request timed out.") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AgentTransportError("Test agent returned invalid JSON.") from exc
        return self._validate_result(result)

    def _validate_result(self, result: Any) -> dict[str, Any]:
        allowed = {"agent_id", "version", "decision", "reason", "requested_skill", "confidence"}
        if not isinstance(result, dict) or set(result) != allowed:
            raise AgentTransportError("Test-agent response does not match the strict advisory proposal contract.")
        if result.get("agent_id") != self.expected_agent_id:
            raise AgentTransportError("Test-agent identity label did not match the configured candidate.")
        version = result.get("version")
        if not isinstance(version, str) or not version or len(version) > 40 or not all(
            char.isalnum() or char in ".+_-" for char in version
        ):
            raise AgentTransportError("Test-agent version is invalid.")
        decision = result.get("decision")
        if decision not in {"NO_ACTION", "PROPOSE_INSPECTION"}:
            raise AgentTransportError("Test agent returned a decision outside the advisory allowlist.")
        reason = result.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1200:
            raise AgentTransportError("Test-agent rationale must be a non-empty bounded string.")
        skill = result.get("requested_skill")
        if decision == "PROPOSE_INSPECTION" and skill != "inspect_zone":
            raise AgentTransportError("The only supported external advisory skill in this increment is inspect_zone.")
        if decision == "NO_ACTION" and skill is not None:
            raise AgentTransportError("NO_ACTION must not contain a requested skill.")
        confidence = result.get("confidence")
        if confidence is not None and (isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1):
            raise AgentTransportError("Confidence must be a number between zero and one, or null.")
        return {
            "agent_id": self.expected_agent_id,
            "version": version,
            "decision": decision,
            "reason": reason.strip(),
            "requested_skill": skill,
            "confidence": confidence,
            "authority": "ADVISORY_ONLY",
            "execution_enabled": False,
        }
