# ADR-029 — External Robot Heartbeat Ledger and Read-only Adapter Conformance

- **Status:** Accepted
- **Version:** 0.9.0
- **Date:** 2026-12-17

## Context

Robot Connect previously stored adapter candidates and acceptance checks but had no normalized way to record bridge-reported device liveness or repeat a basic software contract inspection of the adapter currently loaded in the process.

## Decision

1. Add `device_heartbeats` as an append-only, idempotent ledger linked to a registered robot integration, asset and adapter.
2. Mark every accepted bridge heartbeat `EXTERNAL_REPORTED`; do not trust caller-supplied evidence classification.
3. Enforce source event idempotency, canonical payload fingerprints, monotonic sequence numbers, strict field allowlists and bounded timestamp skew.
4. Derive liveness labels from observed and received timestamps; label report states as reported, not verified connectivity.
5. Exclude built-in simulator integrations from external heartbeat ingress.
6. Add an in-process read-only conformance harness and persist its reports in `adapter_conformance_runs`.
7. The conformance harness may inspect identity, manifest shape and health snapshots only. It must never call `dispatch()`, open a transport, authorize execution or claim device verification.
8. Keep candidate metadata separate from the runtime allowlist. A database candidate cannot be loaded by the harness.

## Consequences

- SQLite schema advances from v7 to v8.
- Robot Connect now has heartbeat-report and conformance-history APIs and UI sections.
- The current external heartbeat endpoint is suitable only for local development because this release does not implement bridge authentication or message signatures.
- The only runtime adapter remains the bundled simulator; its conformance pass is not a hardware compatibility claim.
- No physical control or safety function is enabled.

## Rejected alternatives

- Treating a recent `ONLINE` report as authenticated device connectivity.
- Loading adapter code from database metadata or user-provided packages.
- Calling adapter `dispatch()` as part of a conformance check.
- Automatically converting heartbeat status into mission readiness or command permission.
