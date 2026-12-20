"""Versioned local capability and skill catalog.

Only code-reviewed definitions are executable in this release. External agent
or adapter declarations are metadata until accepted and backed by an installed
runtime implementation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CapabilityDefinition:
    capability_id: str
    version: str
    title: str
    description: str
    evidence_class: str
    execution_scope: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SkillDefinition:
    skill_id: str
    version: str
    title: str
    description: str
    allowed_evidence_classes: frozenset[str]
    max_observation_age_seconds: int
    parameter_mode: str
    required_capabilities: frozenset[str]
    supported_asset_types: frozenset[str]
    execution_scope: str

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["allowed_evidence_classes"] = sorted(self.allowed_evidence_classes)
        result["required_capabilities"] = sorted(self.required_capabilities)
        result["supported_asset_types"] = sorted(self.supported_asset_types)
        return result


CAPABILITIES: dict[str, CapabilityDefinition] = {
    "farmweave.simulation.visual_inspection": CapabilityDefinition(
        capability_id="farmweave.simulation.visual_inspection",
        version="1.0.0",
        title="Simulated visual inspection",
        description="Reference-simulator capability for the bounded inspect_zone demonstration; not a physical camera or vision driver.",
        evidence_class="SIMULATED",
        execution_scope="LOCAL_SIMULATOR_ONLY",
    ),
    "farmweave.simulation.zone_navigation": CapabilityDefinition(
        capability_id="farmweave.simulation.zone_navigation",
        version="1.0.0",
        title="Simulated zone navigation",
        description="Reference-simulator capability to represent moving between named demo zones; not a navigation stack or motion controller.",
        evidence_class="SIMULATED",
        execution_scope="LOCAL_SIMULATOR_ONLY",
    ),
}


SKILLS: dict[str, SkillDefinition] = {
    "inspect_zone": SkillDefinition(
        skill_id="inspect_zone",
        version="1.0.0",
        title="Bounded zone inspection (simulator)",
        description="A demonstration task that records a simulated inspection outcome for one named zone.",
        allowed_evidence_classes=frozenset({"SIMULATED"}),
        max_observation_age_seconds=60,
        parameter_mode="SIMULATED",
        required_capabilities=frozenset({
            "farmweave.simulation.visual_inspection",
            "farmweave.simulation.zone_navigation",
        }),
        supported_asset_types=frozenset({"ground_robot"}),
        execution_scope="LOCAL_SIMULATOR_ONLY",
    ),
}


def capability_catalog() -> dict[str, Any]:
    return {
        "definitions": [CAPABILITIES[key].to_dict() for key in sorted(CAPABILITIES)],
        "scope": "LOCAL_SIMULATOR_ONLY",
        "physical_control_enabled": False,
    }


def skill_catalog() -> dict[str, Any]:
    return {
        "definitions": [SKILLS[key].to_dict() for key in sorted(SKILLS)],
        "scope": "LOCAL_SIMULATOR_ONLY",
        "physical_control_enabled": False,
    }


def validate_skill_parameters(skill_id: str, parameters: Any) -> tuple[bool, str]:
    definition = SKILLS.get(skill_id)
    if definition is None:
        return False, "The requested skill is not in the trusted local skill catalog."
    if not isinstance(parameters, dict):
        return False, "Skill parameters must be a JSON object."
    if skill_id == "inspect_zone":
        if set(parameters) != {"zone", "mode"}:
            return False, "inspect_zone accepts exactly the zone and mode parameters."
        zone = parameters.get("zone")
        mode = parameters.get("mode")
        if not isinstance(zone, str) or not zone.strip() or len(zone.strip()) > 120:
            return False, "The inspection zone must be non-empty text up to 120 characters."
        if any(ord(char) < 32 for char in zone):
            return False, "The inspection zone contains control characters."
        if mode != definition.parameter_mode:
            return False, "This build only permits the explicitly simulated inspection mode."
        return True, "Skill parameters match the trusted versioned local contract."
    return False, "No trusted parameter validator is installed for this skill."
