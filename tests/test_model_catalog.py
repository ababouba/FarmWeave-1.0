import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import settings
from app.gateways.model.catalog import PROVIDER_SPECS, normalize_provider_base_url, provider_config, public_catalog
from app.gateways.model.gateway import ModelGateway
from app.gateways.model.providers import (
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIResponsesProvider,
    ProviderResult,
)
from app.repositories.database import Database


class ModelCatalogTests(unittest.TestCase):
    def test_curated_catalog_contains_requested_and_additional_providers(self):
        ids = {item.provider_id for item in PROVIDER_SPECS}
        expected = {
            "openai", "anthropic", "gemini", "deepseek", "qwen", "groq", "openrouter",
            "mistral", "together", "fireworks", "cerebras", "xai", "sambanova",
            "nvidia_nim", "perplexity", "novita", "deepinfra", "huggingface", "nebius",
            "custom", "ollama", "mock",
        }
        self.assertEqual(ids, expected)
        self.assertEqual(len(PROVIDER_SPECS), 22)


    def test_openai_compatible_provider_base_urls_match_adapter_paths(self):
        configs = {spec.provider_id: spec.default_base_url for spec in PROVIDER_SPECS}
        self.assertEqual(configs["mistral"], "https://api.mistral.ai/openai/v1")
        self.assertEqual(configs["novita"], "https://api.novita.ai/openai/v1")
        self.assertEqual(configs["openrouter"], "https://openrouter.ai/api/v1")

    def test_openrouter_full_endpoint_urls_are_normalized_to_the_api_root(self):
        self.assertEqual(
            normalize_provider_base_url("openrouter", "https://openrouter.ai/api/v1/chat/completions"),
            "https://openrouter.ai/api/v1",
        )
        self.assertEqual(
            normalize_provider_base_url("openrouter", "https://openrouter.ai/api/v1/models/"),
            "https://openrouter.ai/api/v1",
        )
        self.assertEqual(
            normalize_provider_base_url("openrouter", "https://openrouter.ai/api/v1"),
            "https://openrouter.ai/api/v1",
        )

    def test_existing_openrouter_vault_endpoint_override_is_normalized_on_read(self):
        config = provider_config("openrouter", credential_override={
            "api_key": "or-test-key",
            "base_url": "https://openrouter.ai/api/v1/chat/completions",
        })
        self.assertEqual(config["base_url"], "https://openrouter.ai/api/v1")

    def test_every_provider_config_can_be_resolved_without_missing_settings(self):
        for spec in PROVIDER_SPECS:
            with self.subTest(provider=spec.provider_id):
                config = provider_config(spec.provider_id)
                self.assertEqual(config["provider_id"], spec.provider_id)
                self.assertIn("configured", config)
                self.assertIn("base_url", config)

    def test_huggingface_accepts_hf_token_alias(self):
        with patch.object(settings, "HF_INFERENCE_API_KEY", "hf-test-token"):
            config = provider_config("huggingface")
        self.assertTrue(config["configured"])
        self.assertEqual(config["api_key"], "hf-test-token")

    def test_public_catalog_never_exposes_provider_secrets(self):
        secret = "sk-super-secret-value"
        with patch.object(settings, "OPENAI_API_KEY", secret), patch.object(settings, "OPENAI_MODEL", "model-x"):
            payload = public_catalog({"chat": {"provider_id": "openai", "model_id": "model-x"}})
        serialised = json.dumps(payload)
        self.assertNotIn(secret, serialised)
        openai = next(item for item in payload["providers"] if item["id"] == "openai")
        self.assertTrue(openai["api_key_present"])
        self.assertTrue(openai["secret_is_server_side"])

    def test_provider_factory_selects_native_and_compatible_adapters(self):
        gateway = ModelGateway()

        def fake_config(provider_id, model_override=None, credential_override=None):
            spec = next(item for item in PROVIDER_SPECS if item.provider_id == provider_id)
            return {
                "provider_id": provider_id,
                "display_name": spec.display_name,
                "protocol": spec.protocol,
                "base_url": spec.default_base_url or "https://custom.example/v1",
                "api_key": "test-key" if provider_id not in {"mock", "ollama"} else "",
                "model": model_override or "model-test",
                "configured": True,
            }

        with patch("app.gateways.model.gateway.provider_config", side_effect=fake_config):
            self.assertIsInstance(gateway._provider("openai", "gpt-test"), OpenAIResponsesProvider)
            with patch.object(settings, "OPENAI_API_MODE", "chat_completions"):
                self.assertIsInstance(gateway._provider("openai", "gpt-test"), OpenAICompatibleProvider)
            with patch.object(settings, "QWEN_API_MODE", "responses"):
                qwen = gateway._provider("qwen", "qwen-test")
                self.assertIsInstance(qwen, OpenAIResponsesProvider)
                self.assertEqual(qwen.provider_id, "qwen")
                self.assertFalse(qwen.supports_transcription)
            with patch.object(settings, "QWEN_API_MODE", "chat_completions"):
                self.assertIsInstance(gateway._provider("qwen", "qwen-test"), OpenAICompatibleProvider)
            with patch.object(settings, "GROQ_API_MODE", "responses"):
                groq = gateway._provider("groq", "groq-test")
                self.assertIsInstance(groq, OpenAIResponsesProvider)
                self.assertEqual(groq.provider_id, "groq")
                self.assertTrue(groq.supports_transcription)
            with patch.object(settings, "GROQ_API_MODE", "chat_completions"):
                self.assertIsInstance(gateway._provider("groq", "groq-test"), OpenAICompatibleProvider)
            self.assertIsInstance(gateway._provider("anthropic", "claude-test"), AnthropicProvider)
            self.assertIsInstance(gateway._provider("gemini", "gemini-test"), GeminiProvider)
            self.assertIsInstance(gateway._provider("ollama", "llama-test"), OllamaProvider)
            for spec in PROVIDER_SPECS:
                if spec.provider_id not in {"mock", "openai", "anthropic", "gemini", "ollama"}:
                    with self.subTest(provider=spec.provider_id):
                        self.assertIsInstance(gateway._provider(spec.provider_id, "model-test"), OpenAICompatibleProvider)

    def test_routes_are_persisted_per_scope_and_audited(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db = Database(Path(temp_dir) / "farmweave.sqlite3")
            db.migrate()
            gateway = ModelGateway(db)
            selected = gateway.select_route("chat", "mock", "farmweave-deterministic-mock", "admin-1")
            self.assertEqual(selected["provider_id"], "mock")
            self.assertEqual(gateway.route_for("chat")["model_id"], "farmweave-deterministic-mock")
            with db.connection() as conn:
                route = conn.execute("SELECT * FROM model_gateway_routes WHERE scope='chat'").fetchone()
                audit = conn.execute("SELECT action FROM audit_events WHERE action='MODEL_ROUTE_UPDATED'").fetchone()
            self.assertIsNotNone(route)
            self.assertIsNotNone(audit)

    def test_agent_model_routes_override_shared_route_and_reset_to_inherited(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db = Database(Path(temp_dir) / "farmweave.sqlite3")
            db.migrate()
            gateway = ModelGateway(db)
            with patch.object(gateway, "_provider_config", return_value={"configured": True, "model": "gpt-test"}):
                inherited = gateway.agent_route_for("crop_specialist")
                self.assertTrue(inherited["inherited_from_agents_route"])
                selected = gateway.select_agent_route("crop_specialist", "openai", "gpt-test", "admin-1")
                self.assertFalse(selected["inherited_from_agents_route"])
                self.assertEqual(selected["provider_id"], "openai")
                self.assertEqual(selected["model_id"], "gpt-test")

                captured = {}
                class RoutedProvider:
                    def chat(self, messages, images=None):
                        return ProviderResult("role-specific response", "openai", "gpt-test", usage={"total_tokens": 3})
                    def complete_json(self, system_prompt, payload, max_tokens=500):
                        return ProviderResult('{"ok":true}', "openai", "gpt-test", usage={"total_tokens": 4})
                def provider_factory(provider_id, model_id=None):
                    captured["provider_id"] = provider_id
                    captured["model_id"] = model_id
                    return RoutedProvider()
                with patch.object(gateway, "_provider", side_effect=provider_factory):
                    chat_result = gateway.chat_for_agent("crop_specialist", [{"role": "user", "content": "inspect"}])
                    json_result = gateway.complete_json_for_agent("crop_specialist", "return json", {"question": "test"})
                self.assertEqual(chat_result.text, "role-specific response")
                self.assertEqual(json_result.text, '{"ok":true}')
                self.assertEqual(captured, {"provider_id": "openai", "model_id": "gpt-test"})
                with db.connection() as conn:
                    scopes = {row[0] for row in conn.execute("SELECT DISTINCT scope FROM model_gateway_calls").fetchall()}
                self.assertIn("agent:crop_specialist", scopes)

                other = gateway.agent_route_for("safety_reviewer")
                self.assertTrue(other["inherited_from_agents_route"])
                reset = gateway.clear_agent_route("crop_specialist", "admin-1")
                self.assertTrue(reset["inherited_from_agents_route"])
                self.assertEqual(reset["role_key"], "crop_specialist")
            with db.connection() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM agent_model_routes").fetchone()[0], 0)
                actions = {row[0] for row in conn.execute("SELECT action FROM audit_events WHERE entity_type='agent_model_route'").fetchall()}
            self.assertIn("AGENT_MODEL_ROUTE_UPDATED", actions)
            self.assertIn("AGENT_MODEL_ROUTE_RESET", actions)

    def test_agent_model_route_rejects_unknown_role_and_invalid_model_id(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db = Database(Path(temp_dir) / "farmweave.sqlite3")
            db.migrate()
            gateway = ModelGateway(db)
            with patch.object(gateway, "_provider_config", return_value={"configured": True, "model": "gpt-test"}):
                with self.assertRaises(Exception):
                    gateway.select_agent_route("root_admin", "openai", "gpt-test", "admin-1")
                with self.assertRaises(Exception):
                    gateway.select_agent_route("crop_specialist", "openai", "invalid model id with spaces", "admin-1")
            with db.connection() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM agent_model_routes").fetchone()[0], 0)

    def test_usage_ledger_records_token_counts_without_api_secrets(self):
        from app.gateways.model.providers import ProviderResult
        with tempfile.TemporaryDirectory() as temp_dir:
            db = Database(Path(temp_dir) / "farmweave.sqlite3")
            db.migrate()
            gateway = ModelGateway(db)
            gateway._record_call(
                "chat", "chat", "openai", "gpt-test", "SUCCEEDED", 0.0,
                result=ProviderResult("ok", "openai", "gpt-test", usage={"input_tokens": 12, "output_tokens": 7, "total_tokens": 19, "cost_usd": 0.001}),
            )
            summary = gateway.usage_summary()
            self.assertEqual(summary["totals"]["requests"], 1)
            self.assertEqual(summary["totals"]["total_tokens"], 19)
            self.assertAlmostEqual(summary["totals"]["known_cost_usd"], 0.001)
            self.assertNotIn("api_key", json.dumps(summary))

    def test_provider_catalog_marks_model_listing_as_capability_not_assumption(self):
        specs = {item.provider_id: item for item in PROVIDER_SPECS}
        self.assertFalse(specs["perplexity"].supports_model_listing)
        self.assertFalse(specs["xai"].supports_model_listing)
        self.assertTrue(specs["mistral"].supports_model_listing)
        payload = public_catalog({})
        public = {item["id"]: item for item in payload["providers"]}
        self.assertFalse(public["perplexity"]["supports_model_listing"])
        self.assertFalse(public["xai"]["supports_model_listing"])


if __name__ == "__main__":
    unittest.main()
