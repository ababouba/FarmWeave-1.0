"""Curated provider metadata and server-side environment configuration.

Model IDs are not hard-coded into the UI: the provider's authenticated model-list
endpoint is queried on demand. Capability claims remain model-specific and are only
reported when the provider supplies metadata.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app.config import settings


@dataclass(frozen=True)
class ProviderSpec:
    provider_id: str
    display_name: str
    protocol: str
    base_url_attr: str | None
    api_key_attr: str | None
    model_attr: str | None
    default_base_url: str
    description: str
    supports_images: str = "MODEL_DEPENDENT"
    supports_transcription: bool = False
    supports_model_listing: bool = True


def normalize_provider_base_url(provider_id: str, value: str) -> str:
    """Accept an API root even when an operator pastes a full endpoint URL.

    Provider adapters append their own operation paths (for example
    ``/chat/completions`` or ``/models``). Keeping those suffixes in the saved
    base URL creates doubled paths and often misleading 404 errors.
    """
    raw = str(value or "").strip().rstrip("/")
    if not raw:
        return raw
    provider = str(provider_id or "").strip().lower()
    if provider == "openrouter":
        parsed = urlsplit(raw)
        path = parsed.path.rstrip("/")
        for suffix in ("/chat/completions", "/responses", "/models"):
            if path.lower().endswith(suffix):
                path = path[:-len(suffix)].rstrip("/")
                break
        raw = urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, parsed.fragment)).rstrip("/")
    return raw


PROVIDER_SPECS: tuple[ProviderSpec, ...] = (
    ProviderSpec("mock", "FarmWeave Local Mock", "LOCAL", None, None, None, "", "Offline deterministic responses; no API key or external request.", "NO", False, False),
    ProviderSpec("openai", "OpenAI", "OPENAI_RESPONSES_COMPAT", "OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL", "https://api.openai.com/v1", "Native OpenAI Responses API for generation by default; switch to Chat Completions for compatible endpoints.", "MODEL_DEPENDENT", True),
    ProviderSpec("anthropic", "Anthropic Claude", "ANTHROPIC_MESSAGES", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "https://api.anthropic.com", "Native Claude Messages API with text and image input.", "YES_FOR_VISION_MODELS", False),
    ProviderSpec("gemini", "Google Gemini", "GEMINI_GENERATE_CONTENT", "GEMINI_BASE_URL", "GEMINI_API_KEY", "GEMINI_MODEL", "https://generativelanguage.googleapis.com/v1beta", "Native Gemini generateContent adapter; audio can be sent for transcription-style prompting.", "MODEL_DEPENDENT", True),
    ProviderSpec("deepseek", "DeepSeek", "OPENAI_COMPATIBLE", "DEEPSEEK_BASE_URL", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "https://api.deepseek.com", "OpenAI-compatible Chat Completions API. Image support depends on the selected model.", "MODEL_DEPENDENT", False),
    ProviderSpec("qwen", "Alibaba Cloud Qwen / Model Studio", "OPENAI_COMPATIBLE_OR_RESPONSES", "QWEN_BASE_URL", "QWEN_API_KEY", "QWEN_MODEL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "Chat Completions by default; optional Responses-compatible mode. Set the correct regional or workspace URL when required.", "MODEL_DEPENDENT", False),
    ProviderSpec("groq", "Groq", "OPENAI_COMPATIBLE_OR_RESPONSES_BETA", "GROQ_BASE_URL", "GROQ_API_KEY", "GROQ_MODEL", "https://api.groq.com/openai/v1", "Chat Completions by default; optional Responses API is Beta. Feature support varies by model and endpoint.", "MODEL_DEPENDENT", True),
    ProviderSpec("openrouter", "OpenRouter", "OPENAI_COMPATIBLE", "OPENROUTER_BASE_URL", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "https://openrouter.ai/api/v1", "Unified API and routing across many model providers; catalog metadata can include modalities and pricing.", "MODEL_DEPENDENT", False),
    ProviderSpec("mistral", "Mistral AI", "OPENAI_COMPATIBLE", "MISTRAL_BASE_URL", "MISTRAL_API_KEY", "MISTRAL_MODEL", "https://api.mistral.ai/openai/v1", "OpenAI-compatible chat endpoint in public preview; this adapter uses the native model-list endpoint separately.", "MODEL_DEPENDENT", False),
    ProviderSpec("together", "Together AI", "OPENAI_COMPATIBLE", "TOGETHER_BASE_URL", "TOGETHER_API_KEY", "TOGETHER_MODEL", "https://api.together.xyz/v1", "OpenAI-compatible hosted open-model inference.", "MODEL_DEPENDENT", False),
    ProviderSpec("fireworks", "Fireworks AI", "OPENAI_COMPATIBLE", "FIREWORKS_BASE_URL", "FIREWORKS_API_KEY", "FIREWORKS_MODEL", "https://api.fireworks.ai/inference/v1", "OpenAI-compatible model inference; image capability is model-specific.", "MODEL_DEPENDENT", False),
    ProviderSpec("cerebras", "Cerebras Inference", "OPENAI_COMPATIBLE", "CEREBRAS_BASE_URL", "CEREBRAS_API_KEY", "CEREBRAS_MODEL", "https://api.cerebras.ai/v1", "OpenAI-compatible inference. Use model IDs from the live account catalog.", "MODEL_DEPENDENT", False),
    ProviderSpec("xai", "xAI", "OPENAI_COMPATIBLE", "XAI_BASE_URL", "XAI_API_KEY", "XAI_MODEL", "https://api.x.ai/v1", "OpenAI-compatible chat API including supported vision models. Select model IDs from xAI documentation; model enumeration is not enabled in this adapter.", "MODEL_DEPENDENT", False, False),
    ProviderSpec("sambanova", "SambaNova", "OPENAI_COMPATIBLE", "SAMBANOVA_BASE_URL", "SAMBANOVA_API_KEY", "SAMBANOVA_MODEL", "https://api.sambanova.ai/v1", "OpenAI-compatible hosted model inference.", "MODEL_DEPENDENT", False),
    ProviderSpec("nvidia_nim", "NVIDIA NIM", "OPENAI_COMPATIBLE", "NVIDIA_NIM_BASE_URL", "NVIDIA_NIM_API_KEY", "NVIDIA_NIM_MODEL", "https://integrate.api.nvidia.com/v1", "OpenAI-compatible NVIDIA-hosted or self-hosted NIM endpoints.", "MODEL_DEPENDENT", False),
    ProviderSpec("perplexity", "Perplexity", "OPENAI_COMPATIBLE", "PERPLEXITY_BASE_URL", "PERPLEXITY_API_KEY", "PERPLEXITY_MODEL", "https://api.perplexity.ai", "OpenAI-compatible Sonar Chat Completions endpoint. Its Agent API model-list surface is separate; enter the Sonar model ID manually in this adapter.", "NO", False, False),
    ProviderSpec("novita", "Novita AI", "OPENAI_COMPATIBLE", "NOVITA_BASE_URL", "NOVITA_API_KEY", "NOVITA_MODEL", "https://api.novita.ai/openai/v1", "OpenAI-compatible inference endpoint; base URL and model availability vary by region/account.", "MODEL_DEPENDENT", False),
    ProviderSpec("deepinfra", "DeepInfra", "OPENAI_COMPATIBLE", "DEEPINFRA_BASE_URL", "DEEPINFRA_API_KEY", "DEEPINFRA_MODEL", "https://api.deepinfra.com/v1/openai", "OpenAI-compatible inference for hosted open models; use live model discovery.", "MODEL_DEPENDENT", False),
    ProviderSpec("huggingface", "Hugging Face Inference Providers", "OPENAI_COMPATIBLE", "HF_INFERENCE_BASE_URL", "HF_INFERENCE_API_KEY", "HF_INFERENCE_MODEL", "https://router.huggingface.co/v1", "OpenAI-compatible chat router with provider routing; speech endpoints are also available.", "MODEL_DEPENDENT", True),
    ProviderSpec("nebius", "Nebius AI Studio", "OPENAI_COMPATIBLE", "NEBIUS_BASE_URL", "NEBIUS_API_KEY", "NEBIUS_MODEL", "https://api.studio.nebius.com/v1", "OpenAI-compatible chat, Responses and model-list endpoints; adapter currently uses chat completions.", "MODEL_DEPENDENT", False),
    ProviderSpec("custom", "Custom OpenAI-compatible endpoint", "OPENAI_COMPATIBLE", "CUSTOM_OPENAI_BASE_URL", "CUSTOM_OPENAI_API_KEY", "CUSTOM_OPENAI_MODEL", "", "Connect another HTTPS OpenAI-compatible endpoint configured by the server administrator.", "UNKNOWN", False),
    ProviderSpec("ollama", "Ollama Local", "OLLAMA_NATIVE", "OLLAMA_BASE_URL", None, "OLLAMA_MODEL", "http://127.0.0.1:11434", "Local Ollama runtime; image capability depends on the installed model.", "MODEL_DEPENDENT", False),
)

_BY_ID = {item.provider_id: item for item in PROVIDER_SPECS}


def get_spec(provider_id: str) -> ProviderSpec:
    spec = _BY_ID.get(str(provider_id or "").strip().lower())
    if spec is None:
        raise ValueError("Unknown model provider.")
    return spec


def provider_config(
    provider_id: str,
    model_override: str | None = None,
    credential_override: dict[str, str] | None = None,
) -> dict[str, Any]:
    spec = get_spec(provider_id)
    credential_override = credential_override or {}
    base_url = getattr(settings, spec.base_url_attr) if spec.base_url_attr else ""
    api_key = getattr(settings, spec.api_key_attr) if spec.api_key_attr else ""
    # A credential entered in the supervisor UI takes precedence over environment
    # configuration. Empty vault values never erase a valid environment secret.
    base_url = credential_override.get("base_url") or base_url
    base_url = normalize_provider_base_url(spec.provider_id, str(base_url or spec.default_base_url))
    api_key = credential_override.get("api_key") or api_key
    model = model_override if model_override is not None else (getattr(settings, spec.model_attr) if spec.model_attr else "")
    if spec.provider_id == "mock" and not model:
        model = "farmweave-deterministic-mock"
    return {
        "provider_id": spec.provider_id,
        "display_name": spec.display_name,
        "protocol": spec.protocol,
        "base_url": str(base_url or spec.default_base_url).rstrip("/"),
        "api_key": str(api_key or ""),
        "model": str(model or "").strip(),
        "configured": bool(provider_id == "mock" or (provider_id == "ollama" and base_url) or (api_key and (base_url or spec.default_base_url))),
        "supports_transcription": spec.supports_transcription,
        "description": spec.description,
        "credential_source": "LOCAL_VAULT" if credential_override.get("api_key") or credential_override.get("base_url") else ("ENVIRONMENT" if api_key else "NONE"),
    }


def public_catalog(
    selections: dict[str, dict[str, str]],
    credential_metadata: dict[str, dict[str, Any]] | None = None,
    credential_overrides: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    providers = []
    credential_metadata = credential_metadata or {}
    credential_overrides = credential_overrides or {}
    for spec in PROVIDER_SPECS:
        override = credential_overrides.get(spec.provider_id, {})
        config = provider_config(spec.provider_id, credential_override=override)
        metadata = credential_metadata.get(spec.provider_id, {})
        providers.append({
            "id": spec.provider_id,
            "name": spec.display_name,
            "protocol": spec.protocol,
            "configured": bool(config["configured"]),
            "model_configured": bool(config["model"]),
            "default_model": config["model"],
            "base_url": config["base_url"] if spec.provider_id not in {"mock"} else "",
            "api_key_present": bool(config["api_key"]),
            "supports_transcription": spec.supports_transcription,
            "supports_model_listing": spec.supports_model_listing,
            "image_support": spec.supports_images,
            "description": spec.description,
            "secret_is_server_side": True,
            "credential_source": config["credential_source"],
            "has_local_api_key": bool(metadata.get("has_local_api_key")),
            "has_base_url_override": bool(metadata.get("has_base_url_override")),
            "key_required": bool(spec.api_key_attr),
            "can_configure": bool(spec.api_key_attr or spec.provider_id in {"custom", "ollama"}),
        })
    return {"providers": providers, "routes": selections}
