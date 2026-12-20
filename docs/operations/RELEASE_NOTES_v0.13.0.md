# FarmWeave v0.13.0 — Release Notes

## Main objective

Move from one environment-selected model provider to a provider-neutral multi-provider gateway with independent routing for default advice, Agent Studio chat, optional model-based multi-agent reviews and server transcription.

## Included

- 22 curated provider entries: Mock, OpenAI, Anthropic Claude, Gemini, DeepSeek, Qwen, Groq, OpenRouter, Mistral, Together, Fireworks, Cerebras, xAI, SambaNova, NVIDIA NIM, Perplexity, Novita, DeepInfra, Hugging Face Inference Providers, Nebius, custom OpenAI-compatible, and Ollama.
- Native OpenAI Responses adapter by default, optional Chat Completions mode, native Anthropic Messages adapter and native Gemini GenerateContent adapter.
- Shared OpenAI-compatible adapter for the listed compatible providers; Qwen and Groq can optionally select their Responses-compatible APIs. Groq's Responses mode is Beta, and Chat Completions stays the default for both.
- Exact feature support remains model, provider, region and account dependent.
- Provider-native model metadata discovery where supported; normalized context length, modalities, supported-generation-method hints and pricing metadata when returned upstream.
- Metadata-only API access test, plus separate billable synthetic inference test.
- Independent workload routes and persisted settings (SQLite v13).
- Usage ledger for requests, success/failure, token counts, latency, request IDs and known upstream cost.
- Secret-safe provider catalog: key presence only, no credential values returned to browser; secrets remain server-side `.env`.
- Model Gateway UI improvements, localized in English, Simplified Chinese and Arabic.
- Added tests for catalog completeness, missing configuration fields, factory selection, routes, usage, metadata discovery, generation tests and DEMO restrictions.

## Deliberate exclusions

Azure OpenAI, AWS Bedrock, Google Vertex AI and Cohere Native are not first-class adapters here. Generic custom mode is only for a compatible OpenAI-style endpoint and does not bypass different auth/request contracts.

No generic automatic failover, streaming conversation UI, per-agent provider overrides, encrypted credential vault or live-account test has been added. No physical device control is added.

## Upgrade

- Version: `0.13.0`
- SQLite schema: `v13` (automatic migration from v12 and earlier).
- Back up `data/farmweave.sqlite3` and `data/agent-chat/` before upgrading.
- Copy `.env.example` to `.env` only when no existing `.env` exists; do not overwrite existing local configuration.
- Add provider credentials to the server `.env`, restart FarmWeave, then configure routes from Model Gateway as Supervisor.

## Verification

- Python: 266 passed, 80 subtests passed.
- JavaScript: 62 passed.
- Python compile check: passed.
- No live API credentials were used; provider generation adapters were tested with mocked HTTP responses and the generation-test API was tested with the local Mock provider.
- Browser E2E with a real external provider and image/audio provider feature matrix were not performed.


### Protocol compatibility refinement

- Qwen Model Studio may be configured to use the Responses-compatible API with `QWEN_API_MODE=responses`; the default remains Chat Completions. Speech transcription is not advertised through the Qwen Responses adapter.
- Groq may be configured with `GROQ_API_MODE=responses`; Groq documents this API as Beta, so Chat Completions remains the default. Model and account support must be verified through a live generation test.
- These modes reuse the tested Responses request/response adapter but do not imply that all API features supported by OpenAI are supported by Qwen or Groq.
