# FarmWeave 0.6.0 — Release Notes

**Date:** 2026-12-16

## Main increment: asynchronous simulator execution

- The bundled reference robot now returns an `ACCEPTED` acknowledgement without completion events.
- A mission remains `ACCEPTED` / command `ACKNOWLEDGED` until separately received execution events are recorded.
- The local simulator advances in explicit sequence-numbered steps: `RUNNING` then `COMPLETED`.
- The mission detail UI displays the event sequence and offers one-step simulator controls while events are pending.
- Duplicate step requests return the already recorded result and do not add a second event or skip the next sequence.
- Execution events are validated for adapter identity, strict structure, sequence, transition, timestamps and payload bounds.
- Identical event replay is idempotent; changed-content replay, out-of-order events and sequence gaps are rejected.
- SQLite schema v5 adds `command_event_receipts` with event identity, adapter, sequence, payload fingerprint and local receipt time.
- Existing `UNKNOWN` recovery and manual reconciliation remain fail-closed.

## Compatibility and migration

- Existing v0.5.0 databases (schema v4) migrate to schema v5 on application startup.
- The migration adds only the event-receipt ledger and preserves prior records.
- Copy the previous `data/farmweave.sqlite3` into the new release's `data` folder before first launch if existing local records must be retained. Back up the file first.
- The app remains local-only and starts with `start_windows.bat` on Windows.

## Verification

- 71 Python automated tests passed.
- 16 JavaScript frontend smoke tests passed.
- `compileall` and JavaScript syntax checks passed.
- A standalone local WSGI process was exercised through HTTP for observation, agent proposal, approval, preflight, async dispatch, sequence 1, duplicate sequence 1, and sequence 2 completion.
- The duplicate step produced no additional event; exactly two execution events were stored.
- The resulting outcome evidence remained labelled `SIMULATED`.

Automated visual Chromium click-through was not completed in this environment. The user previously verified the browser app manually on Windows in an earlier release; v0.6.0 has not been visually confirmed by the user yet.

## Explicit limitations

- No physical robot, vendor driver, ROS 2/MAVLink/VDA 5050 transport, or external robot event-ingress endpoint is implemented.
- Only the bundled reference simulator is runtime-allowlisted.
- The local simulator one-step route is not a physical device API.
- The app has no production authentication/TLS or safety-rated control function.
