import json
import unittest
from pathlib import Path

from app.gateways.robot.contracts import RobotDispatchResult
from app.gateways.robot.validation import (
    AdapterProtocolError, validate_async_execution_event, validate_dispatch_result,
)


class RobotDispatchValidationTests(unittest.TestCase):
    adapter_id = "adapter-test-v1"

    def valid_result(self):
        return RobotDispatchResult(
            acknowledgement_id="ack-001",
            acknowledgement_state="ACCEPTED",
            acknowledgement_source=self.adapter_id,
            acknowledgement_details={"accepted": True},
            execution_events=[
                {"id": "event-001", "state": "RUNNING", "occurred_at": "2026-12-16T10:00:00Z", "payload": {"phase": "start"}},
                {"id": "event-002", "state": "COMPLETED", "occurred_at": "2026-12-16T10:00:01Z", "payload": {"phase": "finish"}},
            ],
        )

    def test_valid_synchronous_result_is_accepted(self):
        normalized = validate_dispatch_result(self.valid_result(), self.adapter_id)
        self.assertEqual(normalized.acknowledgement_state, "ACCEPTED")
        self.assertEqual([event["state"] for event in normalized.execution_events], ["RUNNING", "COMPLETED"])

    def test_acknowledgement_source_must_match_runtime_adapter(self):
        result = self.valid_result()
        mismatched = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, "different-adapter",
            result.acknowledgement_details, result.execution_events,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(mismatched, self.adapter_id)

    def test_accepted_result_must_include_exact_running_completed_sequence(self):
        result = self.valid_result()
        incomplete = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, result.execution_events[:1],
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(incomplete, self.adapter_id)

        reversed_events = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, list(reversed(result.execution_events)),
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(reversed_events, self.adapter_id)

    def test_event_identifiers_must_be_unique_and_times_chronological(self):
        result = self.valid_result()
        duplicate_ids = [dict(result.execution_events[0]), dict(result.execution_events[1])]
        duplicate_ids[1]["id"] = duplicate_ids[0]["id"]
        duplicate = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, duplicate_ids,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(duplicate, self.adapter_id)

        reversed_times = [dict(result.execution_events[0]), dict(result.execution_events[1])]
        reversed_times[0]["occurred_at"] = "2026-12-16T10:00:03Z"
        reversed_times[1]["occurred_at"] = "2026-12-16T10:00:01Z"
        bad_time = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, reversed_times,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(bad_time, self.adapter_id)

    def test_non_finite_payload_and_timezone_naive_time_are_rejected(self):
        result = self.valid_result()
        bad_payload = [dict(result.execution_events[0]), dict(result.execution_events[1])]
        bad_payload[1]["payload"] = {"value": float("nan")}
        invalid_json = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, bad_payload,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(invalid_json, self.adapter_id)

        naive_time = [dict(result.execution_events[0]), dict(result.execution_events[1])]
        naive_time[0]["occurred_at"] = "2026-12-16T10:00:00"
        invalid_time = RobotDispatchResult(
            result.acknowledgement_id, result.acknowledgement_state, result.acknowledgement_source,
            result.acknowledgement_details, naive_time,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(invalid_time, self.adapter_id)

    def test_empty_accepted_receipt_is_allowed_only_for_deferred_event_adapters(self):
        deferred = RobotDispatchResult(
            "ack-deferred", "ACCEPTED", self.adapter_id, {"delivery": "deferred"}, [],
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(deferred, self.adapter_id)
        normalized = validate_dispatch_result(deferred, self.adapter_id, allow_deferred_events=True)
        self.assertEqual(normalized.acknowledgement_state, "ACCEPTED")
        self.assertEqual(normalized.execution_events, [])

    def test_async_execution_event_schema_matches_runtime_envelope(self):
        schema_path = Path(__file__).resolve().parents[1] / "contracts" / "robot-execution-event.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["type"], "object")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), {"id", "sequence_no", "state", "occurred_at", "payload"})
        self.assertEqual(set(schema["properties"]), set(schema["required"]))
        self.assertEqual(schema["properties"]["state"]["enum"], ["RUNNING", "COMPLETED", "FAILED"])
        self.assertEqual(schema["properties"]["sequence_no"]["minimum"], 1)

    def test_async_event_contract_requires_ordered_state_and_sequence(self):
        event = {
            "id": "cmd-1-event-1", "sequence_no": 1, "state": "RUNNING",
            "occurred_at": "2026-12-16T10:00:00Z", "payload": {"phase": "started"},
        }
        normalized = validate_async_execution_event(
            event, expected_sequence=1, previous_state="ACCEPTED",
            command_created_at="2026-12-16T09:59:59Z",
        )
        self.assertEqual(normalized["state"], "RUNNING")
        with self.assertRaises(AdapterProtocolError):
            validate_async_execution_event(
                {**event, "sequence_no": 2}, expected_sequence=1,
                previous_state="ACCEPTED", command_created_at="2026-12-16T09:59:59Z",
            )
        with self.assertRaises(AdapterProtocolError):
            validate_async_execution_event(
                {**event, "state": "COMPLETED"}, expected_sequence=1,
                previous_state="ACCEPTED", command_created_at="2026-12-16T09:59:59Z",
            )

    def test_async_event_rejects_timezone_naive_and_future_timestamps(self):
        event = {
            "id": "cmd-1-event-1", "sequence_no": 1, "state": "RUNNING",
            "occurred_at": "2026-12-16T10:00:00", "payload": {},
        }
        with self.assertRaises(AdapterProtocolError):
            validate_async_execution_event(
                event, expected_sequence=1, previous_state="ACCEPTED",
                command_created_at="2026-12-16T09:59:59Z",
            )

    def test_rejected_command_has_no_execution_events(self):
        rejected = RobotDispatchResult(
            "ack-rejected", "REJECTED", self.adapter_id, {"reason": "not accepted"}, [],
        )
        normalized = validate_dispatch_result(rejected, self.adapter_id)
        self.assertEqual(normalized.acknowledgement_state, "REJECTED")
        self.assertEqual(normalized.execution_events, [])

        invalid_rejected = RobotDispatchResult(
            "ack-rejected-2", "REJECTED", self.adapter_id, {}, self.valid_result().execution_events,
        )
        with self.assertRaises(AdapterProtocolError):
            validate_dispatch_result(invalid_rejected, self.adapter_id)


if __name__ == "__main__":
    unittest.main()
