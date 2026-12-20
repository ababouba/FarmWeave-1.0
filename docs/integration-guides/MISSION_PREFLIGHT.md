# Mission pre-dispatch preflight

FarmWeave 0.5.0 adds a read-only preflight assessment before simulator mission dispatch. The preflight explains whether the current mission meets the local software conditions for the reference simulator. It is not a physical robot safety function.

## Endpoint

```http
GET /api/missions/{mission_id}/preflight
```

Example response shape (values abbreviated):

```json
{
  "ok": true,
  "data": {
    "status": "PASS",
    "can_dispatch": true,
    "scope": "LOCAL_SIMULATOR_ONLY",
    "physical_control_enabled": false,
    "failed_checks": [],
    "checks": [
      {"key": "mission_ready", "status": "PASS", "detail": "Mission state: READY. Required: READY."},
      {"key": "human_approval", "status": "PASS", "detail": "A human approval decision is recorded."}
    ]
  }
}
```

The actual response includes all twelve checks, skill metadata, evaluation time, mission version, assigned asset and adapter identity. It does not create a command, mutate the mission or reserve a robot.

## Current supported skill

The current built-in skill catalog contains only:

- `inspect_zone`, version `1.0.0`.
- Exact parameter keys: `zone` and `mode`.
- `zone`: non-empty text, maximum 120 characters, no control characters.
- `mode`: exactly `SIMULATED`.
- Allowed observation evidence class: `SIMULATED` only.
- Maximum observation receive age: 60 seconds; five seconds of future clock skew are tolerated.
- Runtime: the in-process reference simulator only.

No external robot or protocol family is activated by registering an adapter candidate in Robot Connect.

## Twelve checks

1. Mission is `READY`.
2. A human approval decision is recorded.
3. Observation evidence class is allowed by the skill.
4. Observation receive timestamp is within the skill freshness bound.
5. Task parameters match the versioned skill contract.
6. Assigned asset is a ready simulator asset of an allowed type.
7. Asset declares the requested skill capability.
8. An explicitly allowlisted runtime adapter is available.
9. Adapter supports the exact assigned asset identity.
10. Adapter and skill catalog both support the requested skill.
11. Runtime health is recent and reports `SIMULATOR_READY`.
12. Execution boundary remains simulator-only with `physical_device_connected=false`.

The simulator health snapshot must be no older than 30 seconds; a five-second future skew is tolerated for clock differences.

## Dispatch enforcement and persistence

The browser first calls the read-only preflight endpoint to show the checks. When the operator submits dispatch, the backend independently evaluates preflight again. The browser result is not treated as authorization.

Every backend dispatch evaluation is stored in `mission_preflight_runs` (SQLite schema v4) and audited. If any check fails:

- the preflight run is saved with status `BLOCKED`;
- no command record is created;
- a mission that was `READY` remains `READY`;
- the response identifies failed checks so the operator can correct the condition and re-evaluate.

When all checks pass, FarmWeave persists the passing preflight record before creating the simulator command. Existing command idempotency and `UNKNOWN` recovery/reconciliation behavior remain in force.

## Safety and evidence boundary

A passing result means only that the current local software checks passed for the bundled simulator. It does not certify a robot, verify a sensor, establish physical connectivity, validate a field environment or replace vendor safety functions, protective stops, emergency stops, geofencing or collision-avoidance systems. The current build does not dispatch commands to physical devices.
