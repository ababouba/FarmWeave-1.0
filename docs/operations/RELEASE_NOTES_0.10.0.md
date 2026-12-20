# FarmWeave v0.10.0 — Release Notes

## Main change

FarmWeave now runs a bounded multi-agent specialist workflow for the local simulated inspection path. It no longer relies on the original inspection rule alone as the orchestration architecture; that rule is now called by a typed proposal specialist inside a persisted dependency graph.

## Delivered

- Agent contract, registry and nine-step DAG.
- Three independent deterministic first-wave specialists; proposal agent; separate deterministic critic; then two optional model reviewers (field analyst and safety challenger) run concurrently from the same deterministic review boundary. They do not consume each other's outputs, reducing reviewer cross-talk; both converge only at the policy gate.
- Bounded parallelism and structured step outputs.
- SQLite schema v11 run/step/event ledger and proposal traceability.
- Orchestration API and Agents UI trace panel in English, Simplified Chinese and Arabic.
- Explicit model specialist opt-in settings and provider-configuration/connection distinction.
- Fail-closed required-specialist handling; optional model-review failures remain non-blocking but are persisted and shown as a degraded/visible review state; restart recovery marks runs interrupted without replay.
- New NEXUS-informed technical documentation and ADR-031.

## Configuration

Default is safe/offline:

```dotenv
FARMW_MODEL_PROVIDER=mock
FARMW_AGENT_LLM_ENABLED=0
FARMW_AGENT_MAX_PARALLELISM=4
FARMW_MODEL_TIMEOUT_SECONDS=12
```

Model-backed specialists can be enabled only on a non-demo operator path with a configured OpenAI-compatible provider plus server-side API key, or a configured Ollama endpoint. A successful live provider call is not claimed by the default test suite.

## Not included

No real sensor/robot driver; no general tool execution; no long-lived agent memory; no durable resume/replay; no dynamic plan generation; no external A2A/MCP wire-compatible federation; no independent model/provider diversity guarantee (both reviewers use the configured Model Gateway); no agronomic prescription; no physical E-stop or field pilot.

## Verification

See `docs/operations/TECHNICAL_REVIEW_AR_v0.10.0.md` and `docs/operations/TEST_REPORT_v0.10.0.md` for exact test outcomes and acceptance limits.
