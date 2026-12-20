# ADR-021 — Strict adapter dispatch receipt conformance

**Status:** Accepted for FarmWeave 0.4.0  
**Date:** 2026-12-16  
**Scope:** Synchronous Robot Adapter dispatch result validation and mission command journaling.

## Context

A dispatch adapter is an external boundary even when the current implementation is a reference simulator. The orchestrator must not mark a task complete merely because a method returned a structurally similar object. Malformed acknowledgements, wrong adapter identity, event duplication, reordered execution states or invalid timestamps can create false completion records.

## Decision

1. Validate every adapter result before persisting its acknowledgement or execution events.
2. For this synchronous contract, an accepted receipt must come from the registered adapter and contain exactly `RUNNING` then `COMPLETED`, with unique event IDs, timezone-aware chronological timestamps and bounded standards-compliant JSON details.
3. A rejected acknowledgement must contain no execution events and records a failed mission without completion evidence.
4. An invalid result, adapter exception or uncertain persistence outcome is converted to `UNKNOWN`; no simulator completion evidence is written.
5. A repeated dispatch request returns the existing command for in-flight, unknown or completed states and never calls the adapter a second time.
6. The idempotency key identifies the FarmWeave mission/task dispatch. It does not assert that a future physical device deduplicates external commands.
7. Async transports must not be forced into this synchronous receipt shape. They require a separately persisted event-ingestion, correlation, timeout and reconciliation design.

## Consequences

- The current simulator contract can be validated deterministically.
- Future adapters must pass the receipt conformance tests before code registration.
- A syntactically accepted receipt is still not independent proof of physical-world completion.
- `UNKNOWN` is a first-class operational state and requires human reconciliation.
