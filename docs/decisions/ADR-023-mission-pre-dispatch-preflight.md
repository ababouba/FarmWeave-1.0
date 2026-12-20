# ADR-023 — Deterministic mission pre-dispatch preflight

**Status:** Accepted for FarmWeave 0.5.0  
**Date:** 2026-12-16  
**Scope:** Mission readiness validation immediately before simulator dispatch.

## Context

Human approval is necessary but is not sufficient to establish that a mission is currently dispatchable. A mission may refer to stale or disallowed evidence, unsupported task parameters, an incompatible asset, an unavailable runtime adapter, or an unhealthy simulator runtime. The operator needs a transparent explanation before dispatch, and the backend must enforce the same checks even if the browser is bypassed.

## Decision

1. Add a deterministic, read-only preflight evaluator for the currently implemented `inspect_zone` skill, version `1.0.0`.
2. Evaluate twelve checks: mission state, human approval, evidence class, observation freshness, skill parameters, asset readiness, declared asset capability, runtime allowlisting, adapter-to-asset compatibility, adapter skill support, recent runtime health and simulator-only execution boundary.
3. Accept only `SIMULATED` observation evidence for this skill. The current skill accepts exactly `zone` and `mode`; `mode` must equal `SIMULATED`.
4. Require the observation receive timestamp to be no older than 60 seconds and no more than five seconds in the future. Require a recent simulator health snapshot no older than 30 seconds, with a small five-second clock-skew tolerance.
5. Expose a read-only endpoint at `GET /api/missions/{mission_id}/preflight`. It does not create a command or change mission state.
6. Re-evaluate preflight in the backend during every new dispatch attempt. Persist each evaluated result in `mission_preflight_runs` and add an audit event before a command is created.
7. If any check fails, persist the blocked result, create no command, and leave a `READY` mission in `READY` so the operator can correct the relevant condition and request a fresh assessment.
8. The browser displays the check list and offers dispatch only when the preflight response permits it. This is a user-interface convenience; backend enforcement is authoritative.
9. Keep the implementation explicitly scoped to the in-process reference simulator. No physical-device connection, write capability or safety-rated function is enabled by this decision.

## Consequences

- Operators can see why a simulator mission is or is not dispatchable.
- Failed readiness checks are traceable and queryable after the attempt.
- A stale observation or invalid task contract cannot be dispatched through the current backend route.
- The preflight evaluator is a software policy gate, not a certified safety interlock, device health guarantee or proof of physical-world readiness.
- Future physical adapters require a new readiness design with device-side health, permission, command semantics, stale-data policy and safety-controller ownership. The simulator-only checks must not be reused as sufficient physical preconditions.
