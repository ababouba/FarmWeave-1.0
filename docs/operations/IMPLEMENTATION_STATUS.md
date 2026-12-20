# Implementation Status — FarmWeave 0.10.0

## Release facts
- App version: 0.10.0
- SQLite schema: 11
- Architecture: local modular monolith, Python WSGI, SQLite, HTML/CSS/Vanilla JS
- UI locales: English, Simplified Chinese, Arabic/RTL
- Physical device control: disabled; the in-process reference simulator is the only executable robot adapter
- Server binding: loopback only; non-loopback hosts are refused
- Authentication: local accounts required by default; first-run supervisor bootstrap

## Implemented in v0.9.2–v0.10.0
- Local `SUPERVISOR` / `OPERATOR` accounts with server-side RBAC.
- PBKDF2-HMAC-SHA256 password hashing (310,000 iterations), random per-user salts and stored iteration counts.
- One-time first-run supervisor token (24-hour expiry), 8-hour sessions, HttpOnly/SameSite=Strict cookies, hashed session and CSRF tokens.
- Login throttling after five invalid attempts in a username/IP bucket, with a 15-minute block.
- CSRF validation for unsafe API methods; same-origin validation; loopback-only Host validation; strict loopback server binding.
- Supervisor user management: create account, deactivate another account, reset password; both roles can change their own password after current-password verification; password changes and deactivation revoke active sessions; last active supervisor cannot be removed.
- Supervisor-only mission approval/rejection, Robot Connect integration review and release of the Software Dispatch Inhibit. Operators can enable the inhibit.
- Audit actor IDs reference the authenticated local user for mission decisions, safety changes and account events.
- SQLite schema v11 and v1-to-v11 migrations; prior operational records are preserved, with additional persisted agent-run/step/event ledgers.
- Supervisor password-reset action and self-service password change in Settings, localized in English, Simplified Chinese and Arabic.
- Release archive deduplicates byte-identical supplied raster images while retaining one canonical original and the source prompt/design text.
- v0.9.3 adds `py -3 run.py --show-setup-token` to reuse/rotate the first-supervisor token without starting another server, Windows recovery helper, localized invalid-token guidance, and `py -3 run.py --doctor` diagnostics. No database schema change (still v10).
- v0.9.4 adds a prominent temporary guest path from first-run/login to the simulator without creating a stored account; guest role is restricted server-side to the built-in simulator, cannot ingest external device reports or modify physical integration evidence, cannot call external agents/non-mock remote models, cannot manage accounts or release the Software Dispatch Inhibit, and is bounded to 64 in-memory sessions.
- v0.9.4 adds a reproducible temporary-process HTTP smoke test and lazy WSGI initialization to avoid an extra service instance and duplicate startup recovery during import. No database schema change (still v10).

## Operationally usable in local demo
- Accountless guest entry for a temporary local simulator session; a user can test the built-in simulator vertical slice before creating local accounts.
- Browser application/API, local identity and role separation, deterministic sensor simulator, normalized external sensor ingress, persisted nine-step multi-agent DAG, deterministic policy gate and critic, optional isolated model reviewer branch, model gateway abstraction/probes, advisory REST agent test client, mission lifecycle/approval, simulator dispatch, asynchronous events, audit, timeout/UNKNOWN reconciliation, software dispatch inhibit, heartbeat report registry, conformance harness, backup/restore and scheduled maintenance monitor.

## Not implemented / not proven
- Physical sensor protocol driver and calibration validation.
- Physical UGV/AMR driver, mission/task interface and real telemetry.
- Cryptographically authenticated device/bridge identity and authenticated machine-to-machine API credentials.
- A2A/MCP production federation and remote agent identity. v0.10.0 is a local DAG runtime, not wire-compatible A2A or MCP.
- Production identity management: TLS, MFA, SSO/OIDC/SAML, central directory, secrets vault, secure remote session controls and a security-reviewed network deployment.
- Independent physical E-stop, Safety PLC integration, HIL, field pilot and agronomic validation.
- Distributed event broker, edge/cloud synchronization and fleet scheduler.
- Dynamic replanning, durable agent run resume/replay, per-step cancellation and attempt lineage.
- Automated encrypted off-site backup and tested restore on target edge hardware.

## MVP acceptance decision
**NOT ACCEPTED.** The original Blueprint vertical slice requires one real sensor with protocol/calibration evidence and one real UGV/AMR (or reference robot) with documented task interface, plus an end-to-end field scenario with operator/supervisor, agent/model, safety boundary, ACK/telemetry/evidence and verified outcome. No specific physical device or field site has yet been supplied or tested. Local RBAC fills a software identity requirement but does not replace physical device identity or the field pilot.


## v0.9.5 Sensor Connect runtime contract

- Added `SensorAdapter` / `SensorHealthSnapshot`, `SensorAdapterRegistry` and read-only sensor conformance harness.
- Registered only the built-in soil-moisture simulator; no physical sensor driver is installed.
- Settings reports the simulator's 9/9 structural and health checks while explicitly retaining `physical_device_verified=false` and `calibration_verified=false`.
- The optional sample read probe is opt-in; the default conformance check does not request a measurement.
- No SQLite schema change; still schema v10.
- Verification: 190 Python tests and 47 JavaScript smoke tests pass.


## v0.10.0 Multi-Agent Orchestration

- Added a typed, provider-neutral `AgentAdapter`, an application-constructed allowlist registry and a dependency-DAG orchestrator with bounded parallel waves.
- The current specialist team has nine step definitions: three deterministic input/capability specialists, a proposal specialist, a deterministic critic, two optional model advisory reviewers, a deterministic policy gate and coordinator. Model reviewers remain disabled by default.
- Required specialist failure produces `DEGRADED_BLOCKED`; the policy gate is deterministic. All agent outputs are centrally constrained to `ADVISORY_ONLY` and `execution_enabled=false`.
- Mission proposals are committed only by `FarmWeaveService` and remain `WAITING_APPROVAL`. No agent can approve or dispatch.
- SQLite v11 persists agent runs, per-specialist steps and ordered events. Startup marks incomplete in-process runs `INTERRUPTED` without replay. The current design allows one orchestration per observation; explicit retry/attempt lineage is not implemented.
- External candidate records remain metadata-only and are not executable. The model gateway is an optional provider connection, not an agent federation layer.
- Current scope: simulated soil-moisture inspection only; no live model test was run in this release and no real device was connected.
