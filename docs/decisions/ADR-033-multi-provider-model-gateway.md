# ADR-033: Multi-provider Model Gateway

- **Status:** Accepted for v0.13.0
- **Date:** 2026-12-17

## Context

FarmWeave v0.12.0 was configured around a single provider selected from server environment variables. That made it difficult to choose providers by workload, compare inference availability, use separate audio transcription routes, or maintain usage observability. The project must keep provider credentials server-side and must not let model output gain tool, approval, dispatch or device authority.

## Decision

Introduce a `ModelGateway` with four persisted workload scopes:

- `default` — observation summaries and general advice.
- `chat` — Agent Studio conversations.
- `agents` — optional model-backed reviewers.
- `transcription` — explicit server-side audio transcription.

Keep provider metadata in a code-owned allowlist. Resolve credentials from server environment only. Persist route selections and non-content usage metadata in SQLite. Implement native adapters for OpenAI Responses, Anthropic Messages and Gemini GenerateContent; use a bounded OpenAI-compatible adapter for vendors whose published endpoint supports that request contract; retain native Ollama and deterministic Mock modes.

Separate metadata-only provider access checks from an explicit one-prompt inference test. The inference test uses synthetic content, is supervisor-only, is blocked in DEMO, records usage and warns that upstream billing may apply.

## Consequences

- Workloads can use different providers/models without duplicating chat/agent logic.
- Provider keys are never returned to browsers or written to SQLite.
- Model-list discovery and inference readiness are explicitly distinct.
- Usage and known cost are observable, but upstream dashboards remain billing authority.
- OpenAI-compatible does not mean every optional feature is supported. Image, JSON, transcription and model-list capabilities must be checked per provider/model/account.
- No generic failover is enabled: silent retries across paid providers risk duplicate billing and ambiguous side effects.
- The Model Gateway remains advisory only. It grants no tools or device permissions.

## Deferred

Azure OpenAI, AWS Bedrock, Google Vertex AI, Cohere Native, generic streaming, provider failover, per-agent route overrides, and capability benchmarking are deferred to dedicated adapters/decisions.

## Amendment — v0.13.1 and v0.13.2

The initial v0.13.0 decision to use server environment variables only was refined after the operator workflow showed that keys could not be entered from the UI. v0.13.1 added a supervisor-only credential form backed by an encrypted local vault: Windows uses current-user DPAPI; supported non-Windows deployments use AES-GCM with a per-user key. Vault entries override `.env`, which remains a supported fallback for headless deployments. Secrets are not stored in SQLite, audit events or browser state. v0.13.2 made the access boundary explicit in the UI and restricted provider catalogue/model discovery/usage metadata to Supervisor roles when authentication is enabled. Guest DEMO remains simulator-only and cannot save credentials or call external providers.
