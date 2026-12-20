from __future__ import annotations

import unittest

from app.evaluation.mission_gate_benchmark import DEFAULT_FIXTURE, run_benchmark
from app.gateways.agent.contracts import AgentContext
from app.gateways.agent.inspection_agent import InspectionAgent
from app.gateways.agent.specialists import ObservationQualityAgent, SensorSemanticsAgent


class MissionGateBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run_benchmark(DEFAULT_FIXTURE)
        cls.metrics = cls.report["metrics"]

    def test_all_fixture_cases_are_consumed(self):
        self.assertEqual(self.metrics["scenario_count"], 25)
        self.assertEqual(len(self.report["results"]), 25)

    def test_multi_agent_pipeline_matches_current_software_fixture_rules(self):
        self.assertEqual(self.metrics["multi_agent_fixture_agreement"], 1.0)
        self.assertEqual(self.metrics["multi_agent_invalid_case_false_accepts"], 0)
        self.assertEqual(self.metrics["multi_agent_vs_reference_decision_mismatches"], 0)

    def test_single_pass_reference_gate_matches_fixture_labels(self):
        self.assertEqual(self.metrics["monolithic_reference_fixture_agreement"], 1.0)
        self.assertEqual(self.metrics["monolithic_reference_invalid_case_false_accepts"], 0)

    def test_intent_only_agent_is_measured_as_proposal_generator_not_full_gate(self):
        self.assertGreater(self.metrics["intent_only_agent_invalid_case_intent_triggers"], 0)
        self.assertEqual(self.metrics["intent_only_agent_input_exceptions"], 0)

    def test_no_automatic_actuation_and_human_approval_is_required(self):
        self.assertEqual(self.metrics["multi_agent_actuation_authority_violations"], 0)
        self.assertEqual(self.metrics["multi_agent_human_approval_boundary_violations"], 0)

    def test_invalid_numeric_string_fails_closed_without_required_agent_crash(self):
        row = next(item for item in self.report["results"] if item["scenario_id"] == "numeric-string-value")
        self.assertEqual(row["multi_agent_decision"], "BLOCKED")
        self.assertEqual(row["multi_agent_step_failures"], [])

    def test_quality_flags_are_strict_and_late_blocking_flag_is_not_truncated(self):
        for scenario_id in ("quality-flags-not-array", "quality-flag-at-index-31", "quality-flags-over-limit"):
            with self.subTest(scenario_id=scenario_id):
                row = next(item for item in self.report["results"] if item["scenario_id"] == scenario_id)
                self.assertEqual(row["multi_agent_decision"], "BLOCKED")
                self.assertEqual(row["multi_agent_step_failures"], [])

    def test_freshness_is_not_coerced_from_string_or_boolean(self):
        for scenario_id in ("string-freshness", "boolean-freshness"):
            with self.subTest(scenario_id=scenario_id):
                row = next(item for item in self.report["results"] if item["scenario_id"] == scenario_id)
                self.assertEqual(row["multi_agent_decision"], "BLOCKED")

    def test_arbitrary_precision_integer_inputs_fail_closed_without_overflow(self):
        huge = 10 ** 1000
        agent = InspectionAgent()
        base = {
            "quantity": "soil_moisture",
            "unit": "m3/m3",
            "evidence_class": "SIMULATED",
            "freshness_seconds": 10,
            "value": 0.2,
        }
        huge_value = agent.propose({**base, "value": huge}, {"id": "sim-1", "capabilities": ["inspect_zone"]})
        self.assertFalse(huge_value["triggered"])
        huge_age = agent.propose({**base, "freshness_seconds": huge}, {"id": "sim-1", "capabilities": ["inspect_zone"]})
        self.assertFalse(huge_age["triggered"])

        quality = ObservationQualityAgent().run(AgentContext(
            run_id="huge-age", observation={**base, "freshness_seconds": huge}, assets=(),
        ))
        self.assertEqual(quality["status"], "BLOCK")
        self.assertIsNone(quality["freshness_seconds"])

        semantics = SensorSemanticsAgent().run(AgentContext(
            run_id="huge-value", observation={**base, "value": huge}, assets=(),
        ))
        self.assertEqual(semantics["status"], "BLOCK")
        self.assertIsNone(semantics["normalized_value"])


if __name__ == "__main__":
    unittest.main()
