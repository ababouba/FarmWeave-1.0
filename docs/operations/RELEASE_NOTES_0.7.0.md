# FarmWeave 0.7.0 — Release Notes

**Date:** 2026-12-16

## Major additions

- Added a code-owned, versioned Capability & Skill Registry.
- Added two simulator-scoped capability definitions and the `inspect_zone` v1.0.0 skill.
- Extended RobotAdapter contracts with declared capabilities; preflight now independently verifies skill catalog membership and adapter capability coverage, increasing from 12 to 14 checks.
- Added a Capabilities & skills browser workspace.
- Added a metadata-only external Agent Candidate Registry backed by SQLite schema v6.
- Added the Agent Gateway registration dialog and separate display for built-in vs external candidates.
- Enforced unverified/advisory/disconnected/execution-disabled defaults for all external candidates; endpoint and secret fields are rejected.
- Added a manual command execution deadline sweep for REQUESTED, ACKNOWLEDGED and RUNNING commands.
- Extended process-start recovery to RUNNING commands; expired or interrupted commands become UNKNOWN and are never automatically retried.
- Added three integration guides and ADR-025, ADR-026 and ADR-027.

## Verification

- 86 Python tests passed.
- 21 JavaScript frontend smoke tests passed.
- SQLite migrations from v1-v5 to v6 are covered.
- HTTP endpoint tests cover the capability catalog, agent candidate registry and deadline monitor.

## Boundaries retained

No external agent is connected, no A2A/MCP execution is implemented, no physical robot/sensor driver is installed, and no write/actuation path is enabled. This remains a local browser and simulator build.
