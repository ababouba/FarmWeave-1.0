# Read-only Robot Adapter Conformance Harness — 0.9.0

## Purpose

FarmWeave 0.9.0 adds a repeatable, read-only check of adapters already constructed and explicitly registered in the in-process runtime allowlist. It is intended to catch contract-shape and identity mismatches before later transport or hardware integration work.

## Checks

The harness currently evaluates nine checks:

1. Required adapter identity fields are present.
2. `supports_asset()` confirms the expected asset binding.
3. Skill and capability declarations have the required shape and are non-empty.
4. Required runtime methods exist.
5. `health_snapshot()` returns the required structured fields.
6. Snapshot adapter and asset identities match the runtime registration.
7. Health timestamp is timezone-aware and within five minutes of the local test clock.
8. Connection state is recognized by the contract.
9. Evidence class and physical-connectivity claim respect the adapter execution-mode boundary.

`dispatch()` is checked for presence but never invoked. The harness does not open a transport connection.

## API

Run against an adapter in the trusted in-process allowlist:

`POST /api/robot-connect/conformance/run`

```json
{"adapter_id":"adapter-sim-inspection-v1"}
```

Read retained history:

`GET /api/robot-connect/conformance?limit=10`

Each run is retained in SQLite (`adapter_conformance_runs`) and audited. The history is bounded to 500 records.

## Interpretation

A `PASS` means only that this specific in-process adapter satisfied these nine read-only software checks at the time of the run. It does not establish transport compatibility, OEM support, device identity, firmware compatibility, real hardware connectivity, safe operation or dispatch authorization.

Candidate metadata in the database cannot be passed to the harness. The adapter must already be constructed by trusted application code and present in the runtime allowlist. The reference simulator is the only adapter in that allowlist in v0.9.0; its passing result is simulator-only evidence.

## Future conformance expansion

A hardware adapter's separate certification path must add transport-specific framing, authentication, replay behavior, schema/version negotiation, time semantics, reconnect, timeout, duplicate delivery, device-side state reconciliation, firmware-specific tests, vendor sandbox/HIL evidence and safety-boundary review. Such tests cannot be inferred from this read-only local harness.
