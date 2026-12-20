# Robot Heartbeat Ingress — 0.9.0

## Scope

FarmWeave 0.9.0 introduces a normalized heartbeat-report endpoint for a future protocol-specific bridge. The endpoint is a local development integration surface; it does not implement ROS 2, MAVLink, VDA 5050, ISOBUS, MQTT, Modbus, OPC UA, CAN, serial or any OEM transport.

Every accepted report is stored as `EXTERNAL_REPORTED`. `source_id`, event identity and device state are supplied by the bridge and are not authenticated by this release. A recent `ONLINE` value must therefore be displayed as **recently reported ONLINE**, never as verified online hardware.

## Preconditions

1. Create a robot/automation asset in **Assets & devices**.
2. Register an adapter candidate in **Robot Connect**.
3. Create an asset-to-adapter integration record.
4. Use the resulting `integration_id` in heartbeat reports.

Built-in simulator integrations are excluded from external heartbeat ingress. Simulator state remains available through the in-process runtime health snapshot.

## Endpoint

`POST http://127.0.0.1:8765/api/robot-connect/heartbeats`

The normalized envelope is described by `contracts/robot-heartbeat.schema.json` and illustrated by `examples/external-robot-heartbeat.json`.

Required fields:

- `integration_id`: existing FarmWeave integration record.
- `source_id`: stable bridge/source label.
- `external_event_id`: source-unique event identifier.
- `sequence_no`: strictly increasing safe integer per integration and source.
- `connection_state`: `ONLINE`, `DEGRADED` or `OFFLINE` as reported by the bridge.
- `observed_at`: ISO-8601 timestamp with explicit timezone.

Optional `details` accepts only bounded fields: `firmware_version`, `battery_percent`, `uptime_seconds`, `link_quality`, `transport_state` and `reported_device_state`.

## Idempotency and ordering

The server computes a canonical SHA-256 fingerprint over the normalized payload. Replaying the same `source_id` and `external_event_id` with identical content returns the prior record. Reusing the identity with changed content returns `409 heartbeat_idempotency_conflict`. A new event must have a sequence number greater than the last sequence for that integration/source; otherwise it returns `409 heartbeat_sequence_replay`.

`observed_at` must include a timezone and cannot be more than five minutes in the future. Old reports may be stored for audit, but they classify as stale. Freshness is calculated from both the device-reported observation time and the server's receive time, so delayed old messages do not appear fresh merely because they arrived recently.

## Read endpoint and classifications

`GET /api/robot-connect/device-status`

Possible classifications:

- `NO_HEARTBEAT`: no report stored for this integration.
- `STALE_REPORT`: observed or received age is greater than `FARMW_DEVICE_HEARTBEAT_STALE_AFTER_SECONDS` (default 60 seconds; accepted range 5–3600).
- `RECENT_REPORT_ONLINE`, `RECENT_REPORT_DEGRADED`, `RECENT_REPORT_OFFLINE`: recent report values only.

The API returns `identity_authenticated=false` and `physical_device_verified=false` for every external integration. It does not update the asset's trusted status, integration acceptance level, mission preflight, control permissions or runtime allowlist.

## Security boundary

The bundled server binds to loopback by default. There is no production authentication, bridge identity, message signature, TLS termination, rate limiting or key management for this endpoint. Do not expose the endpoint to a farm LAN, public network or a remote bridge until a separate authenticated transport and threat review are implemented. Same-origin browser protection is not API authentication.

A real bridge should authenticate to a separately secured ingress layer, validate the device identity and firmware under a site policy, protect its event counter against rollback, and submit only normalized reports. Those controls are not included in v0.9.0.

## Non-goals

- No transport connection is opened by FarmWeave.
- No robot command is sent.
- No safety function, watchdog, stop function or device-side heartbeat timeout is implemented.
- A missing or stale report is a software observation, not proof that a robot is stopped or disconnected.
