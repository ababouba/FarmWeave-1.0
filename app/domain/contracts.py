"""Typed domain contract helpers used by services and gateways."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ObservationEnvelope:
    observation_id: str
    source_id: str
    asset_id: str
    observed_at: str
    received_at: str
    quantity: str
    value: float
    unit: str
    location: dict[str, Any] | None = None
    calibration_ref: str | None = None
    quality_flags: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)
    schema_version: str = "1.0.0"
    evidence_class: str = "SIMULATED"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentProposal:
    proposal_id: str
    agent_id: str
    observation_id: str
    mission_id: str
    recommended_skill: str
    target_asset_id: str | None
    rationale: str
    authority: str = "ADVISORY_ONLY"
    requires_human_approval: bool = True
    evidence_class: str = "SIMULATED"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
