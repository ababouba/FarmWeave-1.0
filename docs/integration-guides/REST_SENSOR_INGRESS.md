# Sensor Connect — local REST/JSON ingress (0.2.0)

## What this adapter does

FarmWeave 0.2.0 exposes a documented local HTTP endpoint for sensor adapters that can translate their device/vendor payload into the canonical Sensor Ingress Envelope:

`POST http://127.0.0.1:8765/api/sensor-connect/observations`

This is an **adapter ingress contract**, not universal plug-and-play hardware support. A sensor that speaks MQTT, Modbus, OPC UA, serial, ROS 2, SensorThings or a vendor API still needs a protocol-specific driver/bridge which reads that interface, verifies its semantics and sends the normalized envelope to this endpoint. No such physical drivers are included in this increment.

## Preconditions

1. Start FarmWeave locally with `start_windows.bat` or `python run.py`.
2. Register the sensor in **Assets & devices** with asset type **Sensor**. The asset remains `manual_only` / `READ_ONLY_UNVERIFIED`; ingress does not pass the Integration Acceptance Gate or grant device-control capabilities.
3. Use the generated asset ID as `asset_id` in each request.
4. Keep the server bound to `127.0.0.1`. This local development endpoint has no production authentication, TLS, rate-limiting policy or remote-device identity federation. Do not expose it to a LAN, farm OT network or the internet.

## Request envelope

See `contracts/sensor-ingress.schema.json` and `examples/external-observation-ingress.json`. Required fields:

- `external_event_id`: stable event identifier, unique per `source_id`; retries must reuse it.
- `source_id`: stable identifier assigned by the adapter/source owner.
- `asset_id`: a registered FarmWeave asset whose type is `sensor`.
- `observed_at`: ISO 8601 timestamp with timezone, such as `2026-12-16T08:30:00Z`.
- `quantity`, `value`, `unit`: measurement meaning and value. FarmWeave does not guess unit conversions.

Optional fields are `location`, `calibration_ref`, `quality_flags`, `provenance`, and `schema_version` (currently `1.0.0`). The server assigns `received_at`, generates its own `observation_id`, and forces `evidence_class=EXTERNAL_REPORTED`. A sender cannot label a request `SIMULATED`, `HIL`, `FARM_PILOT` or `PRODUCTION`.

## Idempotency and validation

The `(source_id, external_event_id)` pair is the idempotency key. Replaying the same event with the same content returns HTTP 200 and the original observation. Reusing the pair with different content returns HTTP 409. Invalid timestamps, timezone-less timestamps, non-finite/non-numeric values, unknown fields, unsupported schema versions, unregistered assets and non-sensor assets are rejected. The server stores source-provided provenance under a `source_reported` namespace and records the local ingress adapter and the fact that source identity was not verified.

## Example: PowerShell

```powershell
$body = Get-Content .\examples\external-observation-ingress.json -Raw | ConvertFrom-Json
$body.asset_id = 'PASTE_THE_SENSOR_ASSET_ID_HERE'
$body.external_event_id = [guid]::NewGuid().ToString()
$body.observed_at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$json = $body | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/sensor-connect/observations' -ContentType 'application/json' -Body $json
```

## Example: curl

```bash
curl -X POST http://127.0.0.1:8765/api/sensor-connect/observations \
  -H 'Content-Type: application/json' \
  --data @examples/external-observation-ingress.json
```

Replace the placeholder `asset_id` with a registered sensor ID before sending.

## Important boundaries

`EXTERNAL_REPORTED` means that the HTTP gateway received the record. It does **not** prove physical origin, sensor identity, correct wiring, unit semantics, calibration, accuracy, freshness at source, or field validation. Source-supplied flags and provenance are claims, not verified facts. This REST adapter is receive-only: it cannot configure, actuate or control a sensor or any other asset.
