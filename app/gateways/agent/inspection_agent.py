"""Built-in deterministic inspection agent; produces proposals only."""
from __future__ import annotations

import math
from typing import Any
from uuid import uuid4


class InspectionAgent:
    agent_id = "farmweave.inspection-agent"
    name = "Field Inspection Agent"
    version = "0.1.0"
    mode = "NATIVE_DETERMINISTIC"

    # Demonstration-only threshold. It is not an agronomic recommendation.
    demo_moisture_threshold = 0.25

    def propose(self, observation: dict[str, Any], asset: dict[str, Any] | None) -> dict[str, Any]:
        if observation.get("quantity") != "soil_moisture":
            return {
                "triggered": False,
                "reason": "This demonstration agent currently accepts soil_moisture observations only.",
                "proposal_id": f"proposal-{uuid4().hex[:12]}",
            }
        if observation.get("evidence_class") != "SIMULATED":
            return {
                "triggered": False,
                "reason": "The first build increment is restricted to labelled simulator observations.",
                "proposal_id": f"proposal-{uuid4().hex[:12]}",
            }

        # Treat incoming observation fields as untrusted data. A string such as
        # "0.21", bool, NaN, infinity, or a negative freshness must not crash
        # the required intent agent or be silently coerced into a proposal.
        freshness = observation.get("freshness_seconds")
        freshness_is_numeric = (
            not isinstance(freshness, bool)
            and isinstance(freshness, (int, float))
            and (isinstance(freshness, int) or math.isfinite(freshness))
        )
        if not freshness_is_numeric:
            freshness_reason = "The observation freshness metadata is missing or invalid."
        elif freshness > 60:
            freshness_reason = "The observation is stale for this demonstration workflow."
        elif freshness < 0:
            freshness_reason = "The observation freshness cannot be negative."
        else:
            freshness_reason = None
        if freshness_reason:
            return {
                "triggered": False,
                "reason": freshness_reason,
                "proposal_id": f"proposal-{uuid4().hex[:12]}",
            }

        raw_value = observation.get("value")
        raw_value_is_numeric = (
            not isinstance(raw_value, bool)
            and isinstance(raw_value, (int, float))
            and (isinstance(raw_value, int) or math.isfinite(raw_value))
        )
        raw_value_in_domain = raw_value_is_numeric and 0.0 <= raw_value <= 1.0
        if not raw_value_in_domain:
            return {
                "triggered": False,
                "reason": "The observation value is not a finite numeric value in the supported normalized domain.",
                "proposal_id": f"proposal-{uuid4().hex[:12]}",
            }

        # Convert only after domain validation; arbitrary-precision integers
        # outside [0, 1] are rejected without a potentially overflowing cast.
        value = float(raw_value)
        triggered = value <= self.demo_moisture_threshold
        has_skill = bool(asset and "inspect_zone" in asset.get("capabilities", []))
        if not triggered:
            reason = (
                f"The demo rule did not trigger: {value:.2f} m3/m3 is above its illustrative "
                f"threshold of {self.demo_moisture_threshold:.2f} m3/m3."
            )
        elif not has_skill:
            reason = "The demo rule triggered, but no registered asset declares the inspect_zone skill."
        else:
            reason = (
                f"The simulated reading ({value:.2f} m3/m3) is at or below the demo threshold "
                f"({self.demo_moisture_threshold:.2f} m3/m3). Propose a bounded visual inspection only."
            )

        return {
            "proposal_id": f"proposal-{uuid4().hex[:12]}",
            "agent_id": self.agent_id,
            "triggered": triggered,
            "requires_human_approval": True,
            "authority": "ADVISORY_ONLY",
            "recommended_skill": "inspect_zone" if triggered and has_skill else None,
            "target_asset_id": asset["id"] if triggered and has_skill else None,
            "reason": reason,
            "rule": {
                "id": "demo.soil-moisture-inspection.v1",
                "threshold": self.demo_moisture_threshold,
                "warning": "Illustrative software test rule only; not agronomic advice or a control setpoint.",
            },
            "evidence_class": "SIMULATED",
        }
