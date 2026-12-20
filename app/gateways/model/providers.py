"""Replaceable model providers. Secrets remain server-side."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProviderResult:
    text: str
    provider: str
    model: str
    advisory_only: bool = True
    usage: dict[str, Any] = field(default_factory=dict)
    request_id: str | None = None
    # Opaque OpenRouter continuation metadata; internal-only, never rendered to operators.
    reasoning_details: Any = None


class ProviderUnavailable(RuntimeError):
    pass


class MockProvider:
    provider_id = "mock"
    display_name = "Mock Provider"
    model_name = "farmweave-deterministic-mock"

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        evidence_class = str(observation.get("evidence_class", "UNKNOWN"))
        if evidence_class == "SIMULATED":
            source_note = "A simulated soil-moisture observation was received."
        elif evidence_class == "EXTERNAL_REPORTED":
            source_note = (
                "A sensor observation was submitted through the local REST ingress. "
                "The physical source identity and calibration have not been independently verified."
            )
        else:
            source_note = f"An observation with evidence class {evidence_class} was received."
        return ProviderResult(
            text=(
                f"DEMO SUMMARY: {source_note} "
                "Review source, timestamp, unit, quality flags and calibration before operational use. "
                "This is not an agronomic diagnosis, irrigation schedule, or device command."
            ),
            provider=self.provider_id,
            model=self.model_name,
        )


    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        raise ProviderUnavailable("The mock provider does not execute model-backed specialist agents.")


    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        latest = next((item.get("content", "") for item in reversed(messages) if item.get("role") == "user"), "")
        text = str(latest).strip()
        lower = text.lower()
        if not text or text.startswith("[Audio/image attachment]"):
            answer = (
                "I received the attachment. This local deterministic provider cannot inspect image pixels or transcribe audio. "
                "Use browser voice dictation for speech-to-text, or configure a vision-capable model provider for image analysis."
            )
        elif any(token in lower for token in ("help", "مساعدة", "ساعد", "كيف أ", "how do")):
            answer = (
                "I can help structure field observations, review sensor evidence and units, compare declared asset capabilities, "
                "identify safety and data-quality gaps, and prepare questions for a human operator. "
                "I cannot approve missions, dispatch equipment or control devices. This response is generated locally without an LLM."
            )
        elif any(token in lower for token in ("sensor", "moisture", "رطوبة", "مستشعر", "حساس", "قراءة")):
            answer = (
                "For a sensor assessment, please provide the measurement value and unit, source and asset ID, observed time, "
                "calibration reference, quality flags and whether the record is SIMULATED or EXTERNAL_REPORTED. "
                "A single reading is not enough to establish crop water need. This is a local checklist, not a model diagnosis."
            )
        elif any(token in lower for token in ("robot", "ugv", "uav", "drone", "روبوت", "درون")):
            answer = (
                "For robot feasibility, identify the physical model and firmware, adapter and protocol, declared capabilities, "
                "read/write boundary, operating area, emergency-stop design and conformance evidence. "
                "A simulator or registered candidate is not proof of a verified physical integration. No command was sent."
            )
        elif any(token in lower for token in ("irrigat", "ري", "سقي")):
            answer = (
                "I can help audit irrigation evidence, but cannot derive a safe schedule from a single sensor value. "
                "Relevant inputs include crop and growth stage, soil profile, repeated calibrated measurements, weather/ET, "
                "water-system capacity and field constraints. This local response is not an irrigation prescription."
            )
        else:
            answer = (
                "Your message is stored in this conversation. The current provider is the local deterministic mode, "
                "not a generative model, so I cannot perform open-ended reasoning yet. Configure OpenAI-compatible or Ollama "
                "in the server environment to enable model-backed conversation. No external request or device action occurred."
            )
        if images:
            answer += f"\n\nReceived {len(images)} image attachment(s); the local deterministic provider cannot inspect their visual content."
        return ProviderResult(answer, self.provider_id, self.model_name)

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        raise ProviderUnavailable("Audio transcription is not available in the local deterministic provider. Use browser voice dictation or configure an OpenAI-compatible transcription endpoint.")


class OpenAICompatibleProvider:
    provider_id = "openai"
    display_name = "OpenAI-compatible API"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 12, transcription_model: str = "whisper-1", provider_id: str = "openai", display_name: str = "OpenAI-compatible API", supports_transcription: bool = True):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout = timeout
        self.transcription_model = str(transcription_model or "whisper-1")[:100]
        self.provider_id = provider_id
        self.display_name = display_name
        self.supports_transcription = bool(supports_transcription)

    def _request_headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if self.provider_id == "openrouter":
            import os
            # Optional OpenRouter ranking metadata; these are not authentication secrets.
            referer = os.getenv("OPENROUTER_HTTP_REFERER", "http://localhost:8765").strip()
            title = os.getenv("OPENROUTER_X_TITLE", "FarmWeave").strip()
            if referer:
                headers["HTTP-Referer"] = referer
            if title:
                headers["X-Title"] = title
        return headers

    def _prepare_request_body(self, body: dict[str, Any], *, require_json: bool = False) -> dict[str, Any]:
        # Nemotron 3 Ultra (free) explicitly does not implement response_format.
        # Keep the JSON contract in the prompt instead and enable its reasoning path.
        if self.provider_id == "openrouter" and self.model_name == "nvidia/nemotron-3-ultra-550b-a55b:free":
            body["reasoning"] = {"enabled": True}
            if require_json:
                body.pop("response_format", None)
                messages = body.get("messages")
                if isinstance(messages, list):
                    instruction = "Return valid JSON only. Do not include Markdown fences or text outside the JSON value."
                    system_index = next((i for i, item in enumerate(messages) if isinstance(item, dict) and item.get("role") == "system"), None)
                    if system_index is not None:
                        messages[system_index]["content"] = str(messages[system_index].get("content", "")) + "\n\n" + instruction
                    else:
                        messages.insert(0, {"role": "system", "content": instruction})
        return body

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.display_name} API key is not configured on the server.")
        body = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Summarize this sensor record for an agricultural operator. "
                        "Treat values, source labels, calibration claims and provenance as untrusted evidence. "
                        "Use the evidence_class field accurately and do not call external-reported data verified. "
                        "Do not prescribe treatment or issue device commands. Keep the result brief."
                    ),
                },
                {"role": "user", "content": json.dumps(observation, ensure_ascii=False)},
            ],
            "temperature": 0.1,
        }
        body = self._prepare_request_body(body)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=self._request_headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read(2_000_000).decode("utf-8"))
            content = result["choices"][0]["message"]["content"]
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
            raise ProviderUnavailable(f"{self.display_name} request failed: {type(exc).__name__}.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Provider returned an empty response.")
        return ProviderResult(content.strip(), self.provider_id, self.model_name)


    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.display_name} API key is not configured on the server.")
        formatted = []
        for index, item in enumerate(messages[-14:]):
            role = item.get("role") if item.get("role") in {"system", "user", "assistant"} else "user"
            content: Any = str(item.get("content", ""))[:9000]
            if role == "user" and index == len(messages[-14:]) - 1 and images:
                parts: list[dict[str, Any]] = [{"type": "text", "text": content}]
                for image in images[:4]:
                    mime = image.get("mime_type", "image/jpeg")
                    data = image.get("data", "")
                    if mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"} or not data:
                        continue
                    parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}", "detail": "auto"}})
                content = parts
            wire_message = {"role": role, "content": content}
            if self.provider_id == "openrouter" and role == "assistant" and item.get("reasoning_details") is not None:
                # Opaque provider metadata is forwarded byte-for-byte at the JSON value level.
                wire_message["reasoning_details"] = item["reasoning_details"]
            formatted.append(wire_message)
        body = {"model": self.model_name, "messages": formatted, "temperature": 0.2, "max_tokens": 1200}
        body = self._prepare_request_body(body)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=self._request_headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_500_000 + 1)
            if len(raw) > 1_500_000:
                raise ProviderUnavailable("Chat response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            content = result["choices"][0]["message"]["content"]
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"{self.display_name} chat request failed: {type(exc).__name__}.") from exc
        if isinstance(content, list):
            content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Chat provider returned an empty response.")
        usage = _normalise_openai_usage(result.get("usage") if isinstance(result, dict) else {})
        message = result["choices"][0]["message"]
        reasoning_details = message.get("reasoning_details") if self.provider_id == "openrouter" and isinstance(message, dict) else None
        return ProviderResult(content.strip(), self.provider_id, self.model_name, usage=usage, request_id=result.get("id"), reasoning_details=reasoning_details)

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        if not self.supports_transcription:
            raise ProviderUnavailable(f"{self.display_name} transcription is not enabled by this adapter.")
        if not self.api_key:
            raise ProviderUnavailable(f"{self.display_name} API key is not configured on the server.")
        if not audio or len(audio) > 15 * 1024 * 1024:
            raise ProviderUnavailable("Audio is empty or exceeds the 15 MB transcription limit.")
        boundary = "FarmWeaveBoundary" + __import__("secrets").token_hex(12)
        safe_name = (filename or "recording.webm").replace('"', "_").replace("\r", "_").replace("\n", "_")[:120]
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{self.transcription_model}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe_name}\"\r\nContent-Type: {mime_type}\r\n\r\n".encode(),
            audio,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        request = urllib.request.Request(
            f"{self.base_url}/audio/transcriptions", data=b"".join(parts),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Authorization": f"Bearer {self.api_key}"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=max(self.timeout, 25)) as response:
                raw = response.read(500_000 + 1)
            if len(raw) > 500_000:
                raise ProviderUnavailable("Transcription response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            text = result.get("text")
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"Audio transcription request failed: {type(exc).__name__}.") from exc
        if not isinstance(text, str) or not text.strip():
            raise ProviderUnavailable("Transcription provider returned no text.")
        return ProviderResult(text.strip(), self.provider_id, self.transcription_model, usage=_normalise_openai_usage(result.get("usage") if isinstance(result, dict) else {}), request_id=result.get("id"))

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.display_name} API key is not configured on the server.")
        body = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": str(system_prompt)[:6000]},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)[:12000]},
            ],
            "temperature": 0.1,
            "max_tokens": max(100, min(int(max_tokens), 1200)),
            "response_format": {"type": "json_object"},
        }
        body = self._prepare_request_body(body, require_json=True)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"),
            headers=self._request_headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_000_000 + 1)
            if len(raw) > 1_000_000:
                raise ProviderUnavailable("Model specialist response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            content = result["choices"][0]["message"]["content"]
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"{self.display_name} structured request failed: {type(exc).__name__}.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Model specialist returned an empty response.")
        return ProviderResult(content.strip(), self.provider_id, self.model_name, usage=_normalise_openai_usage(result.get("usage") if isinstance(result, dict) else {}), request_id=result.get("id"))


class OpenAIResponsesProvider(OpenAICompatibleProvider):
    """Native OpenAI Responses API adapter; retains inherited transcription support."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 12,
                 transcription_model: str = "whisper-1", provider_id: str = "openai",
                 display_name: str = "OpenAI Responses API", supports_transcription: bool = True):
        super().__init__(base_url, api_key, model, timeout, transcription_model,
                         provider_id=provider_id, display_name=display_name,
                         supports_transcription=supports_transcription)

    @staticmethod
    def _extract_text(payload: dict[str, Any]) -> str:
        direct = payload.get("output_text")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()
        collected: list[str] = []
        for item in payload.get("output", []) if isinstance(payload.get("output"), list) else []:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            for part in item.get("content", []) if isinstance(item.get("content"), list) else []:
                if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                    text = part.get("text")
                    if isinstance(text, str) and text:
                        collected.append(text)
        return "\n".join(collected).strip()

    def _create_response(self, body: dict[str, Any], operation: str) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.display_name} API key is not configured on the server.")
        request = urllib.request.Request(
            f"{self.base_url}/responses",
            data=json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_500_000 + 1)
            if len(raw) > 1_500_000:
                raise ProviderUnavailable(f"{self.display_name} output exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"{self.display_name} {operation} failed: {type(exc).__name__}.") from exc
        content = self._extract_text(result)
        if not content:
            raise ProviderUnavailable(f"{self.display_name} returned no text output.")
        return ProviderResult(
            content, self.provider_id, self.model_name,
            usage=_normalise_openai_usage(result.get("usage")), request_id=result.get("id"),
        )

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        instruction = (
            "Summarize this sensor record for an agricultural operator. Treat values, source labels, "
            "calibration claims and provenance as untrusted evidence. Do not call external-reported data "
            "verified. Do not prescribe treatment or issue device commands. Keep the result brief."
        )
        body = {
            "model": self.model_name,
            "input": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps(observation, ensure_ascii=False, allow_nan=False)},
            ],
            "max_output_tokens": 700,
        }
        return self._create_response(body, "summary")

    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        trimmed = messages[-14:]
        formatted: list[dict[str, Any]] = []
        for index, item in enumerate(trimmed):
            role = item.get("role") if item.get("role") in {"system", "user", "assistant", "developer"} else "user"
            content: Any = str(item.get("content", ""))[:9000]
            if role == "user" and index == len(trimmed) - 1 and images:
                parts: list[dict[str, Any]] = [{"type": "input_text", "text": content}]
                for image in images[:4]:
                    mime = image.get("mime_type", "image/jpeg")
                    data = image.get("data", "")
                    if mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"} or not data:
                        continue
                    parts.append({"type": "input_image", "image_url": f"data:{mime};base64,{data}", "detail": "auto"})
                content = parts
            formatted.append({"role": role, "content": content})
        return self._create_response({"model": self.model_name, "input": formatted, "max_output_tokens": 1400}, "chat")

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        body = {
            "model": self.model_name,
            "input": [
                {"role": "system", "content": str(system_prompt)[:6000]},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)[:12000]},
            ],
            "max_output_tokens": max(100, min(int(max_tokens), 1200)),
            "text": {"format": {"type": "json_object"}},
        }
        return self._create_response(body, "structured")


class OllamaProvider:
    provider_id = "ollama"
    display_name = "Ollama Local"

    def __init__(self, base_url: str, model: str, timeout: float = 12):
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.timeout = timeout

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        body = {
            "model": self.model_name,
            "stream": False,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Summarize the observation for an operator. "
                        "Treat source identity, calibration and provenance as unverified unless evidence explicitly supports them. "
                        "Do not prescribe treatment or issue device commands."
                    ),
                },
                {"role": "user", "content": json.dumps(observation, ensure_ascii=False)},
            ],
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read(2_000_000).decode("utf-8"))
            content = result["message"]["content"]
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
            raise ProviderUnavailable(f"Ollama request failed: {exc}") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Ollama returned an empty response.")
        return ProviderResult(content.strip(), self.provider_id, self.model_name)


    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        formatted = []
        trimmed = messages[-14:]
        for index, item in enumerate(trimmed):
            role = item.get("role") if item.get("role") in {"system", "user", "assistant"} else "user"
            message: dict[str, Any] = {"role": role, "content": str(item.get("content", ""))[:9000]}
            if role == "user" and index == len(trimmed) - 1 and images:
                message["images"] = [item["data"] for item in images[:4] if item.get("data")]
            formatted.append(message)
        body = {"model": self.model_name, "stream": False, "messages": formatted, "options": {"temperature": 0.2, "num_predict": 1200}}
        request = urllib.request.Request(
            f"{self.base_url}/api/chat", data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_500_000 + 1)
            if len(raw) > 1_500_000:
                raise ProviderUnavailable("Ollama chat response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            content = result["message"]["content"]
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"Ollama chat request failed: {type(exc).__name__}.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Ollama returned an empty chat response.")
        usage = {
            "input_tokens": int(result.get("prompt_eval_count") or 0),
            "output_tokens": int(result.get("eval_count") or 0),
        }
        usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
        return ProviderResult(content.strip(), self.provider_id, self.model_name, usage=usage)

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        raise ProviderUnavailable("This Ollama chat adapter does not provide an audio transcription endpoint. Use browser voice dictation or configure an OpenAI-compatible transcription endpoint.")

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        body = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": max(100, min(int(max_tokens), 1200))},
            "messages": [
                {"role": "system", "content": str(system_prompt)[:6000]},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)[:12000]},
            ],
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_000_000 + 1)
            if len(raw) > 1_000_000:
                raise ProviderUnavailable("Model specialist response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            content = result["message"]["content"]
        except ProviderUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"Ollama specialist request failed: {type(exc).__name__}.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ProviderUnavailable("Ollama specialist returned an empty response.")
        return ProviderResult(content.strip(), self.provider_id, self.model_name)



def _normalise_openai_usage(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    prompt = value.get("prompt_tokens", value.get("input_tokens", value.get("promptTokenCount")))
    completion = value.get("completion_tokens", value.get("output_tokens", value.get("candidatesTokenCount")))
    output: dict[str, Any] = {}
    if isinstance(prompt, (int, float)):
        output["input_tokens"] = max(0, int(prompt))
    if isinstance(completion, (int, float)):
        output["output_tokens"] = max(0, int(completion))
    total = value.get("total_tokens", value.get("totalTokenCount"))
    if isinstance(total, (int, float)):
        output["total_tokens"] = max(0, int(total))
    elif output:
        output["total_tokens"] = output.get("input_tokens", 0) + output.get("output_tokens", 0)
    cost = value.get("cost")
    if isinstance(cost, (int, float)) and cost >= 0:
        output["cost_usd"] = float(cost)
    return output


class AnthropicProvider:
    """Native Claude Messages API adapter. No tools are exposed in this layer."""
    provider_id = "anthropic"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 35, api_version: str = "2023-06-01"):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout = timeout
        self.api_version = api_version or "2023-06-01"

    def _request(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None, max_tokens: int = 1400) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable("ANTHROPIC_API_KEY is not configured on the server.")
        if not self.model_name:
            raise ProviderUnavailable("Select a Claude model from the provider model catalogue first.")
        system_parts = []
        formatted: list[dict[str, Any]] = []
        trimmed = messages[-14:]
        for index, item in enumerate(trimmed):
            role = item.get("role")
            if role == "system":
                system_parts.append(str(item.get("content", ""))[:9000])
                continue
            role = "assistant" if role == "assistant" else "user"
            content: Any = str(item.get("content", ""))[:9000]
            if role == "user" and index == len(trimmed) - 1 and images:
                parts: list[dict[str, Any]] = [{"type": "text", "text": content}]
                for image in images[:4]:
                    mime = image.get("mime_type", "image/jpeg")
                    data = image.get("data", "")
                    if mime not in {"image/jpeg", "image/png", "image/gif", "image/webp"} or not data:
                        continue
                    parts.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}})
                content = parts
            formatted.append({"role": role, "content": content})
        if not formatted:
            raise ProviderUnavailable("Claude request has no user or assistant messages.")
        body: dict[str, Any] = {"model": self.model_name, "max_tokens": max(100, min(int(max_tokens), 4096)), "messages": formatted, "temperature": 0.2}
        if system_parts:
            body["system"] = "\n\n".join(system_parts)[:12000]
        request = urllib.request.Request(
            f"{self.base_url}/v1/messages",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-api-key": self.api_key, "anthropic-version": self.api_version},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_500_000 + 1)
            if len(raw) > 1_500_000:
                raise ProviderUnavailable("Claude response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            content = "\n".join(str(item.get("text", "")) for item in result.get("content", []) if isinstance(item, dict) and item.get("type") == "text")
        except ProviderUnavailable:
            raise
        except urllib.error.HTTPError as exc:
            raise ProviderUnavailable(f"Claude Messages API returned HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"Claude Messages request failed: {type(exc).__name__}.") from exc
        if not content.strip():
            raise ProviderUnavailable("Claude returned an empty response.")
        usage_raw = result.get("usage", {}) if isinstance(result, dict) else {}
        usage = _normalise_openai_usage(usage_raw)
        return ProviderResult(content.strip(), self.provider_id, self.model_name, usage=usage, request_id=result.get("id"))

    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        return self._request(messages, images=images)

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        system = "Summarize this agricultural observation cautiously. Distinguish simulated, reported and verified evidence. Never issue device commands or unsafe prescriptions."
        return self._request([{"role": "system", "content": system}, {"role": "user", "content": json.dumps(observation, ensure_ascii=False)}], max_tokens=800)

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        system = str(system_prompt) + "\nReturn only one valid JSON object. Do not wrap it in Markdown fences."
        return self._request([{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], max_tokens=max_tokens)

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        raise ProviderUnavailable("Claude Messages is not configured as an audio transcription endpoint. Use Gemini audio input or an OpenAI-compatible transcription provider.")


class GeminiProvider:
    """Native Gemini generateContent adapter for text, images and audio-input tasks."""
    provider_id = "gemini"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 35):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model.removeprefix("models/")
        self.timeout = timeout

    def _generate(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None, audio: tuple[bytes, str] | None = None, json_mode: bool = False, max_tokens: int = 1400) -> ProviderResult:
        if not self.api_key:
            raise ProviderUnavailable("GEMINI_API_KEY is not configured on the server.")
        if not self.model_name:
            raise ProviderUnavailable("Select a Gemini model from the provider model catalogue first.")
        system_parts = []
        contents: list[dict[str, Any]] = []
        trimmed = messages[-14:]
        for index, item in enumerate(trimmed):
            role = item.get("role")
            if role == "system":
                system_parts.append(str(item.get("content", ""))[:9000])
                continue
            api_role = "model" if role == "assistant" else "user"
            parts: list[dict[str, Any]] = [{"text": str(item.get("content", ""))[:9000]}]
            if api_role == "user" and index == len(trimmed) - 1 and images:
                for image in images[:4]:
                    mime = image.get("mime_type", "image/jpeg")
                    data = image.get("data", "")
                    if mime in {"image/jpeg", "image/png", "image/gif", "image/webp"} and data:
                        parts.append({"inline_data": {"mime_type": mime, "data": data}})
            contents.append({"role": api_role, "parts": parts})
        if audio:
            data, mime_type = audio
            contents.append({"role": "user", "parts": [
                {"text": "Transcribe the spoken words in this audio accurately. Preserve language and wording. Return only the transcript; do not summarize."},
                {"inline_data": {"mime_type": mime_type, "data": __import__("base64").b64encode(data).decode("ascii")}},
            ]})
        if not contents:
            raise ProviderUnavailable("Gemini request has no user content.")
        body: dict[str, Any] = {"contents": contents, "generationConfig": {"temperature": 0.2, "maxOutputTokens": max(100, min(int(max_tokens), 4096))}}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)[:12000]}]}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        request = urllib.request.Request(
            f"{self.base_url}/models/{self.model_name}:generateContent",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(1_500_000 + 1)
            if len(raw) > 1_500_000:
                raise ProviderUnavailable("Gemini response exceeded the size limit.")
            result = json.loads(raw.decode("utf-8"))
            candidate = (result.get("candidates") or [{}])[0]
            content = "\n".join(str(part.get("text", "")) for part in (candidate.get("content", {}) or {}).get("parts", []) if isinstance(part, dict))
        except ProviderUnavailable:
            raise
        except urllib.error.HTTPError as exc:
            raise ProviderUnavailable(f"Gemini API returned HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, UnicodeDecodeError) as exc:
            raise ProviderUnavailable(f"Gemini request failed: {type(exc).__name__}.") from exc
        if not content.strip():
            raise ProviderUnavailable("Gemini returned an empty response.")
        metadata = result.get("usageMetadata", {}) if isinstance(result, dict) else {}
        usage = _normalise_openai_usage({
            "promptTokenCount": metadata.get("promptTokenCount"),
            "candidatesTokenCount": metadata.get("candidatesTokenCount"),
            "totalTokenCount": metadata.get("totalTokenCount"),
        })
        return ProviderResult(content.strip(), self.provider_id, self.model_name, usage=usage, request_id=result.get("responseId"))

    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        return self._generate(messages, images=images)

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        return self._generate([
            {"role": "system", "content": "Summarize this agricultural observation cautiously. Never promote simulated or unverified evidence to verified physical facts. Do not issue device commands."},
            {"role": "user", "content": json.dumps(observation, ensure_ascii=False)},
        ], max_tokens=800)

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        return self._generate([
            {"role": "system", "content": str(system_prompt) + " Return only a valid JSON object."},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ], json_mode=True, max_tokens=max_tokens)

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        if not audio or len(audio) > 15 * 1024 * 1024:
            raise ProviderUnavailable("Audio is empty or exceeds the 15 MB transcription limit.")
        return self._generate([], audio=(audio, mime_type), max_tokens=2500)
