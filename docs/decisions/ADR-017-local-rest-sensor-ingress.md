# ADR-017 — Local REST/JSON sensor ingress and external evidence labeling

**Status:** Accepted for version 0.2.0  
**Date:** 16 December 2026

## Context

The Connect Fabric requires a device-neutral internal observation envelope, but each physical sensor family still needs a protocol/vendor-specific driver or bridge. The first increment only had a deterministic soil-moisture simulator, so there was no supported path for a locally running adapter to submit an external observation.

The local development runtime has no production authentication, TLS, remote identity federation, certificate management or farm-network hardening. It must not imply that an incoming JSON record proves physical sensor identity, correct units, calibration or measurement accuracy.

## Decision

- Add a receive-only local endpoint: `POST /api/sensor-connect/observations`.
- The endpoint accepts the separately versioned `sensor-ingress.schema.json` envelope.
- A source must map to an asset already registered with type `sensor`.
- The sender supplies a stable `(source_id, external_event_id)` pair. The database enforces idempotent replay: identical retries return the original observation; a different payload under the same key is rejected.
- FarmWeave creates the internal observation ID and receive timestamp. It does not accept sender-assigned `received_at` or `evidence_class` fields.
- Ingress observations are stored as `EXTERNAL_REPORTED`, not `REAL`, `HIL`, `FARM_PILOT` or `PRODUCTION`.
- Source-provided provenance is retained under a `source_reported` namespace. FarmWeave adds its own ingress metadata and explicitly records that source identity is unverified.
- The asset remains in its existing integration mode. A REST submission does not pass the Integration Acceptance Gate or grant write/control capabilities.
- The built-in demonstration inspection agent continues to accept only fresh `SIMULATED` observations until a separate evidence-aware agent workflow is designed and evaluated.
- The service remains bound to loopback by default. Remote exposure is prohibited for this increment.

## Consequences

A locally running bridge can now transfer normalized measurements without coupling the domain model to MQTT, Modbus, OPC UA, serial, ROS 2 or an OEM API. Those protocols are not implemented here: each still requires its own verified adapter. The received data can be inspected, searched and audited, while its provenance boundary remains explicit.

The endpoint is not safe for untrusted network clients. Before any LAN/OT use, FarmWeave needs device/service identity, scoped authentication, transport security, authorization, rate limiting, monitoring, key rotation and a site-specific security review.

## Acceptance checks

- Strict field/type/time validation and sensor asset mapping.
- Duplicate delivery is idempotent; payload conflict is rejected.
- Server-owned evidence label and receive timestamp.
- Ingress is recorded in the audit journal.
- External reported data does not trigger the simulator-only inspection agent.
- API and service tests cover valid, duplicate, conflict and malformed messages.
