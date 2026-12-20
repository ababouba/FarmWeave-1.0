# Test Report — FarmWeave v0.9.5

**Date:** 2026-12-17  
**App version:** 0.9.5  
**SQLite schema:** 10

## Automated suites

| Suite | Result |
|---|---:|
| Python unittest (`-W error::ResourceWarning`) | 190 passed |
| Node.js frontend smoke | 47 passed |
| Python compileall (`app run.py tests examples tools`) | PASS |
| JavaScript syntax (`api.js`, `i18n.js`, `views.js`, `main.js`) | PASS |
| Separate-process local demo HTTP verification | PASS |

## v0.9.5 Sensor Adapter coverage

- SensorAdapter protocol and typed SensorHealthSnapshot.
- Explicit in-process SensorAdapterRegistry; duplicate, incomplete and unknown adapter identities are rejected.
- Simulator asset binding and supported quantity checks.
- Read-only health snapshot identity, timestamp, state and evidence boundary.
- Default conformance run does not invoke `read_observation()`.
- Explicit `probe_read=True` validates the typed ObservationEnvelope, source, asset, quantity, finite value, timestamps and evidence class.
- A non-simulator cannot self-assert verified physical connectivity through its conformance snapshot.
- Runtime sensor reads execute outside SQLite write transactions and malformed/misbound samples are rejected before persistence.
- Settings exposes the conformance result and measurement quantities; EN / ZH-CN / AR strings are covered.
- No SQLite schema change; schema remains v10.

## Existing v0.9.4 regression coverage retained

Local account bootstrap and recovery, RBAC, CSRF, login throttling, sessions, guest demo restrictions, Robot Connect acceptance, heartbeat event idempotency/sequence handling, stale-report classification, robot adapter conformance, mission preflight, `UNKNOWN` reconciliation, asynchronous simulator events, command/event idempotency, maintenance recovery, backup/restore, strict sensor ingress and local loopback restrictions continue to pass.

## Independent process verification

`python tools/verify_local_demo.py` starts a separate `run.py` process and uses a temporary database. It checks the browser entry, guest session/CSRF, simulated observation, native agent proposal, approval, simulator dispatch, `RUNNING → COMPLETED`, rejection of external heartbeat ingress for the guest and logout revocation. It does not use the user's database or contact a physical device.

## Not tested / not claimed

- No full visual Chromium click-through on a Windows desktop.
- No physical sensor, sensor calibration, robot, farm network, HIL, physical E-stop or field pilot.
- No production TLS, MFA, SSO or remote identity.
- No proof of live Model Gateway inference or production A2A/MCP federation.
- No claim of fully implemented multi-agent task/coalition orchestration.

**Release status:** accepted for local simulator evaluation only. **Physical MVP: NOT ACCEPTED.**
