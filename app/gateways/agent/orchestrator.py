"""Bounded dependency-graph executor for a local multi-agent team.

Only explicitly allowlisted, application-constructed agents can run. A wave of
independent specialists may execute concurrently; committed mission state is
still owned by FarmWeaveService, not by the agents or this runtime.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from app.gateways.agent.contracts import (
    AgentContext,
    AgentOrchestrationResult,
    AgentRuntimeError,
    AgentStepResult,
    AgentTaskSpec,
)
from app.gateways.agent.registry import AgentRegistry


ORCHESTRATION_VERSION = "1.0.0"


_FORBIDDEN_ACTION_KEYS = {
    "command", "commands", "tool_call", "tool_calls", "dispatch_request",
    "actuator_command", "actuator_commands", "write_operation",
}


def _sanitize_advisory_value(value: Any, path: str = "") -> tuple[Any, list[str]]:
    """Remove action-shaped fields from artifacts before they are persisted or shown."""
    removed: list[str] = []
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            if key_text.strip().lower() in _FORBIDDEN_ACTION_KEYS:
                removed.append(child_path)
                continue
            clean_item, child_removed = _sanitize_advisory_value(item, child_path)
            clean[key_text] = clean_item
            removed.extend(child_removed)
        return clean, removed
    if isinstance(value, list):
        clean_list = []
        for index, item in enumerate(value):
            clean_item, child_removed = _sanitize_advisory_value(item, f"{path}[{index}]")
            clean_list.append(clean_item)
            removed.extend(child_removed)
        return clean_list, removed
    return value, removed


class MultiAgentOrchestrator:
    def __init__(self, registry: AgentRegistry, model_gateway: Any | None = None, max_workers: int = 4):
        self.registry = registry
        self.model_gateway = model_gateway
        self.max_workers = max(1, min(int(max_workers), 8))

    def task_plan(self) -> tuple[AgentTaskSpec, ...]:
        return (
            AgentTaskSpec("evidence_quality", "farmweave.agent.observation-quality"),
            AgentTaskSpec("sensor_semantics", "farmweave.agent.sensor-semantics"),
            AgentTaskSpec("capability_match", "farmweave.agent.capability-matcher"),
            AgentTaskSpec(
                "inspection_intent", "farmweave.agent.inspection-intent",
                ("evidence_quality", "sensor_semantics", "capability_match"),
            ),
            AgentTaskSpec(
                "independent_critic", "farmweave.agent.independent-critic",
                ("evidence_quality", "sensor_semantics", "capability_match", "inspection_intent"),
            ),
            AgentTaskSpec(
                "llm_field_analyst", "farmweave.agent.llm-field-analyst",
                ("evidence_quality", "sensor_semantics", "independent_critic"), required=False,
            ),
            AgentTaskSpec(
                "llm_challenger", "farmweave.agent.llm-challenger",
                ("inspection_intent", "independent_critic"), required=False,
            ),
            AgentTaskSpec(
                "nexus_advisor", "farmweave.agent.nexus-advisor",
                ("evidence_quality", "sensor_semantics", "capability_match", "inspection_intent", "independent_critic"), required=False,
            ),
            AgentTaskSpec(
                "policy_gate", "farmweave.agent.policy-gate",
                (
                    "evidence_quality", "sensor_semantics", "capability_match",
                    "inspection_intent", "independent_critic", "llm_field_analyst", "llm_challenger", "nexus_advisor",
                ),
            ),
            AgentTaskSpec("coordinator", "farmweave.agent.mission-coordinator", ("policy_gate", "inspection_intent")),
        )

    @staticmethod
    def _public_outputs(outputs: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {key: dict(value) for key, value in outputs.items()}

    def run(
        self,
        run_id: str,
        observation: dict[str, Any],
        assets: list[dict[str, Any]],
        *,
        allow_model_agents: bool = False,
        on_started: Callable[[AgentTaskSpec, Any], None] | None = None,
        on_completed: Callable[[AgentStepResult], None] | None = None,
    ) -> AgentOrchestrationResult:
        plan = self.task_plan()
        planned_keys = {item.key for item in plan}
        for task in plan:
            unknown = set(task.depends_on) - planned_keys
            if unknown:
                raise AgentRuntimeError(f"Task {task.key} depends on unknown steps: {sorted(unknown)}")
            self.registry.get(task.agent_id)

        pending = {item.key: item for item in plan}
        outputs: dict[str, dict[str, Any]] = {}
        results: dict[str, AgentStepResult] = {}
        ordered_steps: list[AgentStepResult] = []

        while pending:
            ready = [task for task in plan if task.key in pending and set(task.depends_on).issubset(results)]
            if not ready:
                raise AgentRuntimeError("Agent task graph contains a cycle or an unsatisfied dependency.")

            runnable = []
            for task in ready:
                agent = self.registry.get(task.agent_id)
                uses_model_gateway = bool(getattr(agent, "uses_model_gateway", getattr(agent, "kind", "DETERMINISTIC") == "MODEL_ADVISORY"))
                enabled_by_configuration = bool(getattr(agent, "enabled_by_configuration", not getattr(agent, "optional", False) or allow_model_agents))
                if getattr(agent, "optional", False) and not enabled_by_configuration:
                    skipped = AgentStepResult(
                        key=task.key, agent_id=task.agent_id, role=agent.role, status="SKIPPED",
                        output={"reason": "Optional specialist is disabled by server configuration.", "authority": "ADVISORY_ONLY"},
                    )
                    results[task.key] = skipped
                    outputs[task.key] = {
                        "status": "SKIPPED",
                        "reason": "Optional specialist is disabled by server configuration.",
                        "authority": "ADVISORY_ONLY",
                    }
                    ordered_steps.append(skipped)
                    pending.pop(task.key)
                    if on_completed:
                        on_completed(skipped)
                elif uses_model_gateway and self.model_gateway is None:
                    skipped = AgentStepResult(
                        key=task.key, agent_id=task.agent_id, role=agent.role, status="SKIPPED",
                        output={"reason": "No model gateway is available.", "authority": "ADVISORY_ONLY"},
                    )
                    results[task.key] = skipped
                    outputs[task.key] = {
                        "status": "SKIPPED",
                        "reason": "No model gateway is available.",
                        "authority": "ADVISORY_ONLY",
                    }
                    ordered_steps.append(skipped)
                    pending.pop(task.key)
                    if on_completed:
                        on_completed(skipped)
                else:
                    runnable.append(task)

            if not runnable:
                continue

            futures = {}
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(runnable)), thread_name_prefix="fw-agent") as pool:
                for task in runnable:
                    agent = self.registry.get(task.agent_id)
                    # Resolve the execution dependency for this specific task.
                    # Do not reuse the last value from the preceding readiness scan:
                    # NEXUS is external and has no local ModelGateway, while the
                    # two optional FarmWeave reviewers must receive that gateway.
                    uses_model_gateway = bool(getattr(agent, "uses_model_gateway", getattr(agent, "kind", "DETERMINISTIC") == "MODEL_ADVISORY"))
                    # Each specialist sees only its declared direct dependencies.
                    # This keeps the blackboard bounded and prevents accidental
                    # cross-talk between independent reviewer branches.
                    prior = {key: dict(outputs[key]) for key in task.depends_on if key in outputs}
                    context = AgentContext(
                        run_id=run_id,
                        observation=dict(observation),
                        assets=tuple(dict(item) for item in assets),
                        prior_outputs=prior,
                        model_gateway=self.model_gateway if uses_model_gateway else None,
                    )
                    if on_started:
                        on_started(task, agent)
                    started = time.perf_counter()
                    futures[pool.submit(agent.run, context)] = (task, agent, started)

                completed_batch: list[AgentStepResult] = []
                for future in as_completed(futures):
                    task, agent, started = futures[future]
                    elapsed = max(0, int((time.perf_counter() - started) * 1000))
                    try:
                        output = future.result()
                        if not isinstance(output, dict):
                            raise TypeError("Agent output must be a JSON object.")
                        output = dict(output)
                        output, removed_action_fields = _sanitize_advisory_value(output)
                        if removed_action_fields:
                            output["rejected_action_fields"] = removed_action_fields[:30]
                        # Enforce the trust and authority envelope centrally, not by model prompt alone.
                        output["agent_id"] = task.agent_id
                        output["role"] = agent.role
                        output["authority"] = "ADVISORY_ONLY"
                        output["execution_enabled"] = False
                        # Persisted artifacts must be bounded, finite JSON.
                        serialized_output = json.dumps(output, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                        if len(serialized_output.encode("utf-8")) > 262144:
                            raise ValueError("Agent artifact exceeded the 256 KiB size limit.")
                        status = "COMPLETED"
                        step_result = AgentStepResult(task.key, task.agent_id, agent.role, status, output, duration_ms=elapsed)
                    except Exception as exc:
                        step_result = AgentStepResult(
                            task.key, task.agent_id, agent.role, "FAILED",
                            {"authority": "ADVISORY_ONLY", "execution_enabled": False},
                            error_code=type(exc).__name__,
                            error_message=str(exc)[:300],
                            duration_ms=elapsed,
                        )
                    completed_batch.append(step_result)

            # Persist outputs in a stable plan order, independent of thread completion order.
            by_key = {item.key: item for item in completed_batch}
            for task in runnable:
                step_result = by_key[task.key]
                results[task.key] = step_result
                if step_result.status == "COMPLETED":
                    outputs[task.key] = dict(step_result.output)
                else:
                    outputs[task.key] = {
                        "status": "FAILED", "error_code": step_result.error_code,
                        "error_message": step_result.error_message, "authority": "ADVISORY_ONLY",
                    }
                ordered_steps.append(step_result)
                pending.pop(task.key)
                if on_completed:
                    on_completed(step_result)

        failed_required = [
            item for item in ordered_steps
            if item.status == "FAILED" and next(task for task in plan if task.key == item.key).required
        ]
        status = "COMPLETED" if not failed_required else "DEGRADED_BLOCKED"
        if failed_required:
            outputs["runtime_failure"] = {
                "status": "BLOCKED",
                "failed_steps": [item.key for item in failed_required],
                "reason": "One or more required deterministic agents failed; mission creation must fail closed.",
            }
        return AgentOrchestrationResult(
            run_id=run_id,
            status=status,
            outputs=self._public_outputs(outputs),
            steps=tuple(ordered_steps),
            plan=plan,
        )
