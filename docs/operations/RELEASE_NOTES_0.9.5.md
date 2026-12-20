# FarmWeave v0.9.5 — Sensor adapter contract

## Purpose

Bring the Sensor Connect runtime boundary closer to the explicit adapter discipline already used by Robot Connect. The change creates an extension point for later model-specific sensor drivers without pretending that any physical sensor has been integrated.

## Delivered

- `app/gateways/sensor/contracts.py`: `SensorAdapter` and `SensorHealthSnapshot`.
- `app/gateways/sensor/registry.py`: explicit in-process allowlist with strict identity, quantity and method validation.
- `app/gateways/sensor/conformance.py`: read-only structural/health checks and opt-in sample validation.
- `SimulatedSoilSensor` now implements the contract and is registered explicitly by `FarmWeaveService`.
- Settings exposes runtime registration, supported measurement quantities and simulator conformance status in EN / ZH-CN / AR.
- No SQLite schema migration; persisted observation structure remains unchanged.

## Trust and safety boundary

- The contract contains only read operations; no actuation method is defined.
- Adapter metadata from the database is never imported or executed.
- The default conformance check does not request a measurement. `probe_read=True` explicitly requests one reading and checks its typed envelope.
- A passing test is not proof of physical device identity, transport compatibility, calibration, measurement accuracy, safety or field performance.
- No real sensor driver, device credentials, bridge authentication or farm-network support is included.

## Acceptance

This increment is accepted as a local software foundation only. The physical MVP remains NOT ACCEPTED until at least one specified sensor model/firmware, documented interface, verified driver, calibration evidence, authenticated bridge/device identity and real-device tests exist.
