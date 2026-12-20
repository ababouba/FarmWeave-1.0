# FarmWeave 0.8.0 — Release Notes

**Date:** 2026-12-16

## Major additions

- Promoted execution-deadline monitoring from manual-only operation to a scheduled single-process worker launched by `run.py`.
- The worker performs an immediate startup sweep, then repeats every 15 seconds by default; `FARMW_MAINTENANCE_SWEEP_INTERVAL_SECONDS` is bounded to 1–300 seconds.
- Added SQLite schema v7 `maintenance_runs` for durable `RUNNING`, `SUCCEEDED`, `FAILED` and `INTERRUPTED` cycle records.
- Added startup recovery for incomplete maintenance-run rows; interrupted cycles are marked rather than silently discarded.
- Added `GET /api/runtime/maintenance/runs?limit=8` and persisted manual sweep results.
- Added recent maintenance history UI with status, trigger source, duration, expired count and safe error code.
- Exposed last run ID and duration in `/api/health` monitor status.
- Added ADR-028 and updated command deadline monitor guide and project progress report.

## Verification

- 99 Python unittest cases passed.
- 25 Node.js frontend smoke tests passed.
- SQLite migration coverage from v1 through v6 to v7 passed.
- Independent `run.py` process test observed two scheduled runs over live HTTP; both were persisted as `SUCCEEDED`.
- API history endpoint returned persisted records and summary counts.

## Boundaries retained

- The scheduler is local and single-process; it is not a distributed watchdog or device heartbeat monitor.
- It cannot stop or verify a physical robot.
- Overdue commands become `UNKNOWN`; no automatic retry is introduced.
- External agent candidates remain metadata-only; no remote A2A/MCP agent is connected.
- Robot runtime remains reference-simulator only; no physical driver/control path is enabled.
- This release is not production-secured or safety-certified.
