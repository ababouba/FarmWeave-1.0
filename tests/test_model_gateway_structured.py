import json
import unittest
from unittest.mock import patch

from app.gateways.model.providers import (
    MockProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderUnavailable,
)


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit=-1):
        return self.payload if limit < 0 else self.payload[:limit]


class StructuredModelProviderTests(unittest.TestCase):
    def test_mock_provider_never_fabricates_model_specialist_output(self):
        with self.assertRaises(ProviderUnavailable):
            MockProvider().complete_json("system", {"observation": {}})

    def test_openai_compatible_uses_json_mode_bounded_tokens_and_server_auth(self):
        response = FakeResponse(json.dumps({"choices": [{"message": {"content": "{\\\"ok\\\":true}"}}]}).encode())
        provider = OpenAICompatibleProvider("https://model.example/v1", "secret-token", "model-x", timeout=3.5)
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.complete_json("bounded system", {"observation": {"value": 0.2}}, max_tokens=9000)
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertEqual(result.provider, "openai")
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["max_tokens"], 1200)
        self.assertEqual(request.get_header("Authorization"), "Bearer secret-token")
        self.assertEqual(mocked.call_args.kwargs["timeout"], 3.5)

    def test_openai_compatible_requires_server_key(self):
        provider = OpenAICompatibleProvider("https://model.example/v1", "", "model-x")
        with self.assertRaises(ProviderUnavailable):
            provider.complete_json("system", {"observation": {}})

    def test_ollama_uses_native_json_mode(self):
        response = FakeResponse(json.dumps({"message": {"content": "{\\\"ok\\\":true}"}}).encode())
        provider = OllamaProvider("http://127.0.0.1:11434", "local-model", timeout=2)
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.complete_json("bounded system", {"field": "A"}, max_tokens=250)
        body = json.loads(mocked.call_args.args[0].data.decode())
        self.assertEqual(result.provider, "ollama")
        self.assertEqual(body["format"], "json")
        self.assertEqual(body["options"]["num_predict"], 250)
        self.assertEqual(mocked.call_args.kwargs["timeout"], 2)

    def test_structured_provider_rejects_non_finite_json_input(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "local-model")
        with self.assertRaises(ValueError):
            provider.complete_json("system", {"value": float("nan")})

    def test_structured_provider_rejects_oversized_response(self):
        response = FakeResponse(b" " * (1_000_001))
        provider = OllamaProvider("http://127.0.0.1:11434", "local-model")
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(ProviderUnavailable):
                provider.complete_json("system", {"field": "A"})


if __name__ == "__main__":
    unittest.main()
