import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.gateways.model.gateway import ModelGateway
from app.gateways.model.providers import ProviderResult, ProviderUnavailable
from app.repositories.database import Database


class _SyntheticProvider:
    def __init__(self):
        self.messages = None
        self.images = None

    def chat(self, messages, images=None):
        self.messages = messages
        self.images = images
        return ProviderResult(
            "FARMW_MODEL_TEST_OK", "openai", "gpt-test",
            usage={"input_tokens": 8, "output_tokens": 3, "total_tokens": 11},
            request_id="req-synthetic-test",
        )


class _EmptySyntheticProvider:
    def chat(self, messages, images=None):
        return ProviderResult("", "openai", "gpt-test", usage={}, request_id="req-empty")


class ModelGenerationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp_dir.name) / "farmweave.sqlite3")
        self.db.migrate()
        self.gateway = ModelGateway(self.db)
        self.fake_provider = _SyntheticProvider()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_generation_test_sends_only_synthetic_prompt_and_records_usage(self):
        with patch("app.gateways.model.gateway.provider_config", return_value={"configured": True}), \
             patch.object(self.gateway, "_provider", return_value=self.fake_provider):
            result = self.gateway.test_generation("chat", "openai", "gpt-test")
        self.assertTrue(result["ok"])
        self.assertEqual(result["text"], "FARMW_MODEL_TEST_OK")
        self.assertEqual(self.fake_provider.images, [])
        self.assertIn("FARMW_MODEL_TEST_OK", self.fake_provider.messages[-1]["content"])
        prompt = repr(self.fake_provider.messages)
        self.assertNotIn("mission", prompt.lower())
        self.assertNotIn("observation", prompt.lower())
        with self.db.connection() as conn:
            row = conn.execute("SELECT operation,status,total_tokens FROM model_gateway_calls").fetchone()
        self.assertEqual(tuple(row), ("generation_test", "SUCCEEDED", 11))

    def test_generation_test_rejects_invalid_scope_or_model_before_provider_call(self):
        with patch("app.gateways.model.gateway.provider_config", return_value={"configured": True}), \
             patch.object(self.gateway, "_provider") as provider_factory:
            with self.assertRaises(ProviderUnavailable):
                self.gateway.test_generation("unknown", "openai", "gpt-test")
            with self.assertRaises(ProviderUnavailable):
                self.gateway.test_generation("chat", "openai", "invalid model id")
        provider_factory.assert_not_called()


    def _patch_activation_provider(self, provider):
        return (
            patch.object(self.gateway, "_provider_config", return_value={
                "configured": True, "api_key": "test-only",
                "base_url": "https://api.openai.com/v1", "model": "gpt-test",
                "display_name": "OpenAI",
            }),
            patch.object(self.gateway, "_provider", return_value=provider),
        )

    def test_activation_runs_real_synthetic_inference_then_activates_chat_and_default_only(self):
        config_patch, provider_patch = self._patch_activation_provider(self.fake_provider)
        with config_patch, provider_patch:
            result = self.gateway.activate_provider("openai", "gpt-test", False, "user:test")

        self.assertTrue(result["ok"])
        self.assertTrue(result["test"]["ok"])
        self.assertEqual(result["test"]["text"], "FARMW_MODEL_TEST_OK")
        self.assertEqual(self.gateway.route_for("default")["provider_id"], "openai")
        self.assertEqual(self.gateway.route_for("chat")["provider_id"], "openai")
        self.assertFalse(self.gateway.agent_models_enabled())
        self.assertFalse(result["runtime"]["effective_agent_models_enabled"])
        self.assertTrue(self.gateway.status("chat")["inference_activated"])
        self.assertTrue(self.gateway.status("default")["inference_activated"])
        with self.db.connection() as conn:
            scopes = {row[0] for row in conn.execute("SELECT scope FROM model_gateway_routes").fetchall()}
        self.assertEqual(scopes, {"default", "chat"})

    def test_activation_can_explicitly_enable_multi_agent_route_after_inference(self):
        config_patch, provider_patch = self._patch_activation_provider(self.fake_provider)
        with config_patch, provider_patch:
            result = self.gateway.activate_provider("openai", "gpt-test", True, "user:test")

        self.assertEqual(self.gateway.route_for("agents")["provider_id"], "openai")
        self.assertTrue(self.gateway.agent_models_enabled())
        self.assertTrue(result["runtime"]["effective_agent_models_enabled"])
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT setting_value FROM model_runtime_settings WHERE setting_key='agent_models_enabled'"
            ).fetchone()
        self.assertEqual(row["setting_value"], "1")

    def test_activation_failure_does_not_change_existing_routes_or_enable_agents(self):
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO model_gateway_routes(scope,provider_id,model_id,updated_by,updated_at) VALUES(?,?,?,?,?)",
                ("default", "mock", "farmweave-deterministic-mock", "system", "2026-01-01T00:00:00Z"),
            )
            conn.execute(
                "INSERT INTO model_gateway_routes(scope,provider_id,model_id,updated_by,updated_at) VALUES(?,?,?,?,?)",
                ("chat", "mock", "farmweave-deterministic-mock", "system", "2026-01-01T00:00:00Z"),
            )
        config_patch, provider_patch = self._patch_activation_provider(_EmptySyntheticProvider())
        with config_patch, provider_patch:
            with self.assertRaises(ProviderUnavailable):
                self.gateway.activate_provider("openai", "gpt-test", True, "user:test")

        self.assertEqual(self.gateway.route_for("default")["provider_id"], "mock")
        self.assertEqual(self.gateway.route_for("chat")["provider_id"], "mock")
        self.assertFalse(self.gateway.agent_models_enabled())
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM model_runtime_settings WHERE setting_key='agent_models_enabled'"
            ).fetchone()
            call = conn.execute(
                "SELECT status FROM model_gateway_calls WHERE operation='generation_test' ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        self.assertEqual(row["n"], 0)
        self.assertEqual(call["status"], "FAILED")

    def test_manual_remote_chat_route_cannot_bypass_inference_activation(self):
        config_patch, provider_patch = self._patch_activation_provider(self.fake_provider)
        with config_patch, provider_patch:
            self.gateway.select_route("chat", "openai", "gpt-test", "user:test")
            self.assertFalse(self.gateway.status("chat")["inference_activated"])
            with self.assertRaisesRegex(ProviderUnavailable, "has not passed a live inference activation test"):
                self.gateway.chat([{"role": "user", "content": "do not send before activation"}])

            self.gateway.activate_provider("openai", "gpt-test", False, "user:test")
            result = self.gateway.chat([{"role": "user", "content": "now use the verified route"}])

        self.assertEqual(result.text, "FARMW_MODEL_TEST_OK")
        self.assertTrue(self.gateway.status("chat")["inference_activated"])

    def test_saving_new_provider_credentials_invalidates_previous_inference_proof(self):
        config_patch, provider_patch = self._patch_activation_provider(self.fake_provider)
        with config_patch, provider_patch:
            self.gateway.activate_provider("openai", "gpt-test", False, "user:test")
            self.assertTrue(self.gateway.status("chat")["inference_activated"])
            with patch.object(self.gateway.credential_vault, "set", return_value={"ok": True}):
                self.gateway.save_provider_credentials("openai", "rotated-test-only", "https://api.openai.com/v1")

        status = self.gateway.status("chat")
        self.assertFalse(status["inference_activated"])
        self.assertIsNone(status["inference_activation_at"])
        self.assertEqual(status["provider"], "openai")

    def test_changing_default_or_chat_route_invalidates_previous_activation_marker(self):
        config_patch, provider_patch = self._patch_activation_provider(self.fake_provider)
        with config_patch, provider_patch:
            self.gateway.activate_provider("openai", "gpt-test", False, "user:test")
            self.assertTrue(self.gateway.status("chat")["inference_activated"])
            self.gateway.select_route("chat", "mock", "farmweave-deterministic-mock", "user:test")
            self.assertFalse(self.gateway.status("chat")["inference_activated"])
            self.gateway.select_route("default", "mock", "farmweave-deterministic-mock", "user:test")
            self.assertFalse(self.gateway.status("default")["inference_activated"])

    def test_activation_requires_database_for_persistent_routes(self):
        gateway = ModelGateway(db=None)
        with self.assertRaisesRegex(ProviderUnavailable, "requires the application database"):
            gateway.activate_provider("openai", "gpt-test", False, "user:test")

    def test_generation_test_requires_server_credentials(self):
        with patch("app.gateways.model.gateway.provider_config", return_value={"configured": False}):
            with self.assertRaises(ProviderUnavailable):
                self.gateway.test_generation("chat", "openai", "gpt-test")


if __name__ == "__main__":
    unittest.main()
