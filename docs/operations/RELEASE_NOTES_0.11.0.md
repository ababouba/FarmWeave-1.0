# FarmWeave v0.11.0 — Agent Studio and NEXUS companion integration

**Release type:** development / local evaluation

## Main delivery

FarmWeave now presents an operator-facing Agent Studio and a ten-step multi-agent orchestration graph. The team includes five deterministic/native specialists, two optional model reviewers, the optional NEXUS companion reviewer, a deterministic policy gate and a coordinator.

NEXUS is the user's separate first-party AI-agent project. FarmWeave connects to it through a bounded HTTP service boundary and the NEXUS `advisory` execution profile. The two applications remain separate and keep their own data, model configuration and run histories.

## Visible operator changes

- Four execution waves and ten role cards.
- Dependency mapping, agent type, provider, permissions, trust label and runtime state.
- Dedicated NEXUS advisory card, with configured/unverified state rather than a false connected indicator.
- Start-team action, recent run history, step-level output inspector and ordered event log.
- English, Simplified Chinese and Arabic translations.

## Runtime changes

- New optional `nexus_advisor` DAG step before Policy Gate.
- Explicit whitelist of the observation, asset and specialist-result fields sent to NEXUS.
- Strict JSON review contract; invalid, oversized or expanded output is rejected.
- NEXUS results are tagged untrusted and advisory-only.
- No agent may create, approve, dispatch or actuate a mission.
- Corrected per-agent Model Gateway dependency injection when local model reviewers and NEXUS are ready in the same wave.
- NEXUS remains disabled by default and remote services require HTTPS, allowlisted hostname and server-side Basic Auth credentials.

## Verification

- Python: 215 passed, 35 subtests passed.
- JavaScript frontend smoke tests: 51 passed.
- `python -m compileall -q app` and JavaScript syntax checks passed.
- `python tools/verify_local_demo.py` passed, including full temporary-database mission cycle.
- NEXUS transport/contract tests use a local HTTP stub. No live NEXUS server/model provider was invoked.
- Browser-based visual click-through was attempted but the container browser denied local navigation; this is not recorded as a visual pass.

## Not included / not accepted

- Live NEXUS service connection and live model inference.
- Distinct independent model-provider voting or calibrated consensus.
- Dynamic DAG creation/replanning during a run.
- Shared versioned blackboard/agent memory with evidence lineage.
- General-purpose Tool Broker or public A2A/MCP protocol compatibility.
- Crash-safe multi-agent replay/resume.
- Physical sensor/robot drivers or physical safety functions.

**Physical MVP:** NOT ACCEPTED.


### NEXUS health status control

Agent Studio now includes a supervisor-only service health probe when the NEXUS bridge is enabled. It calls only `/api/health`, validates database readiness, writes a FarmWeave audit event, and explicitly does not test model inference. Operator and DEMO users are rejected at the API boundary. Probe status is process-local and resets on restart.
