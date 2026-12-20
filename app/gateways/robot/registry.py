"""In-process allowlist for explicitly constructed robot adapters."""
from __future__ import annotations

from typing import Any

from app.gateways.robot.contracts import RobotAdapter


class RobotAdapterRegistry:
    """Stores adapter instances created by application code; never imports modules."""

    def __init__(self) -> None:
        self._adapters: dict[str, RobotAdapter] = {}

    @staticmethod
    def _validate(adapter: Any) -> None:
        required_text = ("adapter_id", "adapter_version", "asset_id", "execution_mode")
        required_methods = ("supports_asset", "health_snapshot", "dispatch")
        if any(not isinstance(getattr(adapter, name, None), str) or not getattr(adapter, name).strip() for name in required_text):
            raise TypeError("Robot adapter is missing required non-empty identity attributes.")
        if any(not callable(getattr(adapter, name, None)) for name in required_methods):
            raise TypeError("Robot adapter does not implement the required runtime methods.")
        if not isinstance(getattr(adapter, "supported_skills", None), (set, frozenset)):
            raise TypeError("Robot adapter supported_skills must be a set or frozenset.")
        if not isinstance(getattr(adapter, "capabilities", None), (set, frozenset)):
            raise TypeError("Robot adapter capabilities must be a set or frozenset.")
        if any(not isinstance(item, str) or not item.strip() for item in adapter.capabilities):
            raise TypeError("Robot adapter capabilities must contain non-empty identifiers.")
        if any(not isinstance(skill, str) or not skill.strip() for skill in adapter.supported_skills):
            raise TypeError("Robot adapter skills must be non-empty text values.")
        if getattr(adapter, "supports_deferred_events", False):
            if not callable(getattr(adapter, "next_execution_event", None)):
                raise TypeError("Deferred-event adapters must implement next_execution_event().")

    def register(self, adapter: RobotAdapter) -> None:
        self._validate(adapter)
        adapter_id = adapter.adapter_id.strip()
        if adapter_id in self._adapters:
            raise ValueError(f"Robot adapter '{adapter_id}' is already registered in this process.")
        self._adapters[adapter_id] = adapter

    def get(self, adapter_id: str) -> RobotAdapter:
        try:
            return self._adapters[adapter_id]
        except KeyError as exc:
            raise KeyError(f"Robot adapter '{adapter_id}' is not present in the in-process allowlist.") from exc

    def describe(self) -> list[dict[str, Any]]:
        """Return safe runtime metadata; never expose adapter objects or credentials."""
        return [
            {
                "adapter_id": adapter.adapter_id,
                "adapter_version": adapter.adapter_version,
                "asset_id": adapter.asset_id,
                "supported_skills": sorted(adapter.supported_skills),
                "capabilities": sorted(adapter.capabilities),
                "execution_mode": adapter.execution_mode,
                "runtime_status": "REGISTERED_IN_PROCESS",
                "physical_device_connected": False if adapter.execution_mode.startswith("SIMULATOR") else None,
            }
            for adapter in sorted(self._adapters.values(), key=lambda item: item.adapter_id)
        ]
