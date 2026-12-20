"""Deterministic sensor adapter used only for local demonstrations."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.domain.contracts import ObservationEnvelope
from app.gateways.sensor.contracts import SensorHealthSnapshot


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class SimulatedSoilSensor:
    """Reference read-only implementation of the SensorAdapter contract."""

    asset_id = "SENSOR-SIM-001"
    source_id = "soil-moisture-simulator-v1"
    adapter_id = "sim.sensor.soil-moisture.v1"
    adapter_version = "0.2.0"
    execution_mode = "SIMULATOR_READ_ONLY"
    supported_quantities = frozenset({"soil_moisture"})

    def supports_asset(self, asset_id: str) -> bool:
        return asset_id == self.asset_id

    def health_snapshot(self, asset_id: str) -> SensorHealthSnapshot:
        if not self.supports_asset(asset_id):
            raise ValueError("This simulator is bound only to SENSOR-SIM-001.")
        return SensorHealthSnapshot(
            adapter_id=self.adapter_id,
            adapter_version=self.adapter_version,
            asset_id=self.asset_id,
            connection_state="SIMULATOR_READY",
            observed_at=_utc_now(),
            evidence_class="SIMULATED",
            physical_device_connected=False,
            details={"mode": "SIMULATED", "transport": "IN_PROCESS"},
        )

    def read_observation(self) -> ObservationEnvelope:
        return self.sample(0.21)

    def sample(self, value: float = 0.21) -> ObservationEnvelope:
        """Simulator-only helper retained for deterministic test fixtures."""
        now = _utc_now()
        return ObservationEnvelope(
            observation_id=f"obs-{uuid4().hex[:12]}",
            source_id=self.source_id,
            asset_id=self.asset_id,
            observed_at=now,
            received_at=now,
            quantity="soil_moisture",
            value=round(float(value), 3),
            unit="m3/m3",
            location={"frame": "farm-demo-map", "zone": "Field A / Bed 03"},
            calibration_ref=None,
            quality_flags=["SCHEMA_VALID", "SIMULATED_SOURCE", "CALIBRATION_NOT_SUPPLIED"],
            provenance={
                "driver": self.adapter_id,
                "version": self.adapter_version,
                "mode": "SIMULATED",
            },
            schema_version="1.0.0",
            evidence_class="SIMULATED",
        )
