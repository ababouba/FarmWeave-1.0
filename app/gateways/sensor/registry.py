"""In-process allowlist for explicitly constructed sensor adapters."""
from __future__ import annotations

from typing import Any

from app.gateways.sensor.contracts import SensorAdapter


class SensorAdapterRegistry:
    """Stores trusted adapter instances; metadata never imports executable code."""

    def __init__(self) -> None:
        self._adapters: dict[str, SensorAdapter] = {}

    @staticmethod
    def _validate(adapter: Any) -> None:
        required_text = (
            "adapter_id", "adapter_version", "asset_id", "source_id", "execution_mode",
        )
        required_methods = ("supports_asset", "health_snapshot", "read_observation")
        if any(
            not isinstance(getattr(adapter, name, None), str)
            or not getattr(adapter, name).strip()
            for name in required_text
        ):
            raise TypeError("Sensor adapter is missing required non-empty identity attributes.")
        if any(not callable(getattr(adapter, name, None)) for name in required_methods):
            raise TypeError("Sensor adapter does not implement the required read-only runtime methods.")
        quantities = getattr(adapter, "supported_quantities", None)
        if not isinstance(quantities, (set, frozenset)) or not quantities:
            raise TypeError("Sensor adapter supported_quantities must be a non-empty set or frozenset.")
        if any(not isinstance(item, str) or not item.strip() for item in quantities):
            raise TypeError("Sensor adapter quantities must contain non-empty identifiers.")
        try:
            supports_bound_asset = adapter.supports_asset(adapter.asset_id)
        except Exception as exc:
            raise TypeError("Sensor adapter asset binding check failed.") from exc
        if supports_bound_asset is not True:
            raise TypeError("Sensor adapter must explicitly support its declared asset_id.")

    def register(self, adapter: SensorAdapter) -> None:
        self._validate(adapter)
        adapter_id = adapter.adapter_id.strip()
        if adapter_id in self._adapters:
            raise ValueError(f"Sensor adapter '{adapter_id}' is already registered in this process.")
        self._adapters[adapter_id] = adapter

    def get(self, adapter_id: str) -> SensorAdapter:
        try:
            return self._adapters[adapter_id]
        except KeyError as exc:
            raise KeyError(
                f"Sensor adapter '{adapter_id}' is not present in the in-process allowlist."
            ) from exc

    def describe(self) -> list[dict[str, Any]]:
        """Expose non-secret runtime metadata, never adapter objects or credentials."""
        result: list[dict[str, Any]] = []
        for adapter in sorted(self._adapters.values(), key=lambda item: item.adapter_id):
            is_simulator = adapter.execution_mode.startswith("SIMULATOR")
            result.append({
                "id": adapter.adapter_id,
                "adapter_id": adapter.adapter_id,
                "adapter_version": adapter.adapter_version,
                "version": adapter.adapter_version,
                "asset_id": adapter.asset_id,
                "source_id": adapter.source_id,
                "supported_quantities": sorted(adapter.supported_quantities),
                "execution_mode": adapter.execution_mode,
                "state": "SIMULATOR_ONLY" if is_simulator else "REGISTERED_IN_PROCESS",
                "runtime_status": "REGISTERED_IN_PROCESS",
                "physical_device_connected": False if is_simulator else None,
            })
        return result
