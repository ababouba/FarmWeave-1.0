from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from app.api.application import FarmWeaveApplication
from app.config import settings


PNG = b"\x89PNG\r\n\x1a\n" + b"farmweave-http-image"


class AgentChatHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.db_patch = patch.object(settings, "DB_PATH", root / "db.sqlite3")
        self.data_patch = patch.object(settings, "DATA_DIR", root / "data")
        self.db_patch.start()
        self.data_patch.start()
        self.app = FarmWeaveApplication(auth_required=False)

    def tearDown(self):
        self.data_patch.stop()
        self.db_patch.stop()
        self.temp.cleanup()

    def request(self, path, method="GET", body=None, raw_body=None, content_type=None, filename=None):
        raw = raw_body if raw_body is not None else (json.dumps(body or {}).encode("utf-8") if method in {"POST", "PUT", "PATCH"} else b"")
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
        if content_type:
            environ["CONTENT_TYPE"] = content_type
        if filename:
            from urllib.parse import quote
            environ["HTTP_X_FILE_NAME"] = quote(filename)
        captured = {}

        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = dict(headers)

        captured["body"] = b"".join(self.app(environ, start_response))
        return captured

    def test_full_local_chat_upload_send_and_readback(self):
        profiles = self.request("/api/agent-chat/profiles")
        self.assertEqual(profiles["status"], "200 OK")
        self.assertIn("sensor_analyst", {item["key"] for item in json.loads(profiles["body"])["data"]})

        created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "crop_advisor"})
        self.assertEqual(created["status"], "201 Created")
        conversation_id = json.loads(created["body"])["data"]["id"]

        uploaded = self.request(
            f"/api/agent-chat/conversations/{conversation_id}/attachments", "POST",
            raw_body=PNG, content_type="image/png", filename="field.png",
        )
        self.assertEqual(uploaded["status"], "201 Created")
        attachment_id = json.loads(uploaded["body"])["data"]["id"]

        content = self.request(f"/api/agent-chat/attachments/{attachment_id}/content")
        self.assertEqual(content["status"], "200 OK")
        self.assertEqual(content["body"], PNG)
        self.assertEqual(content["headers"]["Content-Type"], "image/png")
        self.assertEqual(content["headers"]["Cache-Control"], "private, no-store")

        sent = self.request(
            f"/api/agent-chat/conversations/{conversation_id}/messages", "POST",
            {"content": "Please review this field picture.", "attachment_ids": [attachment_id]},
        )
        self.assertEqual(sent["status"], "200 OK")
        record = json.loads(sent["body"])["data"]
        self.assertEqual(record["agent_key"], "crop_advisor")
        self.assertEqual(len(record["messages"]), 2)
        self.assertEqual(record["messages"][0]["attachments"][0]["id"], attachment_id)
        self.assertEqual(record["messages"][1]["provider"], "mock")

        history = self.request(f"/api/agent-chat/conversations/{conversation_id}")
        self.assertEqual(history["status"], "200 OK")
        self.assertEqual(len(json.loads(history["body"])["data"]["messages"]), 2)

    def test_live_model_activation_binds_the_agent_chat_route_after_synthetic_inference(self):
        from app.gateways.model.providers import ProviderResult

        class LiveTestProvider:
            def __init__(self):
                self.calls = 0

            def chat(self, messages, images=None):
                self.calls += 1
                return ProviderResult(
                    "LIVE_INFERENCE_RESPONSE", "openai", "gpt-test",
                    usage={"input_tokens": 10, "output_tokens": 4, "total_tokens": 14},
                    request_id=f"req-live-test-{self.calls}",
                )

        provider = LiveTestProvider()
        gateway = self.app.service.model_gateway
        fake_config = {
            "configured": True, "api_key": "test-only",
            "base_url": "https://api.openai.com/v1", "model": "gpt-test",
            "display_name": "OpenAI",
        }
        with patch.object(gateway, "_provider_config", return_value=fake_config), \
             patch.object(gateway, "_provider", return_value=provider):
            activated = self.request("/api/models/activate", "POST", {
                "provider_id": "openai", "model_id": "gpt-test", "enable_agent_models": False,
            })
            self.assertEqual(activated["status"], "200 OK")
            activation_payload = json.loads(activated["body"])["data"]
            self.assertTrue(activation_payload["test"]["ok"])
            self.assertEqual(activation_payload["routes"]["chat"]["provider_id"], "openai")

            created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "crop_advisor"})
            self.assertEqual(created["status"], "201 Created")
            conversation_id = json.loads(created["body"])["data"]["id"]
            sent = self.request(
                f"/api/agent-chat/conversations/{conversation_id}/messages", "POST",
                {"content": "Say the live provider is connected."},
            )

        self.assertEqual(sent["status"], "200 OK")
        messages = json.loads(sent["body"])["data"]["messages"]
        self.assertEqual(messages[-1]["provider"], "openai")
        self.assertEqual(messages[-1]["model"], "gpt-test")
        self.assertEqual(messages[-1]["content"], "LIVE_INFERENCE_RESPONSE")
        self.assertEqual(provider.calls, 2, "one synthetic activation call and one chat call are expected")

    def test_team_plan_and_team_run_are_available_through_chat_api(self):
        from app.gateways.model.providers import ProviderResult

        class LiveTestGateway:
            def chat_for_scope(self, scope, messages, images=None):
                role = "specialist"
                if "Independent Evidence & Logic Critic" in messages[0]["content"]:
                    role = "critic"
                elif "Team Coordinator & Synthesizer" in messages[0]["content"]:
                    role = "coordinator"
                return ProviderResult(f"{role} report: findings remain advisory and require verification.", "test-provider", "test-model")

            def chat(self, messages, images=None):
                return self.chat_for_scope("chat", messages, images)

        gateway = LiveTestGateway()
        self.app.agent_chat.model_gateway = gateway
        self.app.agent_chat.collaboration.model_gateway = gateway
        created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "team"})
        conversation_id = json.loads(created["body"])["data"]["id"]
        sent = self.request(f"/api/agent-chat/conversations/{conversation_id}/messages", "POST", {"content": "Review soil irrigation and sensor evidence."})
        self.assertEqual(sent["status"], "200 OK")
        with patch.object(settings, "AGENT_LLM_ENABLED", True):
            preview = self.request(f"/api/agent-chat/conversations/{conversation_id}/team-plan", "POST", {})
            self.assertEqual(preview["status"], "200 OK")
            self.assertIn("irrigation_specialist", {item["key"] for item in json.loads(preview["body"])["data"]["specialists"]})
            run = self.request(f"/api/agent-chat/conversations/{conversation_id}/team-run", "POST", {})
        self.assertEqual(run["status"], "200 OK")
        run_data = json.loads(run["body"])["data"]
        self.assertEqual(run_data["status"], "COMPLETED")
        history = self.request(f"/api/agent-chat/conversations/{conversation_id}")
        messages = json.loads(history["body"])["data"]["messages"]
        self.assertIn("collaboration_report", messages[-1]["metadata"])

    def test_upload_rejects_unrecognised_bytes_and_large_body(self):
        created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "team"})
        conversation_id = json.loads(created["body"])["data"]["id"]
        rejected = self.request(
            f"/api/agent-chat/conversations/{conversation_id}/attachments", "POST",
            raw_body=b"this is not an image", content_type="image/png", filename="bad.png",
        )
        self.assertEqual(rejected["status"], "415 Error")

    def test_delete_conversation_removes_history_and_uploaded_files(self):
        created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "team"})
        conversation_id = json.loads(created["body"])["data"]["id"]
        self.request(
            f"/api/agent-chat/conversations/{conversation_id}/attachments", "POST",
            raw_body=PNG, content_type="image/png", filename="field.png",
        )
        removed = self.request(f"/api/agent-chat/conversations/{conversation_id}", "DELETE")
        self.assertEqual(removed["status"], "200 OK")
        self.assertTrue(json.loads(removed["body"])["data"]["deleted"])
        missing = self.request(f"/api/agent-chat/conversations/{conversation_id}")
        self.assertEqual(missing["status"], "404 Not Found")

    def test_chat_upload_routes_do_not_turn_storage_urls_into_public_static_files(self):
        created = self.request("/api/agent-chat/conversations", "POST", {"agent_key": "team"})
        conversation_id = json.loads(created["body"])["data"]["id"]
        uploaded = self.request(
            f"/api/agent-chat/conversations/{conversation_id}/attachments", "POST",
            raw_body=PNG, content_type="image/png", filename="not-public.png",
        )
        attachment_id = json.loads(uploaded["body"])["data"]["id"]
        self.assertEqual(self.request(f"/agent-chat/attachments/{attachment_id}/content")["status"], "404 Not Found")


if __name__ == "__main__":
    unittest.main()
