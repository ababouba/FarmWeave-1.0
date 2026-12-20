# FarmWeave v0.13.0 — Test Report

## Summary

- Python pytest: **266 passed**
- Python subtests: **80 passed**
- JavaScript smoke tests: **62 passed**
- `python -m compileall -q app`: passed
- `python tools/verify_local_demo.py`: passed (separate server process and temporary SQLite database)
- Final ZIP extraction: all tests and demo verification re-run from the extracted release tree.

## Coverage added/updated

- All 22 provider IDs resolve through the curated catalog; no missing config attributes.
- Hugging Face token alias and server-side key configuration.
- Public provider catalog does not expose API key values.
- Provider factory selects native OpenAI Responses, Anthropic Messages and Gemini adapters; Qwen and Groq can optionally use the Responses-compatible adapter; remaining compatible providers use Chat Completions; Ollama uses its native adapter.
- Qwen/Groq Responses mode retains provider identity, model routing, usage metadata, and provider-specific transcription capability boundaries.
- OpenAI Responses multimodal input and JSON response format.
- Claude image block, native key/version headers, and token usage extraction.
- Gemini image inline data, native key header, token usage and model list metadata.
- OpenAI-compatible discovery normalizes modalities, context window and pricing metadata where supplied.
- DeepInfra, Hugging Face and Nebius configuration/metadata discovery paths.
- Task-route persistence and audit event; provider usage ledger and known-cost semantics.
- Synthetic generation test uses a fixed prompt only, records request usage, rejects invalid scopes/model IDs and missing credentials.
- HTTP generation-test endpoint returns safe metadata; DEMO guests cannot call billable model testing.
- Model Gateway interface: route-level inference test control, billing warning and translations.

## What was not tested

- No live API credentials or user accounts were supplied. Therefore, no real OpenAI, Claude, Gemini, DeepSeek, Qwen, Groq, OpenRouter or other external provider connection is claimed.
- No exhaustive account/model/region capability test (vision, audio, tool calling, JSON schema, rate limits or pricing).
- No real provider latency benchmark.
- No full Chromium/browser manual test in the user's Windows environment.
- No streaming, fallback chain, per-agent routing or credential encryption test because those capabilities are not implemented in v0.13.0.

## Result

The local multi-provider gateway, configuration catalog, provider factory, route persistence, metadata discovery logic, test-generation endpoint, usage ledger and localized UI pass automated checks. External account readiness remains to be verified by the operator with their own credentials.
