"""Typed contracts for FarmWeave's provider-neutral multi-agent runtime.

Agent outputs are advisory artifacts. They never mutate mission, command or
robot state directly; the service layer validates and commits approved results.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class AgentContext:
    run_id: str
    observation: Mapping[str, Any]
    assets: tuple[Mapping[str, Any], ...]
    prior_outputs: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    model_gateway: Any | None = None


class AgentAdapter(Protocol):
    agent_id: str
    name: str
    version: str
    role: str
    kind: str
    description: str
    required_permissions: tuple[str, ...]
    optional: bool

    def run(self, context: AgentContext) -> dict[str, Any]:
        """Return a JSON-serialisable advisory artifact; never perform actuation."""


@dataclass(frozen=True)
class AgentTaskSpec:
    key: str
    agent_id: str
    depends_on: tuple[str, ...] = ()
    required: bool = True


@dataclass(frozen=True)
class AgentStepResult:
    key: str
    agent_id: str
    role: str
    status: str
    output: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    duration_ms: int = 0


@dataclass(frozen=True)
class AgentOrchestrationResult:
    run_id: str
    status: str
    outputs: Mapping[str, Mapping[str, Any]]
    steps: tuple[AgentStepResult, ...]
    plan: tuple[AgentTaskSpec, ...]


class AgentRuntimeError(RuntimeError):
    """Raised when the orchestration graph itself is invalid or cannot progress."""
