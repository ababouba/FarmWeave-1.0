# FarmWeave 0.2.0 — Sensor Connect REST ingress

## User-visible changes

- Fixed the persistent `Loading workspace…` indicator that remained visible after the API had successfully loaded the page.
- Expanded Observations with source/evidence filters, search, received-time visibility and expandable provenance.
- Added an in-app REST ingress guide for local sensor bridges.

## Backend changes

- Added `POST /api/sensor-connect/observations`.
- Added the versioned `contracts/sensor-ingress.schema.json` and sample payload.
- Added SQLite schema migration v2 and a persistent source/event idempotency receipt table.
- The server assigns the internal observation ID, receive timestamp and `EXTERNAL_REPORTED` evidence class.
- Duplicate event replay is idempotent across JSON key-order variations; changed-content replay is rejected with HTTP 409.
- Strict JSON parsing rejects duplicate keys and non-standard numeric constants; non-finite source metadata is rejected.
- The browser disables the demo agent action for external-reported observations, matching the backend restriction.
- Evidence-filter empty states distinguish “no records” from “no matching records”.
- Ingress records are linked only to registered sensor assets and do not grant integration or control capabilities.
- The demo inspection agent remains restricted to fresh `SIMULATED` observations.

## Security and capability boundaries

The ingress is local-only and receive-only. It is not authenticated for remote clients, does not support direct sensor protocols and does not verify physical source identity or calibration. Do not expose this build to a farm network or the internet.
