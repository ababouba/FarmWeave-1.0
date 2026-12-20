# ADR-031 — Bounded Multi-Agent DAG Runtime

- **Status:** Accepted for v0.10.0
- **Date:** 2026-12-17
- **Decision owners:** FarmWeave architecture

## Context

The previous inspection path used one deterministic `InspectionAgent`. The project needs specialist decomposition and auditable coordination, but must not turn model output or third-party agent metadata into authoritative mission state or device commands. The NEXUS reference project demonstrates useful graph, checkpoint/event and delegation patterns, but its application stack and full runtime are not a fit for the current Python/SQLite modular monolith.

## Decision

Implement a native, provider-neutral specialist DAG inside FarmWeave:

1. An explicit in-process allowlist registry; database candidate records remain metadata only.
2. Typed contexts, task dependencies and JSON artifacts.
3. Bounded concurrent execution for independent specialists, stable step ordering and persisted run/step/event records.
4. Deterministic evidence, semantics, capability, critic and policy specialists remain the authoritative checks.
5. Optional model specialists are disabled by default and can only provide untrusted advisory JSON; no generic tools, credentials, database handles, mission writes, approval or actuation are exposed.
6. The service alone commits an eligible mission proposal, and it remains subject to human approval.
7. A process restart marks an in-flight run interrupted; the system does not replay uncertain model calls automatically.

## Consequences

- The application gains a real multi-specialist orchestration flow without introducing a second service stack or database.
- Agent behavior can be tested per contract and per graph step; failures can be traced to a named specialist.
- This is not a general autonomous agent platform. Dynamic planning, durable resume/replay, memory, tools, external federation, A2A/MCP wire interoperability and multi-tenant isolation are deferred.
- Current workflow remains a simulated soil-moisture inspection slice. The release does not demonstrate agronomic validity or physical interoperability.

## Acceptance conditions

- Required specialist failures fail closed.
- Agent/model output cannot alter `authority=ADVISORY_ONLY` or `execution_enabled=false`.
- Model agents are opt-in and unavailable to the guest DEMO role.
- Proposal creation stays in the service transaction and requires a human approval state.
- Run and step records are persisted and startup recovery does not replay.
- Tests cover dependencies, parallel-ready waves, model skip/enable, untrusted output, failure, persistence and restart recovery.
