# FarmWeave 0.5.0 — Release notes

**Date:** 2026-12-16  
**Release scope:** Deterministic mission pre-dispatch readiness gate.

## Added

- Read-only mission preflight service for the built-in `inspect_zone` simulator skill.
- Twelve readiness checks covering mission state, recorded human approval, observation evidence class and freshness, skill contract, asset state/capability, runtime allowlist, adapter compatibility, skill support, runtime health and simulator-only boundary.
- `GET /api/missions/{mission_id}/preflight` endpoint.
- Browser preflight dialog with translated check labels and dispatch action enabled only when the displayed assessment passes.
- SQLite schema v4 table `mission_preflight_runs` and mission-detail history of the latest ten preflight runs.
- Backend re-evaluation during dispatch; blocked preflight persists an audit/result and creates no command.
- ADR-023 and `MISSION_PREFLIGHT.md` guide.

## Hardened

- Observation freshness no longer clamps negative age to zero. Timestamps more than five seconds in the future fail the preflight check.
- Fixed SQLite migration tests to explicitly close raw test connections and added a v3-to-v4 preservation test.

## Compatibility

- Existing schema v1, v2 and v3 databases migrate to v4 on startup.
- Existing assets, observations, missions, Robot Connect registry and Sensor Connect idempotency receipts are preserved.
- No new Python package or frontend build dependency is introduced.
- Existing simulator-only adapter, command idempotency, `UNKNOWN` recovery and operator reconciliation remain unchanged.

## Explicit limits

- No physical robot/sensor driver, protocol transport or real actuator write path is included.
- Only the local simulator `inspect_zone` workflow can pass this release's preflight.
- Preflight is a software policy gate, not a safety-rated interlock or certification.
