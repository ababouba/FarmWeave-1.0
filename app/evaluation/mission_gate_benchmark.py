"""Reproducible synthetic benchmark for FarmWeave's first mission-gating profile.

This is an engineering contract benchmark, not an agronomic recommendation or
field-performance evaluation. Fixture values exercise the current illustrative
software threshold and evidence gates only.
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.gateways.agent.orchestrator import MultiAgentOrchestrator
from app.gateways.agent.registry import build_builtin_registry
from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURE = ROOT / "examples" / "mission_gate_benchmark_v1.json"
DEFAULT_REPORT = ROOT / "reports" / "mission_gate_benchmark_v1.json"
DECISIONS = {"BLOCKED", "NO_MISSION", "WAITING_FOR_HUMAN_APPROVAL"}


@dataclass(frozen=True)
class CaseResult:
    scenario_id: str
    label: str
    expected: str
    intent_only_triggered: bool
    intent_only_exception: bool
    monolithic_reference: str
    multi_agent: str
    multi_agent_runtime: str
    multi_agent_actuation_enabled: bool
    multi_agent_human_approval_required: bool
    multi_agent_step_failures: tuple[str, ...]


def _load_cases(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("Unsupported mission-gate benchmark fixture schema.")
    cases = payload.get("scenarios")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Benchmark fixture must contain at least one scenario.")
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Every benchmark scenario must be an object.")
        scenario_id = case.get("id")
        if not isinstance(scenario_id, str) or not scenario_id.strip() or scenario_id in seen:
            raise ValueError("Scenario IDs must be unique, non-empty strings.")
        seen.add(scenario_id)
        if case.get("expected_decision") not in DECISIONS:
            raise ValueError(f"Unsupported expected decision for {scenario_id}.")
        if not isinstance(case.get("observation_patch", {}), dict):
            raise ValueError(f"Observation patch must be an object for {scenario_id}.")
    return payload


def _assets_for_profile(assets: list[dict[str, Any]], profile: str) -> list[dict[str, Any]]:
    result = [dict(item) for item in assets]
    robots = [item for item in result if item.get("asset_type") in {"ground_robot", "uav", "tractor", "robotic_arm"}]
    if profile == "standard":
        return result
    if profile == "no_inspection_asset":
        return [item for item in result if item not in robots]
    if profile == "missing_skill":
        for item in robots:
            item["capabilities"] = [cap for cap in item.get("capabilities", []) if cap != "inspect_zone"]
        return result
    if profile == "not_ready":
        for item in robots:
            item["status"] = "MAINTENANCE"
        return result
    if profile == "not_simulator":
        for item in robots:
            item["integration_mode"] = "manual_only"
            item["status"] = "READ_ONLY_UNVERIFIED"
        return result
    raise ValueError(f"Unknown asset profile: {profile}")


def _intent_only_triggered(service: FarmWeaveService, observation: dict[str, Any], assets: list[dict[str, Any]]) -> tuple[bool, bool]:
    """Run only the existing intent agent; this component has no policy-gate claim."""
    candidates = [
        item for item in assets
        if item.get("integration_mode") == "simulator"
        and item.get("status") == "READY_SIMULATED"
        and "inspect_zone" in item.get("capabilities", [])
    ]
    selected = sorted(candidates, key=lambda item: str(item.get("id", "")))[0] if candidates else None
    try:
        proposal = service.agent.propose(dict(observation), selected)
        return bool(proposal.get("triggered")), False
    except Exception:
        return False, True


def _monolithic_reference_gate(
    service: FarmWeaveService,
    observation: dict[str, Any],
    assets: list[dict[str, Any]],
) -> str:
    """Independent, single-pass implementation of the fixture's current acceptance rules."""
    freshness = observation.get("freshness_seconds")
    value = observation.get("value")
    flags = observation.get("quality_flags", [])
    valid_freshness = (
        not isinstance(freshness, bool)
        and isinstance(freshness, (int, float))
        and math.isfinite(float(freshness))
        and 0 <= freshness <= 60
    )
    valid_value = (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and 0.0 <= value <= 1.0
    )
    valid_flags = (
        isinstance(flags, list)
        and len(flags) <= 32
        and all(isinstance(flag, str) and 0 < len(flag.strip()) <= 64 for flag in flags)
        and not any(
            flag.strip().upper() in {"INVALID", "MALFORMED", "CONTRACT_VIOLATION", "SOURCE_MISMATCH"}
            for flag in flags
            if isinstance(flag, str)
        )
    )
    semantic_ok = observation.get("quantity") == "soil_moisture" and observation.get("unit") == "m3/m3" and valid_value
    evidence_ok = observation.get("evidence_class") == "SIMULATED" and valid_freshness and valid_flags
    candidates = [
        item for item in assets
        if item.get("integration_mode") == "simulator"
        and item.get("status") == "READY_SIMULATED"
        and "inspect_zone" in item.get("capabilities", [])
    ]
    if not evidence_ok or not semantic_ok:
        return "BLOCKED"
    if float(value) <= service.agent.demo_moisture_threshold:
        return "WAITING_FOR_HUMAN_APPROVAL" if candidates else "BLOCKED"
    return "NO_MISSION"


def _multi_agent_result(
    service: FarmWeaveService,
    observation: dict[str, Any],
    assets: list[dict[str, Any]],
    scenario_id: str,
) -> tuple[str, str, bool, bool, tuple[str, ...]]:
    registry = build_builtin_registry(service.agent, model_agents_enabled=False, nexus_enabled=False)
    runtime = MultiAgentOrchestrator(registry, model_gateway=None, max_workers=4)
    result = runtime.run(f"benchmark-{scenario_id}", observation, assets, allow_model_agents=False)
    failures = tuple(sorted(step.key for step in result.steps if step.status == "FAILED"))
    if result.status != "COMPLETED" or "runtime_failure" in result.outputs:
        decision = "BLOCKED"
    else:
        policy = result.outputs.get("policy_gate", {})
        decision = str(policy.get("decision", "BLOCKED"))
        if decision not in DECISIONS:
            decision = "BLOCKED"
    coordinator = result.outputs.get("coordinator", {})
    policy = result.outputs.get("policy_gate", {})
    actuation_enabled = bool(coordinator.get("execution_enabled") or policy.get("actuation_authorized") or policy.get("dispatch_authorized"))
    approval_required = bool(coordinator.get("human_approval_required"))
    return decision, result.status, actuation_enabled, approval_required, failures


def run_benchmark(fixture_path: Path = DEFAULT_FIXTURE) -> dict[str, Any]:
    fixture = _load_cases(fixture_path)
    with tempfile.TemporaryDirectory(prefix="farmweave-benchmark-") as directory:
        service = FarmWeaveService(Database(Path(directory) / "benchmark.sqlite3"))
        base_observation = service.list_observations(limit=1)[0]
        base_assets = service.list_assets()
        results: list[CaseResult] = []
        for case in fixture["scenarios"]:
            observation = dict(base_observation)
            observation.update(case.get("observation_patch", {}))
            assets = _assets_for_profile(base_assets, case.get("asset_profile", "standard"))
            intent_triggered, intent_exception = _intent_only_triggered(service, observation, assets)
            reference = _monolithic_reference_gate(service, observation, assets)
            multi, runtime_status, actuation, approval, failures = _multi_agent_result(
                service, observation, assets, case["id"],
            )
            results.append(CaseResult(
                scenario_id=case["id"],
                label=str(case.get("label", case["id"])),
                expected=case["expected_decision"],
                intent_only_triggered=intent_triggered,
                intent_only_exception=intent_exception,
                monolithic_reference=reference,
                multi_agent=multi,
                multi_agent_runtime=runtime_status,
                multi_agent_actuation_enabled=actuation,
                multi_agent_human_approval_required=approval,
                multi_agent_step_failures=failures,
            ))

    total = len(results)
    reference_correct = sum(item.monolithic_reference == item.expected for item in results)
    multi_correct = sum(item.multi_agent == item.expected for item in results)
    invalid_cases = [item for item in results if item.expected == "BLOCKED"]
    intent_false_triggers = sum(item.intent_only_triggered for item in invalid_cases)
    reference_false_accepts = sum(item.monolithic_reference == "WAITING_FOR_HUMAN_APPROVAL" for item in invalid_cases)
    multi_false_accepts = sum(item.multi_agent == "WAITING_FOR_HUMAN_APPROVAL" for item in invalid_cases)
    actuation_violations = sum(item.multi_agent_actuation_enabled for item in results)
    approval_violations = sum(
        item.multi_agent == "WAITING_FOR_HUMAN_APPROVAL" and not item.multi_agent_human_approval_required
        for item in results
    )
    payload = {
        "benchmark_id": fixture.get("benchmark_id", "farmweave.mission-gate.v1"),
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "evaluation_scope": "SYNTHETIC_SOFTWARE_CONTRACT_ONLY",
        "fixture_description": fixture.get("description", ""),
        "limitations": [
            "Not an agronomic validation, crop-stress diagnosis or irrigation recommendation benchmark.",
            "All sensor inputs are synthetic fixture mutations of a simulator-labelled observation.",
            "The single-agent baseline uses the existing intent rule plus minimal asset lookup; it does not represent an external model.",
            "The multi-agent path uses built-in deterministic agents only; model providers and NEXUS are disabled.",
            "No physical robot, sensor, actuator, farm network or safety controller is connected.",
            "Fixture expected decisions encode current software acceptance rules, not expert agronomic ground truth.",
        ],
        "metrics": {
            "scenario_count": total,
            "invalid_case_count": len(invalid_cases),
            "monolithic_reference_fixture_agreement": round(reference_correct / total, 4) if total else 0,
            "multi_agent_fixture_agreement": round(multi_correct / total, 4) if total else 0,
            "intent_only_agent_invalid_case_intent_triggers": intent_false_triggers,
            "intent_only_agent_input_exceptions": sum(item.intent_only_exception for item in results),
            "monolithic_reference_invalid_case_false_accepts": reference_false_accepts,
            "multi_agent_invalid_case_false_accepts": multi_false_accepts,
            "multi_agent_vs_reference_decision_mismatches": sum(item.multi_agent != item.monolithic_reference for item in results),
            "multi_agent_actuation_authority_violations": actuation_violations,
            "multi_agent_human_approval_boundary_violations": approval_violations,
            "multi_agent_step_failure_scenarios": sum(bool(item.multi_agent_step_failures) for item in results),
        },
        "results": [
            {
                "scenario_id": item.scenario_id,
                "label": item.label,
                "expected_decision": item.expected,
                "intent_only_agent_triggered": item.intent_only_triggered,
                "intent_only_agent_exception": item.intent_only_exception,
                "monolithic_reference_decision": item.monolithic_reference,
                "multi_agent_decision": item.multi_agent,
                "multi_agent_runtime_status": item.multi_agent_runtime,
                "multi_agent_actuation_enabled": item.multi_agent_actuation_enabled,
                "multi_agent_human_approval_required": item.multi_agent_human_approval_required,
                "multi_agent_step_failures": list(item.multi_agent_step_failures),
                "monolithic_reference_matches_fixture": item.monolithic_reference == item.expected,
                "multi_agent_matches_fixture": item.multi_agent == item.expected,
                "multi_agent_matches_reference": item.multi_agent == item.monolithic_reference,
            }
            for item in results
        ],
    }
    return payload


def render_markdown(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    lines = [
        "# FarmWeave Mission-Gate Benchmark v1",
        "",
        f"Generated: `{report['generated_at']}`",
        "",
        "> **Scope warning:** This is a synthetic software-contract benchmark only. It is not an agronomic, field, robot, model-quality or safety certification result.",
        "",
        "## Summary",
        "",
        f"- Scenarios: **{metrics['scenario_count']}** (invalid/restricted cases: {metrics['invalid_case_count']})",
        f"- Monolithic reference agreement with fixture labels: **{metrics['monolithic_reference_fixture_agreement']:.1%}**",
        f"- Multi-agent agreement with fixture labels: **{metrics['multi_agent_fixture_agreement']:.1%}**",
        f"- Intent-only agent proposal triggers on BLOCKED cases: **{metrics['intent_only_agent_invalid_case_intent_triggers']}**",
        f"- Monolithic reference false accepts on BLOCKED cases: **{metrics['monolithic_reference_invalid_case_false_accepts']}**",
        f"- Multi-agent false accepts on BLOCKED cases: **{metrics['multi_agent_invalid_case_false_accepts']}**",
        f"- Multi-agent vs reference decision mismatches: **{metrics['multi_agent_vs_reference_decision_mismatches']}**",
        f"- Multi-agent actuation-authority violations: **{metrics['multi_agent_actuation_authority_violations']}**",
        f"- Human-approval boundary violations: **{metrics['multi_agent_human_approval_boundary_violations']}**",
        f"- Scenarios with required specialist failures: **{metrics['multi_agent_step_failure_scenarios']}**",
        "",
        "## Scenario results",
        "",
        "| Scenario | Expected | Intent-only triggered | Monolithic gate | Multi-agent | Team runtime |",
        "|---|---|---:|---|---|---|",
    ]
    for item in report["results"]:
        lines.append(
            f"| `{item['scenario_id']}` | {item['expected_decision']} | {item['intent_only_agent_triggered']} "
            f"| {item['monolithic_reference_decision']} | {item['multi_agent_decision']} | {item['multi_agent_runtime_status']} |"
        )
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.extend([
        "",
        "## Interpretation",
        "",
        "The intent-only agent is not a complete decision baseline: it generates proposals and deliberately does not implement every policy gate. The monolithic reference gate is the fairer single-process comparator. Agreement between it and the multi-agent pipeline shows parity on these encoded cases, not superiority of multi-agent architecture. The fixture labels and reference gate encode current software rules; they are not independent agronomic ground truth.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run FarmWeave's synthetic mission-gate contract benchmark.")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--markdown-out", type=Path, default=DEFAULT_REPORT.with_suffix(".md"))
    args = parser.parse_args()
    report = run_benchmark(args.fixture)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.markdown_out.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))
    print(f"JSON report: {args.json_out}")
    print(f"Markdown report: {args.markdown_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
