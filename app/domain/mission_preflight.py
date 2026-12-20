"""Deterministic, read-only pre-dispatch checks for governed missions.

This initial skill catalog is deliberately simulator-scoped. It validates the
current reference workflow and must not be interpreted as a physical robot
safety function or a certified operational interlock.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.domain.skill_registry import SKILLS, validate_skill_parameters


def _parse_aware_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def evaluate_mission_preflight(context: dict[str, Any]) -> dict[str, Any]:
    """Evaluate mission readiness without changing mission or device state."""
    mission = context.get("mission") or {}
    task = context.get("task") or {}
    asset = context.get("asset") or {}
    observation = context.get("observation") or {}
    adapter = context.get("adapter")
    health = context.get("health")
    now = context.get("now") or datetime.now(timezone.utc)

    mission_status = mission.get("status")
    approved = bool(context.get("approved"))
    skill = task.get("skill")
    definition = SKILLS.get(skill) if isinstance(skill, str) else None
    checks: list[dict[str, str]] = []

    def add(key: str, passed: bool, detail: str) -> None:
        checks.append({"key": key, "status": "PASS" if passed else "FAIL", "detail": detail})

    add("mission_ready", mission_status == "READY", f"Mission state: {mission_status or 'MISSING'}. Required: READY.")
    add("human_approval", approved, "A recorded human approval is required before dispatch." if not approved else "A human approval decision is recorded.")
    dispatch_inhibited = bool(context.get("dispatch_inhibited"))
    add("dispatch_inhibit", not dispatch_inhibited,
        "Software dispatch inhibit is active; new command reservations are blocked." if dispatch_inhibited
        else "No site-level software dispatch inhibit is active.")

    evidence_class = observation.get("evidence_class")
    add(
        "observation_evidence",
        bool(definition and evidence_class in definition.allowed_evidence_classes),
        f"Observation evidence class: {evidence_class or 'MISSING'}. This skill accepts SIMULATED evidence only in this build.",
    )

    received_at = _parse_aware_time(observation.get("received_at"))
    freshness: float | None = None
    if received_at is not None:
        freshness = (now - received_at).total_seconds()
    max_age = definition.max_observation_age_seconds if definition else 60
    # Permit only small clock skew. A future-dated observation must not become
    # fresh merely because negative age was clamped to zero.
    fresh = freshness is not None and -5.0 <= freshness <= max_age
    age_text = "unavailable" if freshness is None else f"{freshness:.1f}s"
    add(
        "observation_freshness",
        fresh,
        f"Received-data age: {age_text}. Allowed clock skew: -5s; maximum age: {max_age}s.",
    )

    parameters_ok, parameters_detail = validate_skill_parameters(skill, task.get("parameters"))
    add("skill_catalog", definition is not None, "The skill must exist in the trusted, versioned local catalog.")
    add("skill_contract", parameters_ok, parameters_detail)

    asset_dispatchable = (
        asset.get("integration_mode") == "simulator"
        and asset.get("status") == "READY_SIMULATED"
        and asset.get("asset_type") in {"ground_robot", "uav", "tractor", "robotic_arm", "fixed_automation"}
    )
    add("asset_readiness", asset_dispatchable, "The assigned asset must be a seeded, ready simulator asset; manual assets are not dispatchable.")

    capabilities = asset.get("capabilities") or []
    asset_skill = isinstance(capabilities, list) and skill in capabilities
    add("asset_capability", asset_skill, f"The asset must explicitly declare the '{skill or 'unknown'}' capability.")

    adapter_available = adapter is not None
    add("runtime_adapter", adapter_available, "An explicitly allowlisted in-process adapter is required.")

    adapter_match = bool(adapter_available and adapter.supports_asset(asset.get("id", "")))
    add("adapter_asset_match", adapter_match, "The runtime adapter must explicitly support this exact asset identity.")

    adapter_skill = bool(adapter_available and definition and skill in adapter.supported_skills)
    add("adapter_skill", adapter_skill, "The runtime adapter and local skill catalog must both support the requested skill.")

    adapter_capabilities = set(getattr(adapter, "capabilities", set())) if adapter_available else set()
    required_capabilities = set(definition.required_capabilities) if definition else set()
    missing_capabilities = sorted(required_capabilities - adapter_capabilities)
    capability_contract_ok = bool(definition and not missing_capabilities)
    add(
        "adapter_capability_contract", capability_contract_ok,
        "Required capabilities are declared by the allowlisted adapter."
        if capability_contract_ok else f"Missing adapter capabilities: {', '.join(missing_capabilities) or 'skill definition unavailable'}.",
    )

    health_ok = False
    health_detail = "A healthy, recent runtime snapshot is required."
    if health is not None:
        observed = _parse_aware_time(getattr(health, "observed_at", None))
        health_age = (now - observed).total_seconds() if observed else None
        health_ok = (
            getattr(health, "connection_state", None) == "SIMULATOR_READY"
            and getattr(health, "evidence_class", None) == "SIMULATED"
            and getattr(health, "physical_device_connected", None) is False
            and health_age is not None and -5 <= health_age <= 30
        )
        health_detail = (
            f"Runtime state: {getattr(health, 'connection_state', 'UNKNOWN')}; "
            f"snapshot age: {'unavailable' if health_age is None else f'{health_age:.1f}s'}; "
            "physical device connected: false."
        )
    add("runtime_health", health_ok, health_detail)

    simulator_only = bool(
        adapter_available
        and getattr(adapter, "execution_mode", None) in {"SIMULATOR_ONLY", "SIMULATOR_ASYNC"}
        and health is not None
        and getattr(health, "evidence_class", None) == "SIMULATED"
        and getattr(health, "physical_device_connected", None) is False
    )
    add("execution_boundary", simulator_only, "This release permits local simulator execution only; physical write access remains disabled.")

    failed = [check for check in checks if check["status"] != "PASS"]
    return {
        "status": "PASS" if not failed else "BLOCKED",
        "can_dispatch": not failed,
        "skill": {
            "id": definition.skill_id,
            "version": definition.version,
            "title": definition.title,
            "required_capabilities": sorted(definition.required_capabilities),
            "execution_scope": definition.execution_scope,
        } if definition else {"id": skill, "version": None, "title": "Unknown skill", "required_capabilities": [], "execution_scope": "UNSUPPORTED"},
        "adapter_capabilities": sorted(adapter_capabilities),
        "checks": checks,
        "failed_checks": [check["key"] for check in failed],
        "evaluated_at": now.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "scope": "LOCAL_SIMULATOR_ONLY",
        "physical_control_enabled": False,
    }
