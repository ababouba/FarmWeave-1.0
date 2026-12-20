# Mission dispatch and UNKNOWN outcome recovery

## Dispatch API

`POST /api/missions/{mission_id}/dispatch` dispatches only a `READY` mission with recorded human approval and an explicitly allowlisted compatible runtime adapter. In this release, the only runtime adapter is the built-in reference simulator.

FarmWeave validates the synchronous adapter result before recording completion. A valid accepted result must contain an acknowledgement from the registered adapter and exactly two ordered events: `RUNNING`, then `COMPLETED`. The event identifiers must be unique, timestamps must be timezone-aware and chronological, and payloads must be bounded JSON objects.

Repeated calls for a mission with an existing in-flight, unknown or completed command return the existing command record and do not call the adapter again. The idempotency key is local to FarmWeave; it is not evidence that a third-party device would deduplicate the operation.

## UNKNOWN conditions

A mission becomes `UNKNOWN` if the adapter raises an exception, returns a malformed or untrusted receipt, or FarmWeave cannot reliably persist the result after the adapter call. On restart, persisted `REQUESTED` / `ACKNOWLEDGED` command records are conservatively converted to `UNKNOWN`. No completion evidence is written for an ambiguous outcome. Repeated dispatch requests do not retry.

## Reconciliation endpoint

`POST /api/missions/{mission_id}/reconcile` accepts a JSON object with: `action`, `reason`, and (for terminal decisions) `evidence_ref`. The available actions are:

| Action | Mission/task result | Evidence reference |
|---|---|---|
| `NOT_EXECUTED_CONFIRMED` | `BLOCKED` / `BLOCKED` | Required |
| `EXECUTION_FAILED_CONFIRMED` | `FAILED` / `FAILED` | Required |
| `KEEP_UNKNOWN` | Remains `UNKNOWN` | Optional |

Example request:

```json
{
  "action": "NOT_EXECUTED_CONFIRMED",
  "reason": "Operator checked the local machine log and shift record.",
  "evidence_ref": "field-log:west-block:entry-120"
}
```

The API stores the operator reference as `EXTERNAL_REPORTED` / `OPERATOR_REPORTED_UNVERIFIED`. FarmWeave does not retrieve, parse or independently verify the referenced source. A recorded reconciliation cannot mark a mission `COMPLETED` and cannot authorize redispatch.

## Operator procedure

1. Open **Missions & tasks → Needs reconciliation**.
2. Inspect the mission timeline, command status and last known adapter response.
3. Check the independent records available to the operator (such as a local log or field inspection record).
4. Choose only the action supported by the operator's investigation. If the evidence is insufficient, keep the mission `UNKNOWN`.
5. Record a concise rationale and a traceable evidence reference when choosing a terminal decision.
6. Understand that this local decision is not independent verification, a safety clearance or permission to issue another command.

## Current limits

The first conformance contract is synchronous and currently applies to the reference simulator. Async ROS 2, MAVLink, VDA 5050, OEM or message-broker adapters need persisted correlation IDs, external event ingestion, timeout semantics, device-side idempotency rules and adapter-specific recovery tests before they can be enabled. No physical adapter is included in this release.
