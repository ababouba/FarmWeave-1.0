"""Bounded reference-robot simulator. It never controls physical hardware."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.gateways.robot.contracts import RobotDispatchResult, RobotHealthSnapshot


# Backward-compatible name for callers that explicitly distinguish the simulator.
SimulatedDispatchResult = RobotDispatchResult


class SimulatedInspectionRobot:
    adapter_id = "adapter-sim-inspection-v1"
    adapter_version = "0.1.0"
    asset_id = "UGV-SIM-001"
    supported_skills = {"inspect_zone"}
    capabilities = {
        "farmweave.simulation.visual_inspection",
        "farmweave.simulation.zone_navigation",
    }
    execution_mode = "SIMULATOR_ASYNC"
    supports_deferred_events = True

    def supports_asset(self, asset_id: str) -> bool:
        return asset_id == self.asset_id

    def health_snapshot(self, asset_id: str) -> RobotHealthSnapshot:
        if not self.supports_asset(asset_id):
            raise ValueError("The reference simulator is bound only to its seeded simulator asset.")
        observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        return RobotHealthSnapshot(
            adapter_id=self.adapter_id,
            asset_id=asset_id,
            connection_state="SIMULATOR_READY",
            observed_at=observed_at,
            evidence_class="SIMULATED",
            physical_device_connected=False,
            details={"runtime": "in-process", "physical_hardware": False},
        )

    def dispatch(self, command_id: str, skill: str, parameters: dict[str, Any]) -> SimulatedDispatchResult:
        """Accept a simulated command; execution events arrive separately."""
        if skill not in self.supported_skills:
            raise ValueError(f"Simulated robot does not support skill '{skill}'.")
        return SimulatedDispatchResult(
            acknowledgement_id=f"ack-{uuid4().hex[:12]}",
            acknowledgement_state="ACCEPTED",
            acknowledgement_source=self.adapter_id,
            acknowledgement_details={
                "command_id": command_id,
                "skill": skill,
                "simulator": True,
                "execution_delivery": "DEFERRED_SIMULATED_EVENTS",
                "message": "Task accepted by the reference simulator; no physical robot was contacted.",
            },
            execution_events=[],
        )

    def next_execution_event(
        self, command_id: str, skill: str, parameters: dict[str, Any], sequence_no: int,
        command_created_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Return one deterministic step for the local async simulator only."""
        if skill not in self.supported_skills:
            raise ValueError(f"Simulated robot does not support skill '{skill}'.")
        if command_created_at:
            base_time = datetime.fromisoformat(command_created_at.replace("Z", "+00:00"))
            if base_time.tzinfo is None or base_time.utcoffset() is None:
                raise ValueError("The simulator command clock must include a timezone.")
        else:
            base_time = datetime.now(timezone.utc)
        event_time = (base_time + timedelta(seconds=sequence_no)).astimezone(timezone.utc)
        now = event_time.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        if sequence_no == 1:
            state = "RUNNING"
            payload = {"phase": "inspection_started", "simulated": True, "simulator_clock": "command_relative"}
        elif sequence_no == 2:
            state = "COMPLETED"
            payload = {
                "phase": "inspection_finished",
                "simulated": True,
                "simulator_clock": "command_relative",
                "result": "Inspection route completed in the simulator.",
                "parameters": parameters,
            }
        else:
            return None
        return {
            "id": f"{command_id}-event-{sequence_no}",
            "sequence_no": sequence_no,
            "state": state,
            "occurred_at": now,
            "payload": payload,
        }
