# Command Deadline Monitor and Recovery — v0.8.0

## Purpose

A command acknowledgement is not proof of execution. If an asynchronous command stops producing events past its deadline, FarmWeave must not assume success and must not blindly resend it.

The local server now runs a bounded, single-process scheduled monitor. It marks overdue in-flight commands `UNKNOWN`; it never retries, redispatches or claims that a physical device stopped executing.

## Runtime scheduling

- The monitor starts with the local WSGI server and performs one sweep immediately.
- It repeats every 15 seconds by default.
- Set `FARMW_MAINTENANCE_SWEEP_INTERVAL_SECONDS` to a value from 1 through 300 to override the interval.
- Only one monitor thread is started by the bundled `run.py` process. Multiple server processes sharing one database are not supported by this scheduler design.
- The monitor runs in a daemon thread. `Ctrl+C` triggers a bounded stop during server shutdown.
- A failed cycle is visible as `DEGRADED`; a later successful cycle returns the monitor state to `RUNNING`.

## Durable maintenance ledger

SQLite schema v7 adds `maintenance_runs`. Each scheduled or manual cycle is first inserted as `RUNNING`, then finalized as one of:

- `SUCCEEDED`
- `FAILED`
- `INTERRUPTED` (set during startup recovery if a prior process left a cycle in `RUNNING`)

The row records trigger source, start/completion timestamps, duration, expired-command count, and a bounded result summary. Failure details stored in the database reveal only the exception class and a generic safe message; the full traceback is kept in the local server log.

The table is bounded to the latest 5,000 cycles. This is a local operational history, not an immutable compliance-grade audit archive.

## API

Run a manual cycle:

`POST /api/runtime/maintenance/sweep-expired`

Optional test body:

```json
{ "now": "2026-12-16T12:00:00Z" }
```

The optional `now` is intended for controlled testing and must be timezone-aware. Normal monitor operation uses the service clock.

Read persisted history:

`GET /api/runtime/maintenance/runs?limit=8`

`limit` must be an integer from 1 through 100. The endpoint returns recent cycle rows and aggregate counts.

`GET /api/health` also exposes the current in-memory worker state, interval, cycle count, most recent run ID/duration, last error and cumulative expired count for this server process.

## Selection and result

The sweep checks command statuses:

- `REQUESTED`
- `ACKNOWLEDGED`
- `RUNNING`

An expired or invalid deadline moves the command and task to `UNKNOWN`, attempts to move the mission to `UNKNOWN`, and writes a mission/audit event. It returns `MARK_UNKNOWN_NO_AUTOMATIC_RETRY`.

Commands with a future valid expiry are left unchanged. Repeating the sweep does not create repeated state changes for already-`UNKNOWN` commands. Concurrent manual/scheduled cycles are serialized by SQLite write transactions and conditional status updates.

## Process restart

On application startup:

1. In-flight command records in `REQUESTED`, `ACKNOWLEDGED` or `RUNNING` are recovered as `UNKNOWN`.
2. Maintenance ledger rows still marked `RUNNING` are changed to `INTERRUPTED`.
3. No command is automatically redispatched.

This is conservative because a new process cannot prove whether a previous adapter call caused a side effect before the process stopped.

## Operator workflow

The Missions workspace displays live monitor status and the latest persisted cycles, including trigger source, result, duration, expired count and a safe error code. The operator can also request a manual sweep. Unknown missions remain in the reconciliation filter. The operator can record only the existing bounded outcomes: confirm not executed (block), confirm failed, or keep unknown. Operator references remain unverified.

## Important limitations

- The monitor observes FarmWeave's local database state; it is not an external-device watchdog or heartbeat monitor.
- It cannot stop a physical device, verify whether a robot is still moving, reconnect a transport or reconcile the device's true state.
- It is single-process only and is not a distributed lease service.
- The monitor and its database ledger do not replace device-side safety systems, emergency stop, safety PLC or independent human supervision.
- The built-in runtime remains simulator-only in v0.8.0.
