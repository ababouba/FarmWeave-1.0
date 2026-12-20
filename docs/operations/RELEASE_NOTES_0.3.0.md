# FarmWeave 0.3.0 — Robot Connect registry and acceptance workflow

**Release date:** 2026-12-16  
**Architecture:** Modular monolith · Python WSGI · SQLite · HTML/CSS/Vanilla JavaScript

## Added

- Robot Connect workspace in the browser UI, with matching English, Simplified Chinese and Arabic labels.
- Candidate adapter registry with protocol-family labels for ROS 2, MAVLink, VDA 5050, ISOBUS, OEM APIs, OPC UA, Modbus, CAN, serial, MQTT, custom adapters and simulators.
- Asset-to-adapter integration records and a ten-item acceptance assessment.
- Evidence-backed local operator review and audit events.
- SQLite schema v3 with `robot_adapters`, `robot_integrations` and `robot_integration_checks` tables.
- Automatic v2-to-v3 migration; previous assets, observations, sensor-ingress receipts and mission records are retained.
- Robot Connect REST API and a practical integration/acceptance guide.
- Typed `RobotAdapter` runtime contract and explicit in-process allowlist. Only the code-bundled reference simulator is loaded; candidate database rows never load code.
- Runtime health snapshots are collected outside SQLite connections; health failures are represented as `UNKNOWN`.

## Safety and evidence hardening

- External adapters remain `EXTERNAL_CANDIDATE` / `REGISTERED_UNVERIFIED`; metadata registration does not load or execute code.
- Integrations default to `NO_WRITE`, with no read or task interface until a future device-specific adapter exists.
- Built-in reference simulator records remain `SIMULATOR_ONLY`, regardless of the asset they are linked to.
- Simulated evidence cannot pass any physical acceptance check; evidence classes are constrained by the subject of each check.
- The final integration test requires vendor sandbox, hardware-in-the-loop, field-pilot or production evidence.
- Operator approval records review only; it does not enable physical commands or certify hardware safety.

## Validation

- 42 Python tests passed.
- 5 Node.js frontend-render smoke tests passed.
- Python compilation, JavaScript syntax checks, localization-key parity, JSON contracts and SVG parsing passed.
- A standalone local server on a dynamically selected loopback port and live HTTP smoke checks are recorded in `TEST_REPORT.md`. The test verifies runtime allowlisting, candidate isolation, rejection of simulated evidence, ten-check acceptance and operator review while preserving `NO_WRITE`.
- Physical robot protocol drivers and browser visual click-through are not claimed in this release.

## Upgrade

Extract the release into a new folder. To preserve local records, copy the previous `data/farmweave.sqlite3` into the new release's `data/` directory before starting it. SQLite schema v2 migrates to v3 automatically. Back up the database before upgrading valuable records.
