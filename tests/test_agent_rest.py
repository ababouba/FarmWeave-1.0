import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from app.config import settings
from app.gateways.agent.rest_client import AgentTransportError, ExternalRestAgentClient
from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService, ServiceError


class _AgentHandler(BaseHTTPRequestHandler):
    response_payload = {
        "agent_id": "FarmWeave Test REST Agent", "version": "1.2.0",
        "decision": "PROPOSE_INSPECTION", "reason": "Contract test only.",
        "requested_skill": "inspect_zone", "confidence": 0.7,
    }
    last_request = None

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).last_request = json.loads(self.rfile.read(length).decode("utf-8"))
        body = json.dumps(type(self).response_payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class ExternalAgentRestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _AgentHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        _AgentHandler.response_payload = {
            "agent_id": "FarmWeave Test REST Agent", "version": "1.2.0",
            "decision": "PROPOSE_INSPECTION", "reason": "Contract test only.",
            "requested_skill": "inspect_zone", "confidence": 0.7,
        }
        _AgentHandler.last_request = None

    def test_rest_agent_returns_bounded_advisory_contract(self):
        client = ExternalRestAgentClient(self.url, "FarmWeave Test REST Agent", timeout=2)
        result = client.propose({"contract": "farmweave.external-agent-proposal.v1", "authority": "ADVISORY_ONLY"})
        self.assertEqual(result["decision"], "PROPOSE_INSPECTION")
        self.assertEqual(result["authority"], "ADVISORY_ONLY")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(_AgentHandler.last_request["contract"], "farmweave.external-agent-proposal.v1")


    def test_remote_test_agent_requires_https_allowlist_and_bearer_token(self):
        with self.assertRaisesRegex(AgentTransportError, "token is required"):
            ExternalRestAgentClient("https://agent.example.org", "Agent", {"agent.example.org"}, token="")
        with self.assertRaisesRegex(AgentTransportError, "not in FARMW_AGENT_ALLOWED_HOSTS"):
            ExternalRestAgentClient("https://agent.example.org", "Agent", set(), token="secret")

    def test_rest_agent_rejects_identity_mismatch(self):
        _AgentHandler.response_payload["agent_id"] = "Unexpected Agent"
        client = ExternalRestAgentClient(self.url, "FarmWeave Test REST Agent", timeout=2)
        with self.assertRaisesRegex(AgentTransportError, "identity"):
            client.propose({"contract": "test"})

    def test_rest_agent_rejects_arbitrary_command_fields(self):
        _AgentHandler.response_payload["command"] = {"move": "forward"}
        client = ExternalRestAgentClient(self.url, "FarmWeave Test REST Agent", timeout=2)
        with self.assertRaisesRegex(AgentTransportError, "strict advisory"):
            client.propose({"contract": "test"})

    def test_rest_agent_rejects_command_decision_and_unsupported_skill(self):
        _AgentHandler.response_payload["decision"] = "DISPATCH_COMMAND"
        client = ExternalRestAgentClient(self.url, "FarmWeave Test REST Agent", timeout=2)
        with self.assertRaisesRegex(AgentTransportError, "allowlist"):
            client.propose({"contract": "test"})

    def test_service_external_agent_test_never_connects_or_creates_mission(self):
        with tempfile.TemporaryDirectory() as temporary:
            service = FarmWeaveService(Database(Path(temporary) / "test.sqlite3"))
            candidate = service.register_agent_candidate({
                "name": "FarmWeave Test REST Agent", "provider": "Local fixture", "version": "1.2.0",
                "transport": "REST_ADAPTER", "declared_capabilities": ["farmweave.propose.inspection"],
                "requested_permissions": ["read:observations", "propose:missions"],
            })
            observation = service.create_simulated_observation()
            with patch.object(settings, "TEST_AGENT_BASE_URL", self.url):
                result = service.test_external_rest_agent(candidate["id"], observation["id"])
            self.assertEqual(result["result"]["decision"], "PROPOSE_INSPECTION")
            self.assertFalse(result["connected"])
            self.assertFalse(result["execution_enabled"])
            self.assertEqual(result["trust_status"], "UNVERIFIED")
            self.assertEqual(service.list_missions(), [])
            listed = service.list_agents()
            record = next(item for item in listed if item["id"] == candidate["id"])
            self.assertFalse(record["connected"])
            self.assertFalse(record["execution_enabled"])
            self.assertTrue(any(item["action"] == "EXTERNAL_AGENT_ADVISORY_RECEIVED" for item in service.list_audit()))

    def test_service_rejects_agent_without_rest_transport_or_proposal_permission(self):
        with tempfile.TemporaryDirectory() as temporary:
            service = FarmWeaveService(Database(Path(temporary) / "test.sqlite3"))
            candidate = service.register_agent_candidate({
                "name": "Metadata only", "provider": "Example", "version": "1.0.0",
                "transport": "A2A", "declared_capabilities": ["farmweave.read.observations"],
                "requested_permissions": ["read:observations"],
            })
            observation = service.create_simulated_observation()
            with patch.object(settings, "TEST_AGENT_BASE_URL", self.url):
                with self.assertRaises(ServiceError) as error:
                    service.test_external_rest_agent(candidate["id"], observation["id"])
            self.assertEqual(error.exception.code, "agent_transport_not_supported")


if __name__ == "__main__":
    unittest.main()
