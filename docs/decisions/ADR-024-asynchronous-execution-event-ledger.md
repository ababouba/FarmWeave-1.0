# ADR-024 — Asynchronous Execution Event Ledger

- **Status:** Accepted for the local simulator vertical slice
- **Date:** 2026-12-16
- **Release:** 0.6.0

## Context

Prior releases used a synchronous simulator receipt containing the acknowledgement and the complete `RUNNING → COMPLETED` execution sequence. That shape did not exercise a delayed acknowledgement/event stream, per-command event ordering, or safe duplicate handling at the event-ingestion boundary.

## Decision

Represent asynchronous execution as an acknowledgement followed by separately persisted events. Add a SQLite event-receipt ledger (schema v5) with a unique event identity and a unique sequence number per command. Validate adapter identity, exact event structure, sequence, state transition, timestamp and bounded JSON before applying any event to mission state.

The built-in simulator declares deferred-event support and provides deterministic `RUNNING` and `COMPLETED` events. It returns an `ACCEPTED` acknowledgement with no execution events. The operator advances the simulator in explicit one-step requests containing the expected sequence number.

Only explicitly constructed in-process allowlisted adapters can reach the service event-ingestion method. The current runtime allowlist contains only the built-in simulator. Physical event ingress is rejected in this release.

## Consequences

### Positive

- Acknowledgement is no longer confused with task completion.
- Execution events have durable event IDs, sequence numbers, payload fingerprints and receipt times.
- Identical replays are idempotent; changed-content replays and out-of-order events are rejected.
- The demo UI exposes the asynchronous lifecycle in a controlled, inspectable way.
- Existing restart recovery and UNKNOWN reconciliation remain fail-closed.

### Costs / limitations

- SQLite schema advances to v5 and needs a migration.
- The first implementation is deliberately limited to the local simulator.
- A future physical adapter still needs authenticated transport, device identity, replay protection across restarts, reconnect/back-pressure design, hardware testing and a separate safety review.
- The simulator's deterministic event clock is demonstration data and must not be treated as device time.

## Alternatives considered

1. **Keep synchronous adapter contract:** rejected because it cannot exercise asynchronous receipt persistence or event replay behavior.
2. **Expose an unauthenticated HTTP endpoint for robot events:** rejected because the current local app has no production device identity/authentication or transport-security layer.
3. **Load third-party adapters from database metadata:** rejected because metadata must not become executable code.

## Decision boundary

This ADR does not approve physical robot control, a general event broker, a vendor protocol implementation, or safety certification. It approves only the local asynchronous simulator path and the storage/validation structures used by that path.
