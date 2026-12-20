import unittest
from datetime import datetime, timezone

from app.domain.contracts import ObservationEnvelope
from app.gateways.sensor.conformance import run_sensor_adapter_conformance
from app.gateways.sensor.contracts import SensorHealthSnapshot
from app.gateways.sensor.registry import SensorAdapterRegistry
from app.gateways.sensor.simulator import SimulatedSoilSensor


class SensorAdapterRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = SensorAdapterRegistry()
        self.simulator = SimulatedSoilSensor()

    def test_register_and_describe_explicitly_constructed_simulator(self):
        self.registry.register(self.simulator)
        self.assertIs(self.registry.get(self.simulator.adapter_id), self.simulator)
        descriptor = self.registry.describe()[0]
        self.assertEqual(descriptor["runtime_status"], "REGISTERED_IN_PROCESS")
        self.assertEqual(descriptor["state"], "SIMULATOR_ONLY")
        self.assertEqual(descriptor["execution_mode"], "SIMULATOR_READ_ONLY")
        self.assertEqual(descriptor["supported_quantities"], ["soil_moisture"])
        self.assertFalse(descriptor["physical_device_connected"])
        self.assertNotIn("credentials", descriptor)

    def test_duplicate_adapter_identity_is_rejected(self):
        self.registry.register(self.simulator)
        with self.assertRaises(ValueError):
            self.registry.register(SimulatedSoilSensor())

    def test_missing_runtime_adapter_is_not_loaded_by_metadata_lookup(self):
        with self.assertRaises(KeyError):
            self.registry.get("candidate-from-database")
        self.assertEqual(self.registry.describe(), [])

    def test_registry_rejects_adapter_without_read_contract(self):
        class IncompleteSensor:
            adapter_id = "incomplete"
            adapter_version = "1"
            asset_id = "S-1"
            source_id = "src-1"
            execution_mode = "READ_ONLY"
            supported_quantities = {"temperature"}

            def supports_asset(self, asset_id):
                return asset_id == self.asset_id

            def health_snapshot(self, asset_id):
                return None

        with self.assertRaises(TypeError):
            self.registry.register(IncompleteSensor())

    def test_simulator_is_bound_only_to_its_seeded_sensor_asset(self):
        self.assertTrue(self.simulator.supports_asset("SENSOR-SIM-001"))
        self.assertFalse(self.simulator.supports_asset("USER-REGISTERED-SENSOR"))
        with self.assertRaises(ValueError):
            self.simulator.health_snapshot("USER-REGISTERED-SENSOR")

    def test_simulator_conformance_passes_without_reading_or_actuation(self):
        result = run_sensor_adapter_conformance(self.simulator)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["checks_passed"], result["checks_total"])
        self.assertFalse(result["read_invoked"])
        self.assertEqual(result["read_probe"]["status"], "NOT_RUN")
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["physical_device_verified"])
        self.assertFalse(result["calibration_verified"])
        self.assertFalse(result["actuation_method_defined_by_contract"])

    def test_opt_in_simulator_read_probe_validates_observation_envelope(self):
        result = run_sensor_adapter_conformance(self.simulator, probe_read=True)
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["read_invoked"])
        self.assertEqual(result["read_probe"]["status"], "PASS")
        self.assertIn("observation_shape", [item["key"] for item in result["checks"]])

    def test_non_simulator_cannot_self_assert_verified_physical_identity(self):
        class UnverifiedBridge:
            adapter_id = "bridge.sensor.test"
            adapter_version = "0.1"
            asset_id = "SENSOR-EXT-1"
            source_id = "bridge-source-1"
            supported_quantities = {"temperature"}
            execution_mode = "EXTERNAL_READ_ONLY"

            def supports_asset(self, asset_id):
                return asset_id == self.asset_id

            def health_snapshot(self, asset_id):
                return SensorHealthSnapshot(
                    adapter_id=self.adapter_id,
                    adapter_version=self.adapter_version,
                    asset_id=self.asset_id,
                    connection_state="CONNECTED",
                    observed_at=datetime.now(timezone.utc).isoformat(),
                    evidence_class="EXTERNAL_REPORTED",
                    physical_device_connected=True,
                    details={},
                )

            def read_observation(self):
                now = datetime.now(timezone.utc).isoformat()
                return ObservationEnvelope(
                    observation_id="obs-test", source_id=self.source_id, asset_id=self.asset_id,
                    observed_at=now, received_at=now, quantity="temperature", value=20.0,
                    unit="Cel", schema_version="1.0.0", evidence_class="EXTERNAL_REPORTED",
                )

        result = run_sensor_adapter_conformance(UnverifiedBridge())
        self.assertEqual(result["status"], "FAIL")
        evidence = next(item for item in result["checks"] if item["key"] == "evidence_boundary")
        self.assertEqual(evidence["status"], "FAIL")
        self.assertFalse(result["physical_device_verified"])

    def test_read_probe_rejects_wrong_source_and_non_finite_value(self):
        class BadReadingSensor(SimulatedSoilSensor):
            def read_observation(self):
                reading = super().read_observation()
                return ObservationEnvelope(
                    observation_id=reading.observation_id,
                    source_id="wrong-source",
                    asset_id=reading.asset_id,
                    observed_at=reading.observed_at,
                    received_at=reading.received_at,
                    quantity=reading.quantity,
                    value=float("nan"),
                    unit=reading.unit,
                    location=reading.location,
                    quality_flags=reading.quality_flags,
                    provenance=reading.provenance,
                    schema_version=reading.schema_version,
                    evidence_class=reading.evidence_class,
                )

        result = run_sensor_adapter_conformance(BadReadingSensor(), probe_read=True)
        self.assertEqual(result["read_probe"]["status"], "FAIL")
        failed = {item["key"] for item in result["checks"] if item["status"] == "FAIL"}
        self.assertIn("observation_shape", failed)
        self.assertIn("observation_binding", failed)


if __name__ == "__main__":
    unittest.main()
