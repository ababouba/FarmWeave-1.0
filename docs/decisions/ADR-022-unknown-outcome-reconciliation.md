# ADR-022 — Conservative recovery and operator reconciliation for UNKNOWN outcomes

**Status:** Accepted for FarmWeave 0.4.0  
**Date:** 2026-12-16  
**Scope:** Process-restart recovery, ambiguous command outcomes and local operator reconciliation.

## Context

A process can stop after a command has been persisted or after an adapter has received it but before FarmWeave commits a final result. Resending such a command may duplicate a physical effect. Conversely, leaving the mission in `DISPATCHED` or `REQUESTED` hides the uncertainty from the operator.

## Decision

1. On startup, in-flight commands persisted as `REQUESTED` or `ACKNOWLEDGED` are recovered to command `UNKNOWN` and mission `UNKNOWN` where the state transition permits it. The action is audited and automatic retry is disabled.
2. The operator may record only one of three reconciliations: `NOT_EXECUTED_CONFIRMED` (mission/task become `BLOCKED`), `EXECUTION_FAILED_CONFIRMED` (mission/task become `FAILED`) or `KEEP_UNKNOWN` (uncertainty remains).
3. A terminal reconciliation decision requires an operator-provided evidence reference and rationale.
4. The reference is stored as `EXTERNAL_REPORTED` / `OPERATOR_REPORTED_UNVERIFIED`. It is a traceable operator claim, not an independently verified source.
5. No reconciliation action can set `COMPLETED`, fabricate a successful acknowledgement, add simulator completion evidence or authorize another dispatch.
6. The command's `UNKNOWN` status is retained even when the mission is subsequently blocked or failed, preserving the fact that the original dispatch outcome was uncertain.

## Consequences

- The operator is given an explicit queue of uncertain outcomes instead of a blind retry control.
- A blocked or failed mission needs a separately reviewed future workflow if it is to be reconsidered; this reconciliation action does not reopen it.
- This is not a safety-rated operational procedure or proof of the physical device state.
