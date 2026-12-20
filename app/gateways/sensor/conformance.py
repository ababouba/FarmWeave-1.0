"""Read-only contract checks for trusted sensor adapters.

By default the harness does not request a sensor reading. A read probe can be
explicitly enabled by a caller; it still cannot actuate a device or attest its
physical identity, calibration, or measurement accuracy.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from app.domain.contracts import ObservationEnvelope


ALLOWED_CONNECTION_STATES = {
    "SIMULATOR_READY", "CONNECTED", "DEGRADED", "DISCONNECTED", "UNKNOWN",
}


def _check(key: str, passed: bool, detail: str) -> dict[str, str]:
    return {"key": key, "status": "PASS" if passed else "FAIL", "detail": detail[:240]}


def _aware_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _recent_timestamp(value: Any) -> bool:
    if not _aware_timestamp(value):
        return False
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
        return -300 <= age <= 300
    except (TypeError, ValueError):
        return False


def _observation_checks(adapter: Any, observation: Any) -> list[dict[str, str]]:
    shape_ok = isinstance(observation, ObservationEnvelope) and all(
        isinstance(getattr(observation, field, None), str)
        and bool(getattr(observation, field).strip())
        for field in (
            "observation_id", "source_id", "asset_id", "observed_at", "received_at",
            "quantity", "unit", "schema_version", "evidence_class",
        )
    )
    if shape_ok:
        try:
            numeric_value_ok = (
                isinstance(observation.value, (int, float))
                and not isinstance(observation.value, bool)
                and math.isfinite(float(observation.value))
            )
        except (OverflowError, TypeError, ValueError):
            numeric_value_ok = False
        shape_ok = (
            numeric_value_ok
            and isinstance(observation.quality_flags, list)
            and all(isinstance(flag, str) and flag.strip() for flag in observation.quality_flags)
            and isinstance(observation.provenance, dict)
            and (observation.location is None or isinstance(observation.location, dict))
            and (observation.calibration_ref is None or isinstance(observation.calibration_ref, str))
        )
    checks = [_check(
        "observation_shape", shape_ok,
        "Read result is a finite, typed ObservationEnvelope." if shape_ok
        else "Read result must be a valid ObservationEnvelope with finite numeric value and typed metadata.",
    )]
    supported_quantities = getattr(adapter, "supported_quantities", None)
    identity_ok = bool(
        shape_ok
        and observation.source_id == getattr(adapter, "source_id", None)
        and observation.asset_id == getattr(adapter, "asset_id", None)
        and isinstance(supported_quantities, (set, frozenset))
        and observation.quantity in supported_quantities
    )
    checks.append(_check(
        "observation_binding", identity_ok,
        "Observation source, asset and quantity match the adapter binding." if identity_ok
        else "Observation source, asset or quantity does not match the adapter binding.",
    ))
    timestamps_ok = bool(
        shape_ok and _aware_timestamp(observation.observed_at)
        and _aware_timestamp(observation.received_at)
    )
    checks.append(_check(
        "observation_timestamps", timestamps_ok,
        "Observation timestamps include explicit timezone offsets." if timestamps_ok
        else "Observation timestamps must include explicit timezone offsets.",
    ))
    if str(getattr(adapter, "execution_mode", "UNKNOWN")).startswith("SIMULATOR"):
        evidence_ok = bool(shape_ok and observation.evidence_class == "SIMULATED")
    else:
        evidence_ok = bool(
            shape_ok and observation.evidence_class in {"EXTERNAL_REPORTED", "DOCUMENTARY", "NONE"}
        )
    checks.append(_check(
        "observation_evidence_boundary", evidence_ok,
        "Observation evidence class respects the adapter execution mode." if evidence_ok
        else "Observation evidence class exceeds the adapter's permitted evidence boundary.",
    ))
    return checks


def validate_sensor_observation(adapter: Any, observation: Any) -> dict[str, Any]:
    """Validate one driver reading before it can enter the observation store."""
    checks = _observation_checks(adapter, observation)
    failed = [item["key"] for item in checks if item["status"] != "PASS"]
    return {"valid": not failed, "checks": checks, "failed_checks": failed}


def run_sensor_adapter_conformance(adapter: Any, expected_asset_id: str | None = None,
                                   probe_read: bool = False) -> dict[str, Any]:
    """Check structure and health; optionally request one explicitly authorised read."""
    checks: list[dict[str, str]] = []
    adapter_id = getattr(adapter, "adapter_id", None)
    asset_id = expected_asset_id or getattr(adapter, "asset_id", None)
    execution_mode = getattr(adapter, "execution_mode", "UNKNOWN")

    identity_ok = all(
        isinstance(getattr(adapter, field, None), str)
        and bool(getattr(adapter, field).strip())
        for field in ("adapter_id", "adapter_version", "asset_id", "source_id", "execution_mode")
    )
    checks.append(_check(
        "adapter_identity", identity_ok,
        "Required adapter and source identity fields are present." if identity_ok
        else "Required adapter or source identity fields are missing.",
    ))

    binding_ok = False
    try:
        binding_ok = bool(
            asset_id and adapter.supports_asset(asset_id)
            and getattr(adapter, "asset_id", None) == asset_id
        )
    except Exception:
        binding_ok = False
    checks.append(_check(
        "asset_binding", binding_ok,
        "Adapter explicitly supports the expected sensor asset." if binding_ok
        else "Adapter does not confirm the expected sensor asset binding.",
    ))

    quantities = getattr(adapter, "supported_quantities", None)
    quantities_ok = (
        isinstance(quantities, (set, frozenset)) and bool(quantities)
        and all(isinstance(item, str) and item.strip() for item in quantities)
    )
    checks.append(_check(
        "quantity_manifest", quantities_ok,
        "Supported measurement quantities are declared." if quantities_ok
        else "Supported quantities must be a non-empty set of identifiers.",
    ))

    methods_ok = all(callable(getattr(adapter, method, None)) for method in ("health_snapshot", "read_observation"))
    checks.append(_check(
        "required_read_methods", methods_ok,
        "Required read-only methods exist; no write/actuation method is part of this contract." if methods_ok
        else "Required read-only methods are missing.",
    ))

    snapshot = None
    try:
        snapshot = adapter.health_snapshot(asset_id)
    except Exception:
        snapshot = None
    snapshot_shape = snapshot is not None and all(
        hasattr(snapshot, field) for field in (
            "adapter_id", "adapter_version", "asset_id", "connection_state",
            "observed_at", "evidence_class", "physical_device_connected", "details",
        )
    ) and isinstance(getattr(snapshot, "details", None), dict)
    checks.append(_check(
        "health_snapshot_shape", snapshot_shape,
        "Health snapshot contains required fields." if snapshot_shape
        else "Health snapshot is unavailable or malformed.",
    ))

    snapshot_identity_ok = bool(
        snapshot_shape and snapshot.adapter_id == adapter_id
        and snapshot.adapter_version == getattr(adapter, "adapter_version", None)
        and snapshot.asset_id == asset_id
    )
    checks.append(_check(
        "health_snapshot_identity", snapshot_identity_ok,
        "Health snapshot identity matches the adapter binding." if snapshot_identity_ok
        else "Health snapshot identity does not match the adapter binding.",
    ))

    timestamp_ok = bool(snapshot_shape and _recent_timestamp(snapshot.observed_at))
    checks.append(_check(
        "health_timestamp", timestamp_ok,
        "Health timestamp is timezone-aware and within five minutes of the test clock." if timestamp_ok
        else "Health timestamp must be timezone-aware and within five minutes of the test clock.",
    ))

    state_ok = bool(snapshot_shape and isinstance(snapshot.connection_state, str) and snapshot.connection_state in ALLOWED_CONNECTION_STATES)
    checks.append(_check(
        "connection_state", state_ok,
        "Health state is recognized." if state_ok else "Health state is not recognized.",
    ))

    physical_flag_ok = bool(
        snapshot_shape and (snapshot.physical_device_connected is None
                            or isinstance(snapshot.physical_device_connected, bool))
    )
    if str(execution_mode).startswith("SIMULATOR"):
        evidence_ok = bool(
            snapshot_shape and isinstance(snapshot.evidence_class, str)
            and snapshot.evidence_class == "SIMULATED"
            and snapshot.physical_device_connected is False and physical_flag_ok
        )
    else:
        # No adapter snapshot is allowed to self-certify physical identity here.
        evidence_ok = bool(
            snapshot_shape and isinstance(snapshot.evidence_class, str)
            and snapshot.evidence_class in {"EXTERNAL_REPORTED", "DOCUMENTARY", "NONE"}
            and snapshot.physical_device_connected is not True and physical_flag_ok
        )
    checks.append(_check(
        "evidence_boundary", evidence_ok,
        "Health evidence stays within the simulator/unverified boundary." if evidence_ok
        else "Health evidence or physical-connectivity claim exceeds the allowed boundary.",
    ))

    read_result: dict[str, Any] = {"status": "NOT_RUN", "detail": "Read probe was not requested."}
    if probe_read:
        try:
            observation = adapter.read_observation()
            read_validation = validate_sensor_observation(adapter, observation)
            read_checks = read_validation["checks"]
            checks.extend(read_checks)
            read_passed = read_validation["valid"]
            read_result = {
                "status": "PASS" if read_passed else "FAIL",
                "observation_id": getattr(observation, "observation_id", None),
                "quantity": getattr(observation, "quantity", None),
                "unit": getattr(observation, "unit", None),
                "evidence_class": getattr(observation, "evidence_class", None),
            }
        except Exception as exc:
            checks.append(_check("observation_read", False, f"Read probe raised {type(exc).__name__}."))
            read_result = {"status": "FAIL", "detail": f"Read probe raised {type(exc).__name__}."}

    passed = sum(1 for item in checks if item["status"] == "PASS")
    return {
        "adapter_id": adapter_id if isinstance(adapter_id, str) else None,
        "asset_id": asset_id if isinstance(asset_id, str) else None,
        "execution_mode": execution_mode if isinstance(execution_mode, str) else "UNKNOWN",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
        "read_probe": read_result,
        "read_invoked": bool(probe_read),
        "actuation_method_defined_by_contract": False,
        "execution_authorized": False,
        "physical_device_verified": False,
        "calibration_verified": False,
        "limitations": [
            "This is an in-process adapter contract check, not a device certification.",
            "Without probe_read, no measurement read is requested; the health method may still be adapter-specific.",
            "A passing result does not verify transport interoperability, device identity, calibration, accuracy or field operation.",
        ],
    }
