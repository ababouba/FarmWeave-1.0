# FarmWeave v0.10.0 — Test and Verification Report

**Verification date:** 2026-12-17  
**Application version:** 0.10.0  
**SQLite schema:** 11  
**Scope:** Local multi-agent orchestration and simulated inspection workflow

## 1. Automated test results

| Check | Result | Command / scope |
|---|---:|---|
| Python unit/integration suite | **210 passed** | `python -m pytest -q` |
| Python strict ResourceWarning rerun | **210 passed** | `python -m pytest -q -W error::ResourceWarning` |
| Python subtests | **35 passed** | Included in the Python suite output |
| Python bytecode compilation | **PASS** | `python -m compileall -q app run.py tests` |
| JavaScript syntax | **PASS** | `node --check` for `api.js`, `main.js`, `views.js`, `i18n.js` |
| Frontend smoke tests | **49 passed** | `node tests/frontend-smoke.mjs` |
| Local process + HTTP demo | **PASS** | `python tools/verify_local_demo.py` |

## 2. Multi-agent-specific verification

The test suite verifies:

- The nine-step dependency DAG has explicit dependencies and no missing task identifiers.
- The observation-quality, sensor-semantics and capability-matching specialists execute concurrently in the first independent wave.
- The optional field analyst and safety challenger execute concurrently after the deterministic critic. A barrier-based test proves both calls overlap; their `AgentContext.prior_outputs` do not contain the other reviewer's output.
- Model reviewers are skipped when not explicitly enabled; guest DEMO never invokes them.
- Model outputs are parsed through a bounded JSON contract. Untrusted authority claims are ignored, action-shaped keys are removed from persisted advisory artifacts, and central runtime metadata forces `ADVISORY_ONLY` / `execution_enabled=false`.
- The deterministic policy gate remains authoritative. Model findings can add review warnings but cannot approve, dispatch, actuate or override a deterministic blocker.
- A failed required deterministic specialist yields `DEGRADED_BLOCKED` and prevents mission creation.
- A failed optional model reviewer is recorded and causes a visible `DEGRADED` model-review state without granting authority.
- Agent runs, steps and ordered events persist in SQLite schema v11; mission proposals reference their orchestration run.
- A repeated request for the same observation returns the existing run rather than executing the team again.
- Startup recovery marks unfinished in-process runs `INTERRUPTED` and does not replay them automatically.

The live local HTTP smoke test additionally confirms a nine-step run, persisted run-detail/events, guest model-reviewer exclusion, human approval before simulated dispatch, asynchronous simulator events and rejection of external robot heartbeat ingestion by a guest session.

## 3. Provider verification boundary

The model-reviewer tests use a deterministic **FakeModelGateway**. This verifies the agent contracts, parallel execution, context isolation, error handling and authority boundary. It does **not** establish:

- successful live connectivity to OpenAI or Ollama;
- quality, truthfulness or agronomic validity of a real model's output;
- model independence or cross-provider consensus (both reviewers use the same configured Model Gateway);
- safe performance under external provider rate limits or prolonged outages.

The default application configuration keeps model reviewers disabled. Enabling them is an explicit server-side operator choice. Provider configuration must not be described as a successful connectivity test.

## 4. Hardware and visual verification boundary

No physical sensor, UGV/AMR, UAV, tractor, actuator, edge gateway or field installation was connected. The only end-to-end path exercised by the HTTP smoke test uses the included simulator and temporary local SQLite data. No physical emergency-stop circuit or Safety PLC was tested.

Automated JavaScript smoke tests exercise rendered view strings and behavior contracts, but no full Chromium visual click-through was performed in this release.

## 5. Reproduction

From the extracted project directory:

```bash
python -m pytest -q
python -m compileall -q app run.py tests
node tests/frontend-smoke.mjs
python tools/verify_local_demo.py
```

The HTTP verification script creates a temporary data directory and database, launches a separate loopback process, and removes the temporary data when it exits. It does not contact physical devices or require external model credentials.

## 6. Result

**Local software foundation: PASS for evaluation.**  
**Multi-agent simulated inspection workflow: PASS within the stated test scope.**  
**Live model integration: NOT VERIFIED.**  
**Physical MVP / field acceptance: NOT ACCEPTED.**
