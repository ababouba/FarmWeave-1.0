"""Explicit allowlist for built-in agents; database candidates are never imported."""
from __future__ import annotations

from typing import Any

from app.gateways.agent.nexus_advisor import NexusAdvisoryAgent
from app.gateways.agent.specialists import (
    CapabilityMatcherAgent,
    IndependentCriticAgent,
    InspectionIntentAgent,
    LLMFieldAnalystAgent,
    LLMSafetyChallengerAgent,
    MissionCoordinatorAgent,
    ObservationQualityAgent,
    PolicyGateAgent,
    SensorSemanticsAgent,
)


class AgentRegistry:
    def __init__(self, agents: list[Any] | None = None, model_agents_enabled: bool = False):
        self._agents: dict[str, Any] = {}
        self.model_agents_enabled = bool(model_agents_enabled)
        for agent in agents or []:
            self.register(agent)

    def register(self, agent: Any) -> None:
        required = ("agent_id", "name", "version", "role", "kind", "description", "run")
        if any(not hasattr(agent, item) for item in required):
            raise ValueError("Agent adapter is missing required contract fields.")
        if not str(agent.agent_id).startswith("farmweave.agent."):
            raise ValueError("Built-in agent IDs must use the farmweave.agent namespace.")
        if agent.agent_id in self._agents:
            raise ValueError(f"Duplicate agent ID: {agent.agent_id}")
        self._agents[agent.agent_id] = agent

    def get(self, agent_id: str) -> Any:
        try:
            return self._agents[agent_id]
        except KeyError as exc:
            raise KeyError(f"Agent is not allowlisted: {agent_id}") from exc

    def describe(self) -> list[dict[str, Any]]:
        result = []
        for agent in self._agents.values():
            uses_model_gateway = bool(getattr(agent, "uses_model_gateway", agent.kind == "MODEL_ADVISORY"))
            enabled = bool(getattr(agent, "enabled_by_configuration", (not getattr(agent, "optional", False) or self.model_agents_enabled)))
            is_external = agent.kind == "EXTERNAL_ADVISORY"
            runtime_state = (
                "CONFIGURED_NOT_PROBED" if (uses_model_gateway or is_external) and enabled
                else "DISABLED_BY_CONFIGURATION" if (uses_model_gateway or is_external)
                else "READY"
            )
            result.append({
                "id": agent.agent_id,
                "name": agent.name,
                "version": agent.version,
                "provider": getattr(agent, "provider", "FarmWeave Native" if agent.kind == "DETERMINISTIC" else "Configured Model Gateway"),
                "mode": "MULTI_AGENT" if agent.kind == "DETERMINISTIC" else "EXTERNAL_ADVISORY" if is_external else "MODEL_ADVISORY",
                "role": agent.role,
                "phase": "EXTERNAL_ADVISORY" if is_external else "MODEL_ADVISORY" if uses_model_gateway else "LOCAL_ORCHESTRATION",
                "state": runtime_state,
                "permissions": list(getattr(agent, "required_permissions", ())),
                "authority": "ADVISORY_ONLY",
                "trust_status": "BUILT_IN_CODE" if agent.kind == "DETERMINISTIC" else "UNTRUSTED_EXTERNAL_AGENT" if is_external else "UNTRUSTED_MODEL_OUTPUT",
                # Remote reachability is not implied by environment configuration.
                "connected": not (uses_model_gateway or is_external),
                "execution_enabled": False,
                "description": agent.description,
                "optional": bool(getattr(agent, "optional", False)),
            })
        return result

    def ids(self) -> set[str]:
        return set(self._agents)


def build_builtin_registry(inspection_agent: Any, model_agents_enabled: bool = False, nexus_enabled: bool = False) -> AgentRegistry:
    agents = [
        ObservationQualityAgent(),
        SensorSemanticsAgent(),
        CapabilityMatcherAgent(),
        InspectionIntentAgent(inspection_agent),
        IndependentCriticAgent(),
        LLMFieldAnalystAgent(),
        LLMSafetyChallengerAgent(),
        PolicyGateAgent(),
        MissionCoordinatorAgent(),
    ]
    nexus_agent = NexusAdvisoryAgent()
    nexus_agent.enabled_by_configuration = bool(nexus_enabled)
    agents.append(nexus_agent)
    return AgentRegistry(agents, model_agents_enabled=model_agents_enabled)
