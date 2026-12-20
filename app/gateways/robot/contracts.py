"""Typed runtime boundary shared by statically registered robot adapters.

This module defines interfaces, not transport implementations. Adapters are
constructed by trusted application code and registered explicitly; database
metadata and user-provided packages are never imported as executable plugins.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class RobotHealthSnapshot:
    adapter_id: str
    asset_id: str
    connection_state: str
    observed_at: str
    evidence_class: str
    physical_device_connected: bool
    details: dict[str, Any]


@dataclass(frozen=True)
class RobotDispatchResult:
    acknowledgement_id: str
    acknowledgement_state: str
    acknowledgement_source: str
    acknowledgement_details: dict[str, Any]
    execution_events: list[dict[str, Any]]


@runtime_checkable
class RobotAdapter(Protocol):
    """Structural contract for an adapter explicitly installed in this process."""

    adapter_id: str
    adapter_version: str
    asset_id: str
    supported_skills: set[str]
    capabilities: set[str]
    execution_mode: str

    def supports_asset(self, asset_id: str) -> bool:
        """Return true only for a device identity handled by this adapter."""
        ...

    def health_snapshot(self, asset_id: str) -> RobotHealthSnapshot:
        """Return a timestamped, provenance-labelled adapter/device snapshot."""
        ...

    def dispatch(self, command_id: str, skill: str, parameters: dict[str, Any]) -> RobotDispatchResult:
        """Dispatch a bounded task through the adapter's native implementation."""
        ...
