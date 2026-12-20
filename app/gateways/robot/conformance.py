"""Non-dispatching conformance checks for trusted in-process robot adapters.

The harness inspects adapter contracts and a read-only health snapshot. It never
calls dispatch(), opens transport connections, or authorizes physical control.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


ALLOWED_CONNECTION_STATES = {
    "SIMULATOR_READY", "CONNECTED", "DEGRADED", "DISCONNECTED", "UNKNOWN",
}


def _check(key: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"key": key, "status": "PASS" if passed else "FAIL", "detail": detail[:240]}


def run_adapter_conformance(adapter: Any, expected_asset_id: str | None = None) -> dict[str, Any]:
    """Run read-only structural and health checks against an allowlisted adapter."""
    checks: list[dict[str, Any]] = []
    adapter_id = getattr(adapter, "adapter_id", None)
    asset_id = expected_asset_id or getattr(adapter, "asset_id", None)
    execution_mode = getattr(adapter, "execution_mode", "UNKNOWN")

    identity_ok = all(
        isinstance(getattr(adapter, field, None), str) and bool(getattr(adapter, field).strip())
        for field in ("adapter_id", "adapter_version", "asset_id", "execution_mode")
    )
    checks.append(_check("adapter_identity", identity_ok, "Required adapter identity fields are present." if identity_ok else "Missing adapter identity fields."))

    binding_ok = False
    binding_detail = "Adapter asset binding was not confirmed."
    try:
        binding_ok = bool(asset_id and adapter.supports_asset(asset_id) and getattr(adapter, "asset_id", None) == asset_id)
        binding_detail = "Adapter reports support for the expected asset." if binding_ok else binding_detail
    except Exception as exc:
        binding_detail = f"Asset binding check raised {type(exc).__name__}."
    checks.append(_check("asset_binding", binding_ok, binding_detail))

    skills = getattr(adapter, "supported_skills", None)
    capabilities = getattr(adapter, "capabilities", None)
    catalog_ok = (
        isinstance(skills, (set, frozenset))
        and isinstance(capabilities, (set, frozenset))
        and bool(skills)
        and bool(capabilities)
        and all(isinstance(item, str) and item.strip() for item in skills)
        and all(isinstance(item, str) and item.strip() for item in capabilities)
    )
    checks.append(_check("capability_manifest_shape", catalog_ok, "Skill and capability declarations use non-empty identifiers." if catalog_ok else "Invalid skill or capability declaration."))

    methods_ok = all(callable(getattr(adapter, method, None)) for method in ("health_snapshot", "dispatch"))
    checks.append(_check("required_methods", methods_ok, "Required adapter methods exist; dispatch was not invoked." if methods_ok else "Required adapter methods are missing."))

    snapshot = None
    snapshot_error = None
    try:
        snapshot = adapter.health_snapshot(asset_id)
    except Exception as exc:
        snapshot_error = type(exc).__name__

    snapshot_shape = snapshot is not None and all(
        hasattr(snapshot, field)
        for field in ("adapter_id", "asset_id", "connection_state", "observed_at", "evidence_class", "physical_device_connected", "details")
    )
    checks.append(_check("health_snapshot_shape", snapshot_shape, "Read-only health snapshot contains the required fields." if snapshot_shape else f"Health snapshot unavailable or malformed ({snapshot_error or 'invalid shape'})."))

    identity_match = bool(
        snapshot_shape
        and snapshot.adapter_id == adapter_id
        and snapshot.asset_id == asset_id
    )
    checks.append(_check("health_snapshot_identity", identity_match, "Health snapshot identity matches the registered adapter and asset." if identity_match else "Health snapshot identity does not match the adapter binding."))

    timestamp_ok = False
    state_ok = False
    evidence_ok = False
    if snapshot_shape:
        try:
            observed = datetime.fromisoformat(str(snapshot.observed_at).replace("Z", "+00:00"))
            if observed.tzinfo is not None and observed.utcoffset() is not None:
                age_seconds = (datetime.now(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds()
                timestamp_ok = -300 <= age_seconds <= 300
        except (TypeError, ValueError):
            timestamp_ok = False
        state_ok = isinstance(snapshot.connection_state, str) and snapshot.connection_state in ALLOWED_CONNECTION_STATES
        physical_flag_shape_ok = snapshot.physical_device_connected is None or isinstance(snapshot.physical_device_connected, bool)
        if str(execution_mode).startswith("SIMULATOR"):
            evidence_ok = (
                snapshot.evidence_class == "SIMULATED"
                and snapshot.physical_device_connected is False
                and physical_flag_shape_ok
            )
        else:
            # A conformance harness does not attest a remote device identity.
            evidence_ok = (
                isinstance(snapshot.evidence_class, str)
                and snapshot.evidence_class in {"EXTERNAL_REPORTED", "DOCUMENTARY", "NONE"}
                and snapshot.physical_device_connected is not True
                and physical_flag_shape_ok
            )

    checks.append(_check("health_timestamp", timestamp_ok, "Health timestamp is timezone-aware and within the five-minute conformance window." if timestamp_ok else "Health timestamp must include a timezone and be within five minutes of the test clock."))
    checks.append(_check("connection_state", state_ok, "Health state is recognized." if state_ok else "Health state is not recognized."))
    checks.append(_check("evidence_boundary", evidence_ok, "Evidence and physical-connectivity claims remain within the adapter mode boundary." if evidence_ok else "Evidence class or physical-connectivity claim violates the adapter mode boundary."))

    passed = sum(1 for item in checks if item["status"] == "PASS")
    return {
        "adapter_id": adapter_id if isinstance(adapter_id, str) else None,
        "asset_id": asset_id if isinstance(asset_id, str) else None,
        "execution_mode": execution_mode if isinstance(execution_mode, str) else "UNKNOWN",
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks_passed": passed,
        "checks_total": len(checks),
        "checks": checks,
        "dispatch_invoked": False,
        "transport_connection_opened": False,
        "execution_authorized": False,
        "physical_device_verified": False,
        "limitations": [
            "This is a read-only in-process contract check.",
            "It does not test transport connectivity, device firmware, safety functions or physical execution.",
            "A passing simulator result is not evidence of physical adapter compatibility.",
        ],
    }
