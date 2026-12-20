import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from app.gateways.model.probe import probe_ollama, probe_openai_compatible, validate_provider_base_url
from app.gateways.model.providers import ProviderUnavailable


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in {"/v1/models", "/models"}:
            body = json.dumps({"data": [{"id": "test-model"}, {"id": "other-model"}]}).encode()
            self.send_response(200)
        elif self.path == "/api/tags":
            body = json.dumps({"models": [{"name": "llama3.2:latest"}, {"name": "mistral:7b"}]}).encode()
            self.send_response(200)
        elif self.path == "/redirect":
            body = b"{}"
            self.send_response(302)
            self.send_header("Location", "http://example.com/steal")
        else:
            body = b"{}"
            self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class ModelProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_openai_compatible_probe_checks_model_list_without_prompt(self):
        result = probe_openai_compatible(self.base, "secret-test-key", "test-model", 2)
        self.assertTrue(result["reachable"])
        self.assertTrue(result["model_available"])
        self.assertEqual(result["status"], "REACHABLE")
        self.assertNotIn("secret-test-key", json.dumps(result))

    def test_openai_compatible_probe_marks_unlisted_model_without_calling_it_unavailable(self):
        result = probe_openai_compatible(self.base, "secret-test-key", "missing-model", 2)
        self.assertTrue(result["reachable"])
        self.assertFalse(result["model_available"])
        self.assertEqual(result["status"], "MODEL_NOT_LISTED")

    def test_openai_probe_requires_server_side_api_key(self):
        result = probe_openai_compatible(self.base, "", "test-model", 2)
        self.assertFalse(result["reachable"])
        self.assertEqual(result["error_code"], "api_key_missing")

    def test_ollama_probe_checks_installed_model_tag(self):
        base = self.base.rsplit("/v1", 1)[0]
        result = probe_ollama(base, "llama3.2", 2)
        self.assertTrue(result["reachable"])
        self.assertTrue(result["model_available"])


    def test_native_anthropic_and_gemini_model_discovery_use_their_own_auth_headers(self):
        from app.gateways.model.probe import discover_provider_models
        with patch("app.gateways.model.probe._get_json", return_value=(200, {"data": [{"id": "claude-test"}]})) as mocked:
            result = discover_provider_models("anthropic", {"base_url": "https://api.anthropic.com", "api_key": "anth-secret"}, 2)
        args = mocked.call_args.args
        self.assertTrue(args[0].endswith("/v1/models?limit=100"))
        self.assertEqual(args[1]["x-api-key"], "anth-secret")
        self.assertEqual(result["models"][0]["id"], "claude-test")

        with patch("app.gateways.model.probe._get_json", return_value=(200, {"models": [{"name": "models/gemini-test", "displayName": "Gemini Test", "supportedGenerationMethods": ["generateContent"]}]})) as mocked:
            result = discover_provider_models("gemini", {"base_url": "https://generativelanguage.googleapis.com/v1beta", "api_key": "gem-secret"}, 2)
        args = mocked.call_args.args
        self.assertTrue(args[0].endswith("/models?pageSize=100"))
        self.assertEqual(args[1]["x-goog-api-key"], "gem-secret")
        self.assertEqual(result["models"][0]["id"], "gemini-test")
        self.assertIn("generateContent", result["models"][0]["supported_methods"])

    def test_openai_compatible_discovery_normalizes_modalities_and_pricing(self):
        from app.gateways.model.probe import discover_provider_models
        payload = {"data": [{
            "id": "provider/vision-model", "context_length": 128000,
            "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            "pricing": {"prompt": "0.000001", "completion": "0.000002"},
        }]}
        with patch("app.gateways.model.probe._get_json", return_value=(200, payload)) as mocked:
            result = discover_provider_models("openrouter", {"base_url": "https://openrouter.ai/api/v1", "api_key": "or-secret"}, 2)
        self.assertTrue(mocked.call_args.args[0].endswith("/models"))
        self.assertEqual(mocked.call_args.args[1]["Authorization"], "Bearer or-secret")
        model = result["models"][0]
        self.assertEqual(model["context_length"], 128000)
        self.assertEqual(model["input_modalities"], ["text", "image"])
        self.assertEqual(model["pricing"]["prompt"], "0.000001")

    def test_openrouter_discovery_normalizes_a_full_chat_completions_url_before_adding_models_path(self):
        from app.gateways.model.probe import discover_provider_models
        with patch("app.gateways.model.probe._get_json", return_value=(200, {"data": [{"id": "nvidia/test-free"}]})) as mocked:
            result = discover_provider_models(
                "openrouter",
                {"base_url": "https://openrouter.ai/api/v1/chat/completions", "api_key": "or-test-token"},
                2,
            )
        self.assertEqual(mocked.call_args.args[0], "https://openrouter.ai/api/v1/models")
        self.assertEqual(result["models"][0]["id"], "nvidia/test-free")

    def test_huggingface_deepinfra_and_nebius_share_openai_metadata_discovery(self):
        from app.gateways.model.probe import discover_provider_models
        for provider_id, base in (
            ("huggingface", "https://router.huggingface.co/v1"),
            ("deepinfra", "https://api.deepinfra.com/v1/openai"),
            ("nebius", "https://api.studio.nebius.com/v1"),
        ):
            with self.subTest(provider=provider_id), patch("app.gateways.model.probe._get_json", return_value=(200, {"data": [{"id": "model-1"}]})) as mocked:
                result = discover_provider_models(provider_id, {"base_url": base, "api_key": "token"}, 2)
            self.assertEqual(result["models"][0]["id"], "model-1")
            self.assertEqual(mocked.call_args.args[1]["Authorization"], "Bearer token")

    def test_remote_plain_http_is_rejected(self):
        with self.assertRaises(ProviderUnavailable):
            validate_provider_base_url("http://models.example.org/v1")

    def test_openrouter_base_url_normalization_does_not_strip_forbidden_query_or_fragment(self):
        from app.gateways.model.probe import discover_provider_models
        for bad_url in (
            "https://openrouter.ai/api/v1/chat/completions?token=secret",
            "https://openrouter.ai/api/v1/chat/completions#fragment",
        ):
            with self.subTest(url=bad_url), self.assertRaises(ProviderUnavailable):
                discover_provider_models("openrouter", {"base_url": bad_url, "api_key": "or-secret"}, 2)

    def test_provider_url_with_embedded_credentials_is_rejected(self):
        with self.assertRaises(ProviderUnavailable):
            validate_provider_base_url("https://user:pass@models.example.org/v1")

    def test_redirect_is_not_followed(self):
        from app.gateways.model.probe import _get_json
        with self.assertRaises(ProviderUnavailable):
            _get_json(self.base.rsplit("/v1", 1)[0] + "/redirect", {}, 2)

    def test_providers_without_model_enumeration_are_not_misreported_as_unreachable(self):
        from app.gateways.model.probe import discover_provider_models, probe_provider
        for provider_id, base in (("perplexity", "https://api.perplexity.ai"), ("xai", "https://api.x.ai/v1")):
            with self.subTest(provider=provider_id):
                with self.assertRaisesRegex(ProviderUnavailable, "does not expose model enumeration"):
                    discover_provider_models(provider_id, {"base_url": base, "api_key": "provider-test-key", "model": "documented-model"}, 2)
                result = probe_provider(provider_id, {"base_url": base, "api_key": "provider-test-key", "model": "documented-model"}, 2)
                self.assertIsNone(result["reachable"])
                self.assertEqual(result["status"], "MODEL_LISTING_UNSUPPORTED")
                self.assertTrue(result["configured"])
                self.assertIsNone(result["model_available"])

    def test_mistral_model_list_uses_native_catalog_surface_not_chat_compatibility_path(self):
        from app.gateways.model.probe import discover_provider_models
        with patch("app.gateways.model.probe._get_json", return_value=(200, {"data": [{"id": "mistral-small-latest"}]})) as mocked:
            result = discover_provider_models("mistral", {"base_url": "https://api.mistral.ai/openai/v1", "api_key": "mistral-test-key"}, 2)
        self.assertEqual(mocked.call_args.args[0], "https://api.mistral.ai/v1/models")
        self.assertEqual(mocked.call_args.args[1]["Authorization"], "Bearer mistral-test-key")
        self.assertEqual(result["models"][0]["id"], "mistral-small-latest")


if __name__ == "__main__":
    unittest.main()
