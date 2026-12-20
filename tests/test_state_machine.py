import unittest

from app.domain.state_machine import InvalidTransition, assert_transition


class MissionStateMachineTests(unittest.TestCase):
    def test_valid_human_approval_transition(self):
        assert_transition("WAITING_APPROVAL", "READY")

    def test_dispatch_requires_ready_state(self):
        with self.assertRaises(InvalidTransition):
            assert_transition("WAITING_APPROVAL", "DISPATCHED")

    def test_completed_is_terminal(self):
        with self.assertRaises(InvalidTransition):
            assert_transition("COMPLETED", "RUNNING")

    def test_unknown_requires_reconciliation_path(self):
        assert_transition("UNKNOWN", "VERIFYING")
        with self.assertRaises(InvalidTransition):
            assert_transition("UNKNOWN", "DISPATCHED")


if __name__ == "__main__":
    unittest.main()
