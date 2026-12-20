"""Strict validation for robot-adapter receipts and deferred execution events.

Synchronous receipts remain supported for explicit adapters; the current
reference runtime uses the separate persisted asynchronous event contract.
Physical transports are not enabled by this module or release.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from app.gateways.robot.contracts import RobotDispatchResult


class AdapterProtocolError(ValueError):
    """Raised when an adapter response violates the declared runtime contract."""


def _bounded_json_object(value: Any, label: str, max_bytes: int = 16_384) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AdapterProtocolError(f"{label} must be a JSON object.")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise AdapterProtocolError(f"{label} is not strict JSON data.") from exc
    if len(encoded.encode("utf-8")) > max_bytes:
        raise AdapterProtocolError(f"{label} exceeds the allowed size.")
    return value


def _required_text(value: Any, label: str, maximum: int = 160) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise AdapterProtocolError(f"{label} must be non-empty bounded text.")
    if any(ord(char) < 32 for char in value):
        raise AdapterProtocolError(f"{label} contains control characters.")
    return value.strip()


def _aware_time(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        raise AdapterProtocolError(f"{label} must be an ISO 8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AdapterProtocolError(f"{label} must be an ISO 8601 timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise AdapterProtocolError(f"{label} must include a timezone.")
    return parsed


def validate_dispatch_result(
    result: Any, expected_adapter_id: str, *, allow_deferred_events: bool = False
) -> RobotDispatchResult:
    """Validate a synchronous adapter receipt before it may change mission state."""
    if not isinstance(result, RobotDispatchResult):
        raise AdapterProtocolError("Adapter returned an unexpected result type.")

    acknowledgement_id = _required_text(result.acknowledgement_id, "acknowledgement_id")
    acknowledgement_state = _required_text(result.acknowledgement_state, "acknowledgement_state", 32).upper()
    acknowledgement_source = _required_text(result.acknowledgement_source, "acknowledgement_source")
    if acknowledgement_source != expected_adapter_id:
        raise AdapterProtocolError("Acknowledgement source does not match the registered adapter.")
    details = _bounded_json_object(result.acknowledgement_details, "acknowledgement_details")

    if acknowledgement_state == "REJECTED":
        if result.execution_events:
            raise AdapterProtocolError("A rejected command must not include execution events.")
        return RobotDispatchResult(
            acknowledgement_id, acknowledgement_state, acknowledgement_source,
            details, [],
        )

    if acknowledgement_state != "ACCEPTED":
        raise AdapterProtocolError("Acknowledgement state must be ACCEPTED or REJECTED.")
    if not isinstance(result.execution_events, list):
        raise AdapterProtocolError("execution_events must be a list.")
    if not result.execution_events and allow_deferred_events:
        return RobotDispatchResult(
            acknowledgement_id, acknowledgement_state, acknowledgement_source, details, []
        )
    if len(result.execution_events) != 2:
        raise AdapterProtocolError("Accepted synchronous dispatch must contain RUNNING and COMPLETED events.")

    normalized_events: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    previous_time: datetime | None = None
    expected_states = ["RUNNING", "COMPLETED"]
    for index, (event, expected_state) in enumerate(zip(result.execution_events, expected_states, strict=True)):
        if not isinstance(event, dict):
            raise AdapterProtocolError("Execution event must be an object.")
        event_id = _required_text(event.get("id"), f"execution_events[{index}].id")
        if event_id in seen_ids:
            raise AdapterProtocolError("Execution event identifiers must be unique.")
        seen_ids.add(event_id)
        state = _required_text(event.get("state"), f"execution_events[{index}].state", 32).upper()
        if state != expected_state:
            raise AdapterProtocolError("Execution event states must be RUNNING then COMPLETED.")
        occurred_at = _required_text(event.get("occurred_at"), f"execution_events[{index}].occurred_at", 64)
        parsed_time = _aware_time(occurred_at, f"execution_events[{index}].occurred_at")
        if previous_time is not None and parsed_time < previous_time:
            raise AdapterProtocolError("Execution event timestamps must be chronological.")
        previous_time = parsed_time
        payload = _bounded_json_object(event.get("payload"), f"execution_events[{index}].payload")
        normalized_events.append({
            "id": event_id,
            "state": state,
            "occurred_at": occurred_at,
            "payload": payload,
        })

    aggregate = json.dumps(normalized_events, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(aggregate.encode("utf-8")) > 32_768:
        raise AdapterProtocolError("Execution events exceed the allowed aggregate size.")

    return RobotDispatchResult(
        acknowledgement_id, acknowledgement_state, acknowledgement_source,
        details, normalized_events,
    )


def validate_async_execution_event(
    event: Any,
    *,
    expected_sequence: int,
    previous_state: str,
    command_created_at: str,
    previous_occurred_at: str | None = None,
) -> dict[str, Any]:
    """Validate one ordered event from a deferred-event adapter.

    This reducer contract is intentionally limited to RUNNING, COMPLETED and
    FAILED. Pause/resume and safety-stop semantics require their own tested
    state transitions before they can be admitted.
    """
    if not isinstance(event, dict):
        raise AdapterProtocolError("Execution event must be an object.")
    allowed = {"id", "sequence_no", "state", "occurred_at", "payload"}
    if set(event) != allowed:
        raise AdapterProtocolError("Execution event fields do not match the event contract.")
    event_id = _required_text(event.get("id"), "event.id")
    sequence_no = event.get("sequence_no")
    if isinstance(sequence_no, bool) or not isinstance(sequence_no, int) or sequence_no != expected_sequence:
        raise AdapterProtocolError("Execution event sequence number is missing or out of order.")
    state = _required_text(event.get("state"), "event.state", 32).upper()
    transitions = {
        "ACCEPTED": {"RUNNING", "FAILED"},
        "RUNNING": {"COMPLETED", "FAILED"},
    }
    if state not in transitions.get(previous_state, set()):
        raise AdapterProtocolError(f"Execution event state {state} is not valid after {previous_state}.")
    occurred_at = _required_text(event.get("occurred_at"), "event.occurred_at", 64)
    parsed_time = _aware_time(occurred_at, "event.occurred_at")
    created = _aware_time(command_created_at, "command.created_at")
    if parsed_time < created:
        raise AdapterProtocolError("Execution event predates its command.")
    now = datetime.now(parsed_time.tzinfo)
    if (parsed_time - now).total_seconds() > 5:
        raise AdapterProtocolError("Execution event timestamp is too far in the future.")
    if previous_occurred_at is not None:
        prior = _aware_time(previous_occurred_at, "previous_event.occurred_at")
        if parsed_time < prior:
            raise AdapterProtocolError("Execution event timestamps must be chronological.")
    payload = _bounded_json_object(event.get("payload"), "event.payload")
    return {
        "id": event_id,
        "sequence_no": sequence_no,
        "state": state,
        "occurred_at": occurred_at,
        "payload": payload,
    }
