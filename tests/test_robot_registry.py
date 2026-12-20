import unittest

from app.gateways.robot.registry import RobotAdapterRegistry
from app.gateways.robot.simulator import SimulatedInspectionRobot


class RobotAdapterRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = RobotAdapterRegistry()
        self.simulator = SimulatedInspectionRobot()

    def test_register_and_describe_explicitly_constructed_simulator(self):
        self.registry.register(self.simulator)
        self.assertIs(self.registry.get(self.simulator.adapter_id), self.simulator)
        descriptor = self.registry.describe()[0]
        self.assertEqual(descriptor["runtime_status"], "REGISTERED_IN_PROCESS")
        self.assertTrue(self.simulator.supports_deferred_events)
        self.assertTrue(callable(self.simulator.next_execution_event))
        self.assertEqual(descriptor["execution_mode"], "SIMULATOR_ASYNC")
        self.assertFalse(descriptor["physical_device_connected"])
        self.assertEqual(descriptor["supported_skills"], ["inspect_zone"])
        self.assertEqual(set(descriptor["capabilities"]), set(self.simulator.capabilities))

    def test_duplicate_adapter_identity_is_rejected(self):
        self.registry.register(self.simulator)
        with self.assertRaises(ValueError):
            self.registry.register(SimulatedInspectionRobot())

    def test_missing_runtime_adapter_is_not_loaded_by_metadata_lookup(self):
        with self.assertRaises(KeyError):
            self.registry.get("external-candidate-from-database")
        self.assertEqual(self.registry.describe(), [])

    def test_simulator_declares_only_its_seeded_asset(self):
        self.assertTrue(self.simulator.supports_asset("UGV-SIM-001"))
        self.assertFalse(self.simulator.supports_asset("USER-REGISTERED-UGV"))
        with self.assertRaises(ValueError):
            self.simulator.health_snapshot("USER-REGISTERED-UGV")


if __name__ == "__main__":
    unittest.main()
