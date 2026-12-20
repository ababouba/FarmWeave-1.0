import json
import unittest
from unittest.mock import patch

from app.gateways.model.providers import AnthropicProvider, GeminiProvider, OllamaProvider, OpenAICompatibleProvider, OpenAIResponsesProvider, ProviderUnavailable


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit=-1):
        return self.payload if limit < 0 else self.payload[:limit]


class ChatProviderPayloadTests(unittest.TestCase):
    def test_openai_chat_sends_images_as_data_urls_only_with_user_message(self):
        response = FakeResponse(json.dumps({"choices": [{"message": {"content": "Image reviewed."}}]}).encode())
        provider = OpenAICompatibleProvider("https://model.example/v1", "secret", "vision-model")
        messages = [
            {"role": "system", "content": "Bounded system prompt"},
            {"role": "user", "content": "Inspect this plant."},
        ]
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat(messages, images=[{"mime_type": "image/png", "data": "cG5n"}])
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        user_content = body["messages"][-1]["content"]
        self.assertEqual(result.text, "Image reviewed.")
        self.assertEqual(user_content[0], {"type": "text", "text": "Inspect this plant."})
        self.assertEqual(user_content[1]["type"], "image_url")
        self.assertEqual(user_content[1]["image_url"]["url"], "data:image/png;base64,cG5n")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")

    def test_openai_chat_ignores_unsupported_image_mime_types(self):
        response = FakeResponse(json.dumps({"choices": [{"message": {"content": "Received."}}]}).encode())
        provider = OpenAICompatibleProvider("https://model.example/v1", "secret", "vision-model")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            provider.chat([{"role": "user", "content": "Look"}], images=[{"mime_type": "image/svg+xml", "data": "PHN2Zz4="}])
        body = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(body["messages"][-1]["content"], [{"type": "text", "text": "Look"}])


    def test_openrouter_nemotron_enables_reasoning_headers_and_preserves_metadata(self):
        details = [{"type": "reasoning.text", "text": "opaque-provider-token"}]
        response = FakeResponse(json.dumps({
            "id": "or-chat-1",
            "choices": [{"message": {"content": "The answer is 3.", "reasoning_details": details}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
        }).encode())
        provider = OpenAICompatibleProvider(
            "https://openrouter.ai/api/v1", "or-secret", "nvidia/nemotron-3-ultra-550b-a55b:free",
            provider_id="openrouter", display_name="OpenRouter",
        )
        with patch.dict("os.environ", {
            "OPENROUTER_HTTP_REFERER": "https://farmweave.example",
            "OPENROUTER_X_TITLE": "FarmWeave Test",
        }), patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat([{"role": "user", "content": "How many r's in strawberry?"}])
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["reasoning"], {"enabled": True})
        self.assertEqual(request.get_header("Http-referer"), "https://farmweave.example")
        self.assertEqual(request.get_header("X-title"), "FarmWeave Test")
        self.assertEqual(result.text, "The answer is 3.")
        self.assertEqual(result.reasoning_details, details)

        follow_response = FakeResponse(json.dumps({
            "choices": [{"message": {"content": "Confirmed."}}],
        }).encode())
        with patch("urllib.request.urlopen", return_value=follow_response) as mocked_follow:
            provider.chat([
                {"role": "assistant", "content": "The answer is 3.", "reasoning_details": details},
                {"role": "user", "content": "Are you sure?"},
            ])
        follow_body = json.loads(mocked_follow.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(follow_body["messages"][0]["reasoning_details"], details)
        self.assertEqual(follow_body["reasoning"], {"enabled": True})

    def test_openrouter_nemotron_structured_requests_prompt_json_without_response_format(self):
        response = FakeResponse(json.dumps({
            "choices": [{"message": {"content": '{"ok":true}'}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 4, "total_tokens": 24},
        }).encode())
        provider = OpenAICompatibleProvider(
            "https://openrouter.ai/api/v1", "or-secret", "nvidia/nemotron-3-ultra-550b-a55b:free",
            provider_id="openrouter", display_name="OpenRouter",
        )
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.complete_json("Return a structured decision.", {"zone": "A"}, max_tokens=200)
        body = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertNotIn("response_format", body)
        self.assertEqual(body["reasoning"], {"enabled": True})
        self.assertIn("Return valid JSON only", body["messages"][0]["content"])
        self.assertEqual(result.text, '{"ok":true}')

    def test_openai_audio_transcription_uses_configured_model_and_multipart(self):
        response = FakeResponse(json.dumps({"text": "The soil is dry."}).encode())
        provider = OpenAICompatibleProvider(
            "https://model.example/v1", "secret", "chat-model", transcription_model="gpt-4o-mini-transcribe"
        )
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.transcribe_audio(b"fake-audio-bytes", "voice.webm", "audio/webm")
        request = mocked.call_args.args[0]
        body = request.data
        self.assertEqual(result.text, "The soil is dry.")
        self.assertEqual(result.model, "gpt-4o-mini-transcribe")
        self.assertIn(b"name=\"model\"", body)
        self.assertIn(b"gpt-4o-mini-transcribe", body)
        self.assertIn(b"filename=\"voice.webm\"", body)
        self.assertIn(b"fake-audio-bytes", body)
        self.assertTrue(request.get_header("Content-type").startswith("multipart/form-data; boundary="))

    def test_openai_responses_api_uses_native_endpoint_and_multimodal_input(self):
        response = FakeResponse(json.dumps({
            "id": "resp-test-1",
            "output_text": "The plant shows no obvious leaf damage.",
            "usage": {"input_tokens": 34, "output_tokens": 12, "total_tokens": 46},
        }).encode())
        provider = OpenAIResponsesProvider("https://api.openai.com/v1", "secret", "vision-model")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat(
                [{"role": "system", "content": "Be cautious."}, {"role": "user", "content": "Inspect the leaf."}],
                images=[{"mime_type": "image/jpeg", "data": "anBlZw=="}],
            )
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertTrue(request.full_url.endswith("/v1/responses"))
        self.assertEqual(result.text, "The plant shows no obvious leaf damage.")
        self.assertEqual(result.usage["total_tokens"], 46)
        user_content = body["input"][-1]["content"]
        self.assertEqual(user_content[0]["type"], "input_text")
        self.assertEqual(user_content[1]["type"], "input_image")
        self.assertTrue(user_content[1]["image_url"].startswith("data:image/jpeg;base64,"))

    def test_responses_adapter_can_represent_qwen_and_groq_provider_identity(self):
        payload = {"id": "resp-compat-1", "output_text": "FARMW_MODEL_TEST_OK", "usage": {"input_tokens": 3, "output_tokens": 4}}
        for provider_id, display_name, transcription in (
            ("qwen", "Qwen Responses-compatible API", False),
            ("groq", "Groq Responses API (Beta)", True),
        ):
            with self.subTest(provider=provider_id):
                response = FakeResponse(json.dumps(payload).encode())
                provider = OpenAIResponsesProvider(
                    "https://gateway.example/v1", "secret", "model-test", provider_id=provider_id,
                    display_name=display_name, supports_transcription=transcription,
                )
                with patch("urllib.request.urlopen", return_value=response) as mocked:
                    result = provider.chat([{"role": "user", "content": "Test."}])
                self.assertEqual(result.provider, provider_id)
                self.assertEqual(result.text, "FARMW_MODEL_TEST_OK")
                self.assertTrue(mocked.call_args.args[0].full_url.endswith("/v1/responses"))
                self.assertEqual(provider.supports_transcription, transcription)

    def test_openai_responses_structured_output_uses_json_format(self):
        response = FakeResponse(json.dumps({"output_text": "{\"checked\":true}", "usage": {"input_tokens": 10, "output_tokens": 4}}).encode())
        provider = OpenAIResponsesProvider("https://api.openai.com/v1", "secret", "reasoning-model")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.complete_json("Return a JSON decision.", {"observation": {"value": 0.2}}, max_tokens=200)
        body = json.loads(mocked.call_args.args[0].data.decode())
        self.assertEqual(body["text"]["format"], {"type": "json_object"})
        self.assertEqual(result.text, "{\"checked\":true}")

    def test_anthropic_messages_uses_native_auth_and_image_block(self):
        response = FakeResponse(json.dumps({"id": "msg-1", "content": [{"type": "text", "text": "Image reviewed."}], "usage": {"input_tokens": 15, "output_tokens": 8}}).encode())
        provider = AnthropicProvider("https://api.anthropic.com", "claude-secret", "claude-vision")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat([{"role": "system", "content": "Be cautious."}, {"role": "user", "content": "Inspect this."}], images=[{"mime_type": "image/png", "data": "cG5n"}])
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertTrue(request.full_url.endswith("/v1/messages"))
        self.assertEqual(request.get_header("X-api-key"), "claude-secret")
        self.assertEqual(body["messages"][0]["content"][1]["type"], "image")
        self.assertEqual(result.usage["input_tokens"], 15)

    def test_gemini_generate_content_uses_native_key_and_inline_image(self):
        response = FakeResponse(json.dumps({"responseId": "gem-1", "candidates": [{"content": {"parts": [{"text": "Image reviewed."}]}}], "usageMetadata": {"promptTokenCount": 19, "candidatesTokenCount": 6, "totalTokenCount": 25}}).encode())
        provider = GeminiProvider("https://generativelanguage.googleapis.com/v1beta", "gem-secret", "gemini-vision")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat([{"role": "user", "content": "Inspect this."}], images=[{"mime_type": "image/jpeg", "data": "anBlZw=="}])
        request = mocked.call_args.args[0]
        body = json.loads(request.data.decode())
        self.assertTrue(request.full_url.endswith("/models/gemini-vision:generateContent"))
        self.assertEqual(request.get_header("X-goog-api-key"), "gem-secret")
        self.assertEqual(body["contents"][0]["parts"][1]["inline_data"]["data"], "anBlZw==")
        self.assertEqual(result.usage["total_tokens"], 25)

    def test_ollama_chat_sends_image_payload_in_native_format(self):
        response = FakeResponse(json.dumps({"message": {"content": "Local vision response."}}).encode())
        provider = OllamaProvider("http://127.0.0.1:11434", "llava:latest")
        with patch("urllib.request.urlopen", return_value=response) as mocked:
            result = provider.chat(
                [{"role": "user", "content": "Describe this image."}],
                images=[{"mime_type": "image/jpeg", "data": "anBlZw=="}],
            )
        body = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(result.provider, "ollama")
        self.assertEqual(body["messages"][-1]["images"], ["anBlZw=="])

    def test_ollama_audio_transcription_is_explicitly_unsupported(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "local-model")
        with self.assertRaises(ProviderUnavailable):
            provider.transcribe_audio(b"audio", "voice.wav", "audio/wav")


if __name__ == "__main__":
    unittest.main()
