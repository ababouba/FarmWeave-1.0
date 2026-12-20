# ADR-032 — Agent Studio and optional external advisory bridge

- **Status:** Accepted for experimental local integration
- **Date:** 2026-12-17
- **Applies to:** FarmWeave v0.17.2a1 baseline

## Context

FarmWeave has a persisted multi-agent workflow and needs an operator-facing workspace for team structure, step states, specialist outputs, run history and event traces. It also supports an optional HTTP bridge to a separately operated advisory service.

## Decision

1. FarmWeave remains the system of record for agricultural context, assets, evidence, mission policy, approvals and robot/sensor command boundaries.
2. Agent Studio exposes the built-in roles, execution waves, dependencies, runtime states, outputs, run history and event details.
3. An optional external advisory agent may receive a bounded evidence packet after local specialist analysis and before the deterministic policy gate.
4. The bridge uses a bounded authenticated HTTP service contract. It does not claim A2A or MCP wire compatibility.
5. External output is untrusted advisory data. It cannot mutate FarmWeave state, approve missions, reserve resources, dispatch commands or actuate devices.
6. The bridge is disabled by default. Remote use requires HTTPS, an explicitly allowlisted host and server-side credentials.
7. External bridge failure degrades or skips the optional review; it cannot result in approval.

## Consequences

- FarmWeave retains authority over mission and hardware boundaries.
- The operator can inspect what ran, what was skipped, what failed and why.
- When an external advisory service is enabled, its run history remains separate from FarmWeave's local audit history.
- The integration remains experimental until a real service, live provider, TLS/authentication path and negative permission tests are verified end-to-end.

## Rejected alternatives

- **Import an external agent platform as a second application runtime:** rejected because it duplicates application ownership and complicates upgrades.
- **Merge external service databases:** rejected because it couples retention, trust, schema and availability boundaries.
- **Treat external output as trusted:** rejected. Separate processes, model outputs and service credentials remain a trust boundary.
- **Call a custom REST integration A2A:** rejected as protocol overclaim. Standard interoperability requires a conformant adapter and protocol tests.

## Acceptance evidence

- Agent Studio rendering and translations are covered by frontend smoke tests.
- Bridge transport, response validation and policy aggregation are covered by local HTTP contract tests.
- No live external service/model call or physical device connection is claimed by this release.
