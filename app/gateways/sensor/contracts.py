"""Typed runtime boundary for explicitly installed sensor adapters.

The contract describes read-only observation acquisition. It intentionally has
no actuation method and carries evidence labels rather than asserting device
identity or calibration validity.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from app.domain.contracts import ObservationEnvelope


@dataclass(frozen=True)
class SensorHealthSnapshot:
    adapter_id: str
    adapter_version: str
    asset_id: str
    connection_state: str
    observed_at: str
    evidence_class: str
    physical_device_connected: bool | None
    details: dict[str, Any]


@runtime_checkable
class SensorAdapter(Protocol):
    """A read-only sensor adapter bound to known asset/source identities."""

    adapter_id: str
    adapter_version: str
    asset_id: str
    source_id: str
    supported_quantities: set[str]
    execution_mode: str

    def supports_asset(self, asset_id: str) -> bool:
        """Return true only for the asset this adapter is configured to read."""
        ...

    def health_snapshot(self, asset_id: str) -> SensorHealthSnapshot:
        """Return a timestamped, provenance-labelled health snapshot."""
        ...

    def read_observation(self) -> ObservationEnvelope:
        """Read one observation; implementations must never actuate equipment."""
        ...
