# ADR-020 — Explicit in-process Robot Adapter runtime allowlist

**Status:** Accepted for FarmWeave 0.3.0  
**Date:** 2026-12-16  
**Scope:** Runtime contract and adapter registration inside the FarmWeave Python process.

## Context

The Robot Connect database registry holds candidate metadata and operator assessment records. It must not become a mechanism for loading code, importing arbitrary Python modules, fetching packages or executing a user-entered documentation reference. The application nevertheless needs a stable internal interface so trusted adapter implementations can be added deliberately and tested independently of orchestration services.

## Decision

1. Define a typed structural contract in `app/gateways/robot/contracts.py`.
2. Define an explicit in-process registry in `app/gateways/robot/registry.py`.
3. Runtime adapters must be constructed by application code and registered with `RobotAdapterRegistry.register(instance)`.
4. Database rows with `adapter_kind=EXTERNAL_CANDIDATE` are never passed to the runtime registry and never trigger imports or code execution.
5. The adapter contract includes adapter identity/version, bound asset identity, supported skill declarations, execution mode, asset compatibility check, health snapshot and bounded dispatch method.
6. The registry exposes safe descriptors only: adapter ID/version, asset ID, declared skills, execution mode, runtime registration status and physical-connection indicator. It does not expose adapter objects, credentials or arbitrary runtime internals.
7. The built-in reference simulator is the only adapter registered in 0.3.0. It reports `SIMULATOR_ONLY`, `SIMULATED` health evidence and `physical_device_connected=false`.
8. Mission dispatch resolves the target adapter through this registry, verifies the asset identity and skill against that adapter, then calls it outside the database transaction. Unavailable adapters and mismatched asset identities fail closed.
9. Adapter health snapshots are collected before opening the SQLite read connection so a future bounded device-health call does not hold database resources. Health errors are reduced to an `UNKNOWN` snapshot and do not expose secrets or stack traces.
10. Existing mission approval, command/acknowledgement/event/evidence journaling remains the orchestration authority. Adapter output is treated as an execution report, not independent physical verification.

## Consequences

- Robot adapter implementation is replaceable behind a stable typed boundary.
- A registered candidate in the UI/database is not necessarily available to execute.
- Adding a real driver requires a code-reviewed implementation, explicit in-process registration, adapter-specific tests, documented asset/model/firmware compatibility and a separate control/safety authorization decision.
- No third-party plugin loader, Python dynamic import, package installer, protocol client or physical device connection is present in this release.
- The simulator is bound to `UGV-SIM-001`; its `supports_asset` method rejects other asset identities.
- Adapter health checks occur outside SQLite connections; a future physical adapter must implement its own bounded I/O timeout and fail-closed behavior.

## Validation

Unit tests verify explicit registration, duplicate ID rejection, lookup failure for database-only candidates, simulator health labelling and asset binding. Mission lifecycle tests exercise dispatch through the runtime registry. HTTP overview reports only the registered simulator and states that no physical device is connected.
