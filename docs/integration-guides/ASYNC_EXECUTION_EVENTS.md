# Asynchronous Robot Execution Events — v0.6.0

## Purpose

Version 0.6.0 changes the built-in reference simulator from a single synchronous dispatch result to an acknowledgement followed by separately persisted execution events. This makes the application exercise an asynchronous command lifecycle without claiming that a physical robot is connected.

The current implementation is intentionally simulator-only. The event ingestion service accepts events only from a code-constructed, in-process adapter that is present in the runtime allowlist and explicitly declares deferred-event support. There is no public endpoint for arbitrary devices to post robot execution events.

## Lifecycle

1. The operator reviews a mission and approves it.
2. The backend performs the twelve-check mission preflight again.
3. Dispatch creates a command and calls the allowlisted reference simulator.
4. The simulator returns an `ACCEPTED` acknowledgement without execution events.
5. The mission remains `ACCEPTED`; the command remains `ACKNOWLEDGED` and awaits execution events.
6. The operator advances the local simulator one step at a time from the mission detail view.
7. The simulator emits `RUNNING` at sequence 1 and `COMPLETED` at sequence 2. Each event is validated and persisted separately.
8. The completion evidence is labelled `SIMULATED` and explicitly does not prove physical-world execution.

The current deterministic state path is:

```text
ACCEPTED acknowledgement
        |
        v
Mission ACCEPTED / Command ACKNOWLEDGED
        |
        | sequence 1
        v
Mission RUNNING / Command RUNNING
        |
        | sequence 2
        v
Mission VERIFYING -> COMPLETED / Command COMPLETED
        |
        v
SIMULATED outcome evidence
```

The state validator permits the asynchronous event states `RUNNING`, `COMPLETED` and `FAILED` according to the current mission state. It rejects missing, repeated-out-of-order, malformed, time-zone-naive, non-monotonic, or implausibly future-dated events.

## Event envelope

The current internal adapter event contains exactly:

- `id`: stable adapter event identifier.
- `sequence_no`: positive, one-based sequence number for this command.
- `state`: allowed execution state (`RUNNING`, `COMPLETED`, or `FAILED`, subject to the transition validator).
- `occurred_at`: timezone-aware ISO 8601 timestamp.
- `payload`: bounded strict JSON object.

`adapter_id` is resolved by the service from the explicit in-process runtime allowlist; it is not trusted from the event payload. This allowlist is not a network authentication mechanism.

## Persistence and replay protection

SQLite schema v5 adds `command_event_receipts`. For each accepted event FarmWeave stores:

- command ID and allowlisted adapter ID;
- external event ID;
- one-based sequence number;
- SHA-256 fingerprint of canonical strict JSON content;
- local receipt timestamp.

The table enforces both a per-command event identity constraint and a unique sequence number per command. Identical event replay returns the current mission detail and is marked `event_duplicate`; the event is not inserted twice. Reusing an event ID with changed content is rejected. A sequence gap or out-of-order event is rejected.

The simulator step endpoint also requires the caller to submit the expected sequence number. Repeating a previously committed step returns the already-recorded result and does not generate or insert a new event. A future step cannot be used to skip an earlier event.

## Local simulator endpoint

`POST /api/robot-connect/commands/{command_id}/simulator/advance`

Request body:

```json
{"sequence_no": 1}
```

The route is a local demonstration control for the bundled simulator. It is not a physical robot endpoint, does not accept vendor payloads, and must not be exposed as a device integration interface.

## Recovery and unknown outcomes

If the process stops while a command is persisted as in-flight, startup recovery continues to fail closed by marking the command/mission `UNKNOWN`. The application does not infer that the command completed and does not automatically redispatch it. Manual reconciliation remains restricted to the previously documented outcomes; it cannot fabricate completion.

## Requirements before a physical adapter can use an equivalent design

The current internal ingestion method is not an authenticated external transport. A future physical integration must not call it merely because it can construct the Python object. At minimum, a separate implementation and review are required for:

- authenticated device/adapter identity with rotation and revocation;
- transport security and network segmentation appropriate to the deployment;
- cryptographic message integrity or an equivalently strong authenticated channel;
- durable per-device sequence/replay handling across process and device restarts;
- bounded buffering, back-pressure, reconnect and timeout semantics;
- adapter-to-asset and command-to-task binding;
- schema/version negotiation and vendor-specific state mapping;
- operational safe-stop behavior and independently reviewed safety boundaries;
- hardware-in-the-loop and field validation for the exact device model and firmware.

No physical driver, external robot event endpoint, safety-rated stop, or real-world control capability is included in v0.6.0.
