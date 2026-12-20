# Capability and Skill Registry — v0.7.0

## Purpose

FarmWeave separates **what a device/adapter can do** (capabilities) from **what a mission requests** (skills). A skill declares required capability identifiers and execution scope. Preflight checks the requested skill against the versioned local definition and the capabilities declared by an explicitly allowlisted runtime adapter.

This prevents an adapter from being selected only because it has a matching protocol label or because a user entered a similar free-text string.

## Current built-in catalog

### Capabilities

| Capability ID | Version | Evidence | Scope |
|---|---:|---|---|
| `farmweave.simulation.visual_inspection` | 1.0.0 | SIMULATED | LOCAL_SIMULATOR_ONLY |
| `farmweave.simulation.zone_navigation` | 1.0.0 | SIMULATED | LOCAL_SIMULATOR_ONLY |

These are reference-simulator semantics. They do not assert that a camera, machine-vision stack, GNSS/RTK receiver, navigation stack or physical motion controller is present.

### Skill

| Skill | Version | Required capabilities | Asset type | Evidence |
|---|---:|---|---|---|
| `inspect_zone` | 1.0.0 | visual inspection + zone navigation above | `ground_robot` | SIMULATED |

The skill accepts exactly `zone` and `mode=SIMULATED` in this increment. Unknown parameters and unsupported skill names are rejected.

## Runtime matching

At runtime:

1. Resolve the skill from the code-owned catalog.
2. Check its parameters using the skill-specific validator.
3. Check the assigned asset is the expected seeded simulator asset and lists the skill.
4. Resolve the adapter from the static in-process allowlist.
5. Check exact asset identity and skill support.
6. Check `required_capabilities ⊆ adapter.capabilities`.
7. Check a recent, simulator-labelled health snapshot.
8. Require simulator-only execution scope.

The same checks are repeated in the backend at dispatch. Browser state is not an authority.

## API

`GET /api/capabilities`

Returns versioned capability definitions, skill definitions, current runtime adapter descriptors, runtime compatibility and `physical_control_enabled=false`.

## Extension rules

- Add a capability only with a code-reviewed definition, stable identifier, version, evidence class and execution scope.
- Add a skill only with a versioned parameter contract, allowed evidence classes, age/freshness policy, supported asset types and explicit required capabilities.
- Add an adapter only as reviewed application code, then instantiate and register it explicitly in `RobotAdapterRegistry`.
- Do not add an external candidate's declared capability to the runtime allowlist merely because it was submitted in metadata.
- Do not promote `SIMULATED` evidence into `VERIFIED` evidence.
- Physical capabilities require a specific device model/firmware, authoritative interface documentation, conformance evidence, fault recovery evidence, safety boundary review and field validation before a physical execution path can be considered.

## Current limitations

- Only one skill and two simulator-scoped capability definitions exist.
- No automatic device capability discovery exists.
- No physical capability or skill execution is enabled.
- No general skill planner or dependency graph is implemented.
