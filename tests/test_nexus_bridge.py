from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.gateways.agent.contracts import AgentContext
from app.gateways.agent.nexus_advisor import NexusAdvisoryAgent
from app.gateways.agent.nexus_client import NexusAdvisoryClient, NexusTransportError, validate_nexus_url


class _NexusStub(BaseHTTPRequestHandler):
    seen: list[tuple[str, dict]] = []
    run_id = "nexus-run-test-1"
    answer = {
        "review_status": "CHALLENGE",
        "key_findings": ["Source calibration is not independently verified."],
        "risks": ["Do not infer irrigation need from one reading."],
        "missing_evidence": ["Recent repeated measurements."],
        "recommended_checks": ["Verify sensor calibration."],
        "limitations": ["Only a simulated sample was supplied."],
        "confidence": 0.72,
    }

    def log_message(self, *_args):
        return

    def _reply(self, payload: dict, status: int = 200):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.seen.append((self.command, body))
        self._reply({"runId": self.run_id, "threadId": "nexus-thread-test-1"}, 201)

    def do_GET(self):
        self.seen.append((self.command, {"path": self.path}))
        if self.path == "/api/health":
            self._reply({
                "ok": True,
                "database": "up",
                "agent": {"mode": "live", "version": "3.0.0", "keys": {"available": 2}},
            })
            return
        self._reply({
            "run": {
                "status": "completed", "answer": json.dumps(self.answer), "mode": "debate",
                "threadId": "nexus-thread-test-1", "tokensUsed": 123, "latencyMs": 44, "llmCalls": 3,
            },
            "events": [{"type": "run.completed"}], "tools": [],
        })


def _server():
    _NexusStub.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _NexusStub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_nexus_bridge_posts_advisory_profile_and_polls_run():
    server = _server()
    try:
        client = NexusAdvisoryClient(
            f"http://127.0.0.1:{server.server_port}", timeout=5, poll_interval=0.2
        )
        result = client.run_advisory("Review these bounded observations", "debate")
    finally:
        server.shutdown()
        server.server_close()

    assert result["status"] == "COMPLETED"
    assert result["run_id"] == "nexus-run-test-1"
    assert result["llm_calls"] == 3
    assert _NexusStub.seen[0][0] == "POST"
    assert _NexusStub.seen[0][1]["profile"] == "advisory"
    assert _NexusStub.seen[0][1]["mode"] == "debate"
    assert _NexusStub.seen[1][0] == "GET"
    assert _NexusStub.seen[1][1]["path"].endswith("nexus-run-test-1")


def test_nexus_bridge_rejects_untrusted_remote_urls_and_url_credentials():
    with pytest.raises(NexusTransportError):
        validate_nexus_url("http://nexus.example.com")
    with pytest.raises(NexusTransportError):
        validate_nexus_url("https://nexus.example.com", {"other.example.com"})
    with pytest.raises(NexusTransportError):
        validate_nexus_url("https://user:secret@nexus.example.com", {"nexus.example.com"})
    with pytest.raises(NexusTransportError):
        validate_nexus_url("https://nexus.example.com/path", {"nexus.example.com"})
    assert validate_nexus_url("https://nexus.example.com", {"NEXUS.EXAMPLE.COM"}) == "https://nexus.example.com"


def test_nexus_advisor_sends_only_bounded_observation_assets_and_prior_artifacts(monkeypatch):
    captured = {}

    class FakeClient:
        def run_advisory(self, prompt, mode):
            captured["prompt"] = prompt
            captured["mode"] = mode
            return {"run_id": "nexus-42", "mode": mode, "answer": json.dumps(_NexusStub.answer), "llm_calls": 2}

    agent = NexusAdvisoryAgent()
    monkeypatch.setattr(agent, "_client", lambda: FakeClient())
    monkeypatch.setattr("app.gateways.agent.nexus_advisor.settings.NEXUS_MODE", "debate")
    context = AgentContext(
        run_id="fw-run-1",
        observation={
            "id": "obs-1", "asset_id": "sensor-1", "quantity": "soil_moisture", "value": 0.31,
            "unit": "m3/m3", "evidence_class": "SIMULATED", "secret": "must-not-leave-farmweave",
        },
        assets=({"id": "ugv-1", "asset_type": "ground_robot", "status": "READY_SIMULATED", "capabilities": ["inspect_zone"], "api_key": "never-send"},),
        prior_outputs={
            "user_request": "Review the north greenhouse soil moisture reading and explain what evidence is missing.",
            "evidence_quality": {"status": "PASS"},
            "sensor_semantics": {"status": "REVIEW"},
            "policy_gate": {"internal_secret": "filtered"},
        },
    )
    output = agent.run(context)
    assert output["review_status"] == "CHALLENGE"
    assert output["nexus_run_id"] == "nexus-42"
    assert output["provenance"] == "UNTRUSTED_EXTERNAL_AGENT_OUTPUT"
    prompt = captured["prompt"]
    assert "must-not-leave-farmweave" not in prompt
    assert "never-send" not in prompt
    assert "internal_secret" not in prompt
    assert "evidence_quality" in prompt
    assert "north greenhouse soil moisture reading" in prompt
    assert "استشارية" in prompt


def test_nexus_advisor_rejects_expanded_or_malformed_review_contract():
    with pytest.raises(NexusTransportError):
        NexusAdvisoryAgent._parse_answer(json.dumps({**_NexusStub.answer, "execute_command": "move"}))
    with pytest.raises(NexusTransportError):
        NexusAdvisoryAgent._parse_answer(json.dumps({**_NexusStub.answer, "confidence": 4.5}))
    with pytest.raises(NexusTransportError):
        NexusAdvisoryAgent._parse_answer("not json")


def test_nexus_bridge_rejects_unsafe_run_identifier_before_polling():
    _NexusStub.run_id = "../admin"
    server = _server()
    try:
        client = NexusAdvisoryClient(
            f"http://127.0.0.1:{server.server_port}", timeout=5, poll_interval=0.2
        )
        with pytest.raises(NexusTransportError, match="path-safe runId"):
            client.run_advisory("Review these bounded observations", "debate")
    finally:
        server.shutdown()
        server.server_close()
        _NexusStub.run_id = "nexus-run-test-1"
    assert not any(method == "GET" for method, _ in _NexusStub.seen)


def test_nexus_health_probe_confirms_service_and_database_without_model_call():
    server = _server()
    try:
        client = NexusAdvisoryClient(f"http://127.0.0.1:{server.server_port}", timeout=5)
        result = client.probe_service()
    finally:
        server.shutdown()
        server.server_close()

    assert result == {
        "status": "SERVICE_REACHABLE", "database": "UP", "runtime_mode": "live",
        "agent_version": "3.0.0", "available_provider_keys": 2, "model_inference_tested": False,
    }
    assert _NexusStub.seen == [("GET", {"path": "/api/health"})]


def test_nexus_health_probe_rejects_unready_database():
    original = _NexusStub.do_GET

    def unhealthy(self):
        self.seen.append((self.command, {"path": self.path}))
        self._reply({"ok": False, "database": "down"}, 503)

    _NexusStub.do_GET = unhealthy
    server = _server()
    try:
        client = NexusAdvisoryClient(f"http://127.0.0.1:{server.server_port}", timeout=5)
        with pytest.raises(NexusTransportError, match="HTTP 503"):
            client.probe_service()
    finally:
        server.shutdown()
        server.server_close()
        _NexusStub.do_GET = original


def test_nexus_health_probe_sanitizes_provider_key_count():
    original = _NexusStub.do_GET

    def malformed(self):
        self.seen.append((self.command, {"path": self.path}))
        self._reply({"ok": True, "database": "up", "agent": {"keys": {"available": "not-a-number"}}})

    _NexusStub.do_GET = malformed
    server = _server()
    try:
        client = NexusAdvisoryClient(f"http://127.0.0.1:{server.server_port}", timeout=5)
        result = client.probe_service()
    finally:
        server.shutdown()
        server.server_close()
        _NexusStub.do_GET = original
    assert result["available_provider_keys"] == 0
    assert result["runtime_mode"] == "unknown"
