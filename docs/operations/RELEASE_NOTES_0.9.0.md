# FarmWeave v0.9.0 — Release Notes

**Release date:** 2026-12-17  
**Release type:** Local integration-readiness increment  
**Database schema:** v8

## Summary

v0.9.0 adds a normalized, unverified robot-heartbeat reporting surface and a read-only adapter conformance harness. It improves the observability and pre-integration validation of Robot Connect without enabling a physical transport or command path.

## Added

- Added SQLite `device_heartbeats` ledger with source/event identity, monotonically increasing sequence per integration/source, `observed_at`, server `received_at`, canonical payload fingerprint and `EXTERNAL_REPORTED` evidence classification.
- Added strict heartbeat validation: bounded identifiers, allowed connection states, timezone-aware timestamp, future-time bound, safe-integer sequence, strict details allowlist, and rejection of simulator integrations.
- Added idempotent heartbeat retry behavior; identical event replays return the saved report, while changed-content identity reuse and sequence rollback are rejected.
- Added device-status projection with `NO_HEARTBEAT`, `STALE_REPORT`, `RECENT_REPORT_ONLINE`, `RECENT_REPORT_DEGRADED` and `RECENT_REPORT_OFFLINE` classifications. Freshness is checked against both observation and receipt time.
- Every heartbeat response and status explicitly remains unauthenticated and physically unverified; no asset status, runtime allowlist, acceptance state, capability, preflight result or control scope is promoted by a heartbeat.
- Added a nine-check read-only conformance harness for adapters already constructed in the trusted in-process allowlist. It checks adapter identity, asset binding, manifest shape, required method presence and health snapshot shape/semantics.
- Added persistent conformance reports and audit events in SQLite.
- Added Robot Connect UI sections for runtime adapter health, unverified heartbeat reports and conformance history, with English, Simplified Chinese and Arabic translations.
- Added JSON Schemas, example heartbeat payload, integration guides and ADR-029.
- Migrated SQLite schema v1–v7 to v8.

## Verification

- 116 Python unit/integration tests passed.
- 27 JavaScript frontend render smoke tests passed.
- Python compile check and JavaScript syntax checks passed.
- JSON/JSON Schema files parsed successfully.
- A separate `run.py` process using an isolated SQLite database was exercised over HTTP: scheduled maintenance cycles persisted; a robot asset, metadata-only ROS 2 candidate and manual integration were created; a normalized heartbeat was accepted and displayed as `RECENT_REPORT_ONLINE` while retaining `EXTERNAL_REPORTED`, `identity_authenticated=false` and `physical_device_verified=false`; simulator conformance returned PASS with `dispatch_invoked=false` and `transport_connection_opened=false`.
- Release ZIP was extracted into a fresh directory and the test suites were rerun from the extracted tree.

## Explicit limits

- No ROS 2, MAVLink, VDA 5050, ISOBUS, MQTT, Modbus, OPC UA, CAN, serial or OEM transport is implemented.
- The heartbeat endpoint accepts local bridge-reported data but does not authenticate the bridge or prove device identity. Keep the server loopback-only.
- The conformance harness only runs against trusted in-process runtime adapters. The bundled simulator is the only allowlisted adapter; PASS is simulator software evidence, not hardware compatibility.
- No physical command, dispatch, watchdog, stop function, safety PLC, HIL or field test is implemented.
- No production authentication, TLS termination, RBAC/ABAC, secret management, distributed worker, multi-node scheduler or edge/cloud federation is included.

## Upgrade

Back up `data/farmweave.sqlite3`, extract v0.9.0 to a new folder, copy the prior database into the new `data` folder, and start with `start_windows.bat` or `python run.py`. Schema v8 is applied automatically. Keep the server bound to loopback.
