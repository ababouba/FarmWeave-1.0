# FarmWeave provider compatibility and verification matrix — baseline v0.17.2a1

This document distinguishes the adapter that exists in source from what provider documentation says is compatible. A code-level URL test is **not** a live account test. The release test suite used synthetic transport responses. No provider prompt was sent with a real account key, so model entitlement, quota, billing, live availability and account-specific behavior are not verified.

## FarmWeave provider catalogue (22 configured entries)

| Provider | FarmWeave adapter | Generation endpoint/base URL | Model discovery | Verification note |
|---|---|---|---|---|
| Local Mock | local deterministic | no network | local fixed identifier | Offline test adapter, not an LLM. |
| OpenAI | Responses API by default; optional Chat Completions | `https://api.openai.com/v1` | `GET /models` | The OpenAI model-list endpoint is documented. |
| Anthropic | native Messages API | `https://api.anthropic.com` | `GET /v1/models` | Uses Anthropic-specific headers and body, not OpenAI Chat Completions. |
| Google Gemini | native GenerateContent | `https://generativelanguage.googleapis.com/v1beta` | `GET /models` | Uses `x-goog-api-key` and Gemini request shape. |
| DeepSeek | OpenAI-compatible Chat Completions | `https://api.deepseek.com` | `GET /models` | Current docs identify `deepseek-flash` as a current model alias; use live catalogue. |
| Alibaba Qwen / Model Studio | OpenAI-compatible; optional Responses-compatible mode | default legacy/global endpoint `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`; override per region/workspace | `GET /models` against configured compatible base | Current Model Studio docs publish Workspace- and region-specific bases; configure `QWEN_BASE_URL` to the exact URL for the key/account. |
| Groq | Chat Completions; optional Responses mode (Beta) | `https://api.groq.com/openai/v1` | `GET /models` | OpenAI-compatible with documented unsupported parameters and model-specific feature differences. |
| OpenRouter | OpenAI-compatible Chat Completions | `https://openrouter.ai/api/v1` | `GET /models` | Nemotron 3 Ultra Free is the suggested model ID; FarmWeave still starts with Mock/offline defaults until a Supervisor opts in. Model availability and free-tier limits are dynamic. |
| Mistral | OpenAI-compatible Chat Completions (public preview) | `https://api.mistral.ai/openai/v1` | native `GET https://api.mistral.ai/v1/models` | Do not confuse `/openai/v1` preview with Mistral's native `/v1` wire format. |
| Together AI | OpenAI-compatible Chat Completions | `https://api.together.xyz/v1` | `/models` best-effort | Use a model ID currently available to the account. |
| Fireworks AI | OpenAI-compatible Chat Completions | `https://api.fireworks.ai/inference/v1` | `/models` best-effort | Model IDs and capabilities are account/catalog dependent. |
| Cerebras | OpenAI-compatible Chat Completions | `https://api.cerebras.ai/v1` | `/models` best-effort | Use live provider/account catalog where available. |
| xAI | OpenAI-compatible Chat Completions | `https://api.x.ai/v1` | disabled in this adapter | Chat is supported; enter a model ID documented for the account. |
| SambaNova | OpenAI-compatible Chat Completions | `https://api.sambanova.ai/v1` | `GET /v1/models` | Provider documents a model-list endpoint. |
| NVIDIA NIM | OpenAI-compatible Chat Completions | `https://integrate.api.nvidia.com/v1` | `GET /v1/models` | Available models depend on NVIDIA-hosted service or self-hosted NIM deployment. |
| Perplexity Sonar | OpenAI-compatible Chat Completions | `https://api.perplexity.ai` | disabled in this adapter | The Sonar chat API and Perplexity's newer Agent API are separate surfaces; use a documented Sonar model ID manually. |
| Novita AI | OpenAI-compatible Chat Completions | `https://api.novita.ai/openai/v1` (raw REST; SDK base is `https://api.novita.ai/openai`) | `/models` best-effort | Exact model IDs and features vary; use Novita's model catalogue. |
| DeepInfra | OpenAI-compatible Chat Completions | `https://api.deepinfra.com/v1/openai` | `/models` best-effort | Provider documents this as its OpenAI-compatible route. |
| Hugging Face Inference Providers | OpenAI-compatible chat router | `https://router.huggingface.co/v1` | `GET /v1/models` | Chat router is documented for chat-completion tasks; model IDs may include provider-routing suffixes. |
| Nebius AI Studio | OpenAI-compatible Chat Completions | `https://api.studio.nebius.com/v1` | `GET /v1/models` | Official API reference lists chat-completions and models endpoints. |
| Custom endpoint | generic OpenAI-compatible adapter | admin-configured HTTPS base | `/models` best-effort | Only endpoints that actually implement the expected wire contract will work. |
| Ollama | native Ollama API | default `http://127.0.0.1:11434` | `GET /api/tags` | Local models only; image support depends on installed model. |

## Data handling warning — OpenRouter free Nemotron endpoint

The OpenRouter model-page screenshot supplied for this integration warns that session data for the free NVIDIA endpoint may be logged to improve NVIDIA products and services. Do not send confidential farm operations, personal data, passwords, API keys, exact infrastructure details, or other sensitive content through this endpoint during evaluation. Use synthetic or redacted data unless the current terms and account-level data handling have been reviewed and approved for the data class.


### What this matrix does and does not establish

- The table describes the FarmWeave adapter implemented in this baseline and its expected endpoint shape.
- A successful metadata probe confirms only that the metadata endpoint responded; it does not prove model inference.
- A successful synthetic inference activation proves that the selected model returned non-empty text at that time; it does not establish output quality or ongoing availability.
- Generic OpenAI compatibility does not guarantee identical tool calling, JSON, reasoning, image, audio, streaming, rate-limit or pricing behavior across providers.
- Provider catalogues, model IDs, account entitlements, regions and free-tier limits can change. Recheck official provider documentation before operational use.

## Official documentation references

- [OpenRouter models API](https://openrouter.ai/docs/api/api-reference/models/get-models)
- [OpenAI models API](https://platform.openai.com/docs/api-reference/models/list)
- [Anthropic models API](https://docs.anthropic.com/en/api/models-list)
- [Google Gemini API](https://ai.google.dev/api/models)
- [DeepSeek API documentation](https://api-docs.deepseek.com/)
- [Alibaba Model Studio](https://www.alibabacloud.com/help/en/model-studio/)
- [Groq API documentation](https://console.groq.com/docs)
- [Mistral API documentation](https://docs.mistral.ai/api/)
- [Ollama API documentation](https://github.com/ollama/ollama/blob/main/docs/api.md)
