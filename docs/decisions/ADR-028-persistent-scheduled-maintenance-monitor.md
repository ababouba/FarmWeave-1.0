# ADR-028: Persistent Scheduled Maintenance Monitor

**Status:** Accepted for v0.8.0  
**Date:** 2026-12-16

## Context

The v0.7.0 local server could run deadline sweeps on operator request, but missed deadlines were not checked unless a user invoked the action. The v0.7 development line added a single-process worker, yet its operational history was held only in memory and disappeared on restart.

The application is still a local browser MVP with SQLite and one WSGI process. A distributed scheduler, broker or lease service would be premature and would increase deployment complexity without a proven multi-process requirement.

## Decision

1. Start one scheduled maintenance worker from the bundled `run.py` entry point.
2. Run the first sweep immediately, then repeat every 15 seconds by default; allow a bounded environment override between 1 and 300 seconds.
3. Persist each cycle in SQLite schema v7 as `RUNNING` before calling the sweep, then finalize as `SUCCEEDED` or `FAILED`.
4. At application startup, recover leftover `RUNNING` maintenance rows as `INTERRUPTED`.
5. Keep a bounded latest-5,000-cycle ledger and expose recent history through a read-only API.
6. Keep the existing conservative command rule: overdue `REQUESTED`, `ACKNOWLEDGED` or `RUNNING` commands become `UNKNOWN`; automatic retry and redispatch remain prohibited.
7. Keep the worker single-process. Multiple WSGI processes sharing the same DB are explicitly unsupported until a real lease/coordination design is implemented.

## Consequences

### Positive

- Deadline sweeps happen without a user clicking the manual action.
- Operator-visible worker health and durable run history survive application restarts.
- Failed or interrupted cycles are distinguishable from successful cycles.
- The monitor does not require an external dependency or service.

### Negative / constraints

- The worker stops when the local server process stops.
- In-memory counters reset on restart; the durable SQLite ledger remains the historical source.
- A 15-second scheduler interval is not real-time and must not be used as a device safety mechanism.
- Multiple server processes must not start independent schedulers against the same database.

## Alternatives considered

- **Manual-only sweeps:** insufficient for automatic deadline detection in a running local session.
- **External task queue / broker:** not justified for a single-process local MVP; revisit with Edge/Cloud or multi-node requirements.
- **Distributed leases:** necessary before multi-process/multi-node schedulers, but not part of this local increment.

## Verification

- Unit tests cover worker start/stop/idempotence, malformed sweep result, transient failure recovery and visible run metadata.
- Service tests cover successful, failed and interrupted maintenance run records.
- Migration tests cover schema v6 to v7 and older supported versions to v7.
- An independent `run.py` subprocess was started with a one-second test interval; live HTTP polling observed two scheduled successful cycles and the history endpoint returned both rows.
