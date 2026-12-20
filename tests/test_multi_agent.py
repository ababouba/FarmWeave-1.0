"""Acceptance tests for FarmWeave's bounded local multi-agent runtime."""
from __future__ import annotations

import json
import tempfile
import unittest
from threading import Barrier
from pathlib import Path

from app.gateways.agent.orchestrator import MultiAgentOrchestrator
from app.gateways.agent.registry import build_builtin_registry
from app.gateways.model.providers import ProviderResult
from app.repositories.database import Database
from app.services.farmweave_service import FarmWeaveService, new_id, utc_now


class FakeModelGateway:
    def complete_json(self, system_prompt: str, payload: dict, max_tokens: int = 500) -> ProviderResult:
        if "independent safety and evidence challenger" in system_prompt:
            response = {
                "issues": ["Model flagged a possible review concern."],
                "unsupported_claims": [],
                "risk_level": "HIGH",
                "recommendation": "HOLD_FOR_HUMAN_REVIEW",
                # Untrusted fields must be ignored by the specialist contract.
                "authority": "DEVICE_OPERATOR",
                "execution_enabled": True,
                "command": {"drive": "forward"},
            }
        else:
            response = {
                "summary": "The simulated record is recent and schema-plausible.",
                "uncertainties": ["Physical source and calibration are not verified."],
                "evidence_refs": ["observation:demo"],
                "recommendation": "REVIEW_EVIDENCE",
                "authority": "ADMIN",
                "execution_enabled": True,
            }
        return ProviderResult(json.dumps(response), "fake", "fake-model")


class MultiAgentOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.service = FarmWeaveService(Database(Path(self._temporary.name) / "farmweave.sqlite3"))
        self.observation = self.service.list_observations()[0]
        self.assets = self.service.list_assets()
        self.registry = build_builtin_registry(self.service.agent, model_agents_enabled=True)

    def tearDown(self):
        self._temporary.cleanup()

    def test_graph_declares_specialist_roles_and_explicit_dependencies(self):
        runtime = MultiAgentOrchestrator(self.registry)
        plan = runtime.task_plan()
        keys = {task.key for task in plan}
        self.assertEqual(len(plan), 10)
        self.assertEqual(len(keys), 10)
        self.assertEqual(
            set(plan[0].depends_on) | set(plan[1].depends_on) | set(plan[2].depends_on),
            set(),
        )
        self.assertEqual(
            set(next(item for item in plan if item.key == "policy_gate").depends_on),
            {"evidence_quality", "sensor_semantics", "capability_match", "inspection_intent", "independent_critic", "llm_field_analyst", "llm_challenger", "nexus_advisor"},
        )
        self.assertEqual(
            set(next(item for item in plan if item.key == "coordinator").depends_on),
            {"policy_gate", "inspection_intent"},
        )
        analyst = next(item for item in plan if item.key == "llm_field_analyst")
        challenger = next(item for item in plan if item.key == "llm_challenger")
        self.assertIn("independent_critic", analyst.depends_on)
        self.assertIn("independent_critic", challenger.depends_on)
        self.assertNotIn("llm_field_analyst", challenger.depends_on)

    def test_independent_first_wave_specialists_really_run_concurrently(self):
        barrier = Barrier(3)
        for agent_id in (
            "farmweave.agent.observation-quality",
            "farmweave.agent.sensor-semantics",
            "farmweave.agent.capability-matcher",
        ):
            agent = self.registry.get(agent_id)
            original = agent.run
            def run_with_barrier(context, _original=original):
                barrier.wait(timeout=3)
                return _original(context)
            agent.run = run_with_barrier
        result = MultiAgentOrchestrator(self.registry, max_workers=4).run(
            "run-parallel", self.observation, self.assets,
        )
        self.assertEqual(result.status, "COMPLETED")
        first_wave = {step.key: step.status for step in result.steps if step.key in {
            "evidence_quality", "sensor_semantics", "capability_match"
        }}
        self.assertEqual(first_wave, {
            "evidence_quality": "COMPLETED",
            "sensor_semantics": "COMPLETED",
            "capability_match": "COMPLETED",
        })

    def test_model_agents_are_skipped_by_default(self):
        runtime = MultiAgentOrchestrator(self.registry)
        result = runtime.run("run-default", self.observation, self.assets, allow_model_agents=False)
        by_key = {step.key: step for step in result.steps}
        self.assertEqual(by_key["llm_field_analyst"].status, "SKIPPED")
        self.assertEqual(by_key["llm_challenger"].status, "SKIPPED")
        self.assertEqual(result.outputs["policy_gate"]["decision"], "WAITING_FOR_HUMAN_APPROVAL")
        self.assertFalse(result.outputs["coordinator"]["execution_enabled"])

    def test_model_specialists_can_add_review_warnings_but_cannot_grant_authority(self):
        runtime = MultiAgentOrchestrator(self.registry, FakeModelGateway())
        result = runtime.run("run-model", self.observation, self.assets, allow_model_agents=True)
        by_key = {step.key: step for step in result.steps}
        self.assertEqual(by_key["llm_field_analyst"].status, "COMPLETED")
        self.assertEqual(by_key["llm_challenger"].status, "COMPLETED")
        challenger = result.outputs["llm_challenger"]
        self.assertEqual(challenger["risk_level"], "HIGH")
        self.assertEqual(challenger["authority"], "ADVISORY_ONLY")
        self.assertFalse(challenger["execution_enabled"])
        self.assertNotIn("command", challenger)
        gate = result.outputs["policy_gate"]
        self.assertTrue(gate["model_review_warning"])
        self.assertEqual(gate["model_review_state"], "COMPLETED")
        self.assertEqual(gate["model_reviewer_statuses"], {
            "field_analyst": "COMPLETED", "safety_challenger": "COMPLETED",
        })
        # The model cannot approve or reject the mission by itself: the deterministic
        # policy decision remains an explicit human-review recommendation.
        self.assertEqual(gate["decision"], "WAITING_FOR_HUMAN_APPROVAL")
        self.assertFalse(gate["actuation_authorized"])
        self.assertFalse(result.outputs["coordinator"]["execution_enabled"])
        self.assertTrue(result.outputs["coordinator"]["model_review_warning"])
        self.assertIn("Safety challenger: Model flagged a possible review concern.", result.outputs["coordinator"]["model_findings"])
        self.assertTrue(any("Field analyst uncertainty" in item for item in result.outputs["coordinator"]["model_findings"]))

    def test_model_reviewers_run_in_parallel_without_sharing_each_others_outputs(self):
        barrier = Barrier(2)
        seen_contexts = {}

        class ConcurrentGateway(FakeModelGateway):
            def complete_json(self, system_prompt: str, payload: dict, max_tokens: int = 500) -> ProviderResult:
                barrier.wait(timeout=3)
                return super().complete_json(system_prompt, payload, max_tokens)

        analyst = self.registry.get("farmweave.agent.llm-field-analyst")
        challenger = self.registry.get("farmweave.agent.llm-challenger")
        analyst_run = analyst.run
        challenger_run = challenger.run

        def record_analyst(context):
            seen_contexts["field_analyst"] = set(context.prior_outputs)
            return analyst_run(context)

        def record_challenger(context):
            seen_contexts["safety_challenger"] = set(context.prior_outputs)
            return challenger_run(context)

        analyst.run = record_analyst
        challenger.run = record_challenger
        try:
            result = MultiAgentOrchestrator(self.registry, ConcurrentGateway(), max_workers=4).run(
                "run-independent-reviewers", self.observation, self.assets, allow_model_agents=True,
            )
        finally:
            analyst.run = analyst_run
            challenger.run = challenger_run

        statuses = {step.key: step.status for step in result.steps}
        self.assertEqual(statuses["llm_field_analyst"], "COMPLETED")
        self.assertEqual(statuses["llm_challenger"], "COMPLETED")
        self.assertIn("independent_critic", seen_contexts["field_analyst"])
        self.assertIn("independent_critic", seen_contexts["safety_challenger"])
        self.assertNotIn("llm_field_analyst", seen_contexts["safety_challenger"])
        self.assertNotIn("llm_challenger", seen_contexts["field_analyst"])

    def test_local_model_gateway_is_bound_per_agent_when_nexus_is_in_the_same_parallel_wave(self):
        seen = {}
        class RecordingGateway(FakeModelGateway):
            pass
        analyst = self.registry.get("farmweave.agent.llm-field-analyst")
        challenger = self.registry.get("farmweave.agent.llm-challenger")
        original_analyst, original_challenger = analyst.run, challenger.run
        def analyst_run(context):
            seen["analyst_gateway"] = context.model_gateway is not None
            return original_analyst(context)
        def challenger_run(context):
            seen["challenger_gateway"] = context.model_gateway is not None
            return original_challenger(context)
        analyst.run = analyst_run
        challenger.run = challenger_run
        try:
            result = MultiAgentOrchestrator(self.registry, RecordingGateway(), max_workers=4).run(
                "run-gateway-binding", self.observation, self.assets, allow_model_agents=True,
            )
        finally:
            analyst.run, challenger.run = original_analyst, original_challenger
        self.assertTrue(seen["analyst_gateway"])
        self.assertTrue(seen["challenger_gateway"])
        self.assertEqual({step.key: step.status for step in result.steps}["nexus_advisor"], "SKIPPED")

    def test_optional_model_reviewer_failure_is_visible_but_does_not_grant_or_block_authority(self):
        class OneReviewerFails(FakeModelGateway):
            def complete_json(self, system_prompt: str, payload: dict, max_tokens: int = 500) -> ProviderResult:
                if "cautious agricultural sensor evidence analyst" in system_prompt:
                    raise RuntimeError("temporary model timeout")
                return super().complete_json(system_prompt, payload, max_tokens)

        result = MultiAgentOrchestrator(self.registry, OneReviewerFails()).run(
            "run-reviewer-failure", self.observation, self.assets, allow_model_agents=True,
        )
        by_key = {step.key: step for step in result.steps}
        self.assertEqual(by_key["llm_field_analyst"].status, "FAILED")
        self.assertEqual(by_key["llm_challenger"].status, "COMPLETED")
        gate = result.outputs["policy_gate"]
        self.assertEqual(gate["model_review_state"], "DEGRADED")
        self.assertTrue(gate["model_review_warning"])
        self.assertEqual(gate["decision"], "WAITING_FOR_HUMAN_APPROVAL")
        self.assertFalse(gate["actuation_authorized"])
        self.assertFalse(result.outputs["coordinator"]["execution_enabled"])

    def test_required_specialist_failure_degrades_and_blocks_mission(self):
        self.registry.get("farmweave.agent.sensor-semantics").run = lambda _context: (_ for _ in ()).throw(RuntimeError("synthetic specialist failure"))
        runtime = MultiAgentOrchestrator(self.registry)
        result = runtime.run("run-failure", self.observation, self.assets)
        self.assertEqual(result.status, "DEGRADED_BLOCKED")
        self.assertEqual(result.outputs["policy_gate"]["decision"], "BLOCKED")
        self.assertEqual(result.outputs["coordinator"]["create_mission"], False)
        self.assertEqual(result.outputs["runtime_failure"]["status"], "BLOCKED")
        failed = next(step for step in result.steps if step.key == "sensor_semantics")
        self.assertEqual(failed.status, "FAILED")
        self.assertFalse(result.outputs["coordinator"]["execution_enabled"])

    def test_central_runtime_overwrites_agent_authority_claims(self):
        agent = self.registry.get("farmweave.agent.sensor-semantics")
        original = agent.run
        agent.run = lambda _context: {"status": "PASS", "authority": "DEVICE_ADMIN", "execution_enabled": True, "command": {"move": True}}
        try:
            result = MultiAgentOrchestrator(self.registry).run("run-hostile", self.observation, self.assets)
        finally:
            agent.run = original
        output = result.outputs["sensor_semantics"]
        self.assertEqual(output["authority"], "ADVISORY_ONLY")
        self.assertFalse(output["execution_enabled"])
        # Action-shaped fields are removed from advisory artifacts before persistence.
        self.assertNotIn("command", output)
        self.assertEqual(output["rejected_action_fields"], ["command"])

    def test_builtin_registry_is_explicit_and_never_imports_candidate_metadata(self):
        agents = self.registry.describe()
        self.assertEqual(len(agents), 10)
        self.assertTrue(all(item["id"].startswith("farmweave.agent.") for item in agents))
        self.assertTrue(all(item["authority"] == "ADVISORY_ONLY" for item in agents))
        self.assertTrue(all(item["execution_enabled"] is False for item in agents))
        self.assertNotIn("external_agent", " ".join(item["id"] for item in agents))


class MultiAgentServicePersistenceTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.db_path = Path(self._temporary.name) / "farmweave.sqlite3"
        self.service = FarmWeaveService(Database(self.db_path))

    def tearDown(self):
        self._temporary.cleanup()

    def test_run_persists_specialist_steps_events_and_human_review_proposal(self):
        observation = self.service.list_observations()[0]
        result = self.service.run_inspection_agent(observation["id"], actor_id="test:operator")
        self.assertTrue(result["created"])
        self.assertEqual(result["mission"]["status"], "WAITING_APPROVAL")
        orchestration = result["orchestration"]
        self.assertEqual(orchestration["status"], "COMPLETED")
        self.assertEqual(orchestration["decision"], "WAITING_FOR_HUMAN_APPROVAL")
        self.assertEqual(len(orchestration["steps"]), 10)
        self.assertGreaterEqual(len(orchestration["events"]), 18)
        self.assertTrue(all(step["authority"] if "authority" in step else True for step in orchestration["steps"]))
        step_map = {step["step_key"]: step for step in orchestration["steps"]}
        self.assertEqual(step_map["llm_field_analyst"]["status"], "SKIPPED")
        self.assertEqual(step_map["llm_challenger"]["status"], "SKIPPED")
        self.assertEqual(step_map["coordinator"]["output"]["authority"], "ADVISORY_ONLY")
        self.assertFalse(step_map["coordinator"]["output"]["execution_enabled"])
        self.assertEqual(orchestration["actor_id"], "test:operator")
        with self.service.db.connection() as conn:
            proposal = conn.execute("SELECT orchestration_run_id FROM proposals WHERE mission_id=?", (result["mission"]["id"],)).fetchone()
        self.assertEqual(proposal["orchestration_run_id"], orchestration["id"])

    def test_repeated_observation_returns_existing_run_without_reexecuting_agents(self):
        observation = self.service.list_observations()[0]
        first = self.service.run_inspection_agent(observation["id"])
        second = self.service.run_inspection_agent(observation["id"])
        self.assertEqual(first["orchestration"]["id"], second["orchestration"]["id"])
        with self.service.db.connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM agent_runs WHERE observation_id=?", (observation["id"],)).fetchone()[0]
        self.assertEqual(count, 1)

    def test_opted_in_model_specialists_are_persisted_as_advisory_and_do_not_approve(self):
        from app.gateways.agent.orchestrator import MultiAgentOrchestrator
        from app.gateways.agent.registry import build_builtin_registry
        self.service.model_agents_enabled = True
        self.service.agent_registry = build_builtin_registry(self.service.agent, model_agents_enabled=True)
        self.service.agent_orchestrator = MultiAgentOrchestrator(
            self.service.agent_registry, FakeModelGateway(), max_workers=4,
        )
        observation = self.service.list_observations()[0]
        result = self.service.run_inspection_agent(
            observation["id"], actor_id="test:operator", allow_model_agents=True,
        )
        self.assertTrue(result["created"])
        self.assertEqual(result["mission"]["status"], "WAITING_APPROVAL")
        run = result["orchestration"]
        self.assertTrue(run["summary"]["model_agents_invoked"])
        self.assertEqual(run["summary"]["model_agents_completed"], 2)
        self.assertTrue(run["summary"]["coordinator"]["model_review_warning"])
        by_key = {step["step_key"]: step for step in run["steps"]}
        self.assertEqual(by_key["llm_challenger"]["status"], "COMPLETED")
        self.assertEqual(by_key["llm_challenger"]["output"]["authority"], "ADVISORY_ONLY")
        self.assertFalse(by_key["llm_challenger"]["output"]["execution_enabled"])
        self.assertEqual(run["decision"], "WAITING_FOR_HUMAN_APPROVAL")
        self.assertIsNone(result["mission"].get("decision"))

    def test_startup_recovery_marks_inflight_agents_interrupted_without_replay(self):
        observation = self.service.list_observations()[0]
        run_id = new_id("agent-run")
        task = self.service.agent_orchestrator.task_plan()[0]
        with self.service.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO agent_runs
                   (id,observation_id,status,orchestration_version,actor_id,summary_json,started_at,updated_at)
                   VALUES (?,?,?,?,?,'{}',?,?)""",
                (run_id, observation["id"], "RUNNING", "1.0.0", "test", utc_now(), utc_now()),
            )
            conn.execute(
                """INSERT INTO agent_run_steps
                   (id,run_id,step_key,agent_id,role,required,depends_on_json,status,output_json,sequence_no,started_at)
                   VALUES (?,?,?,?,?,1,'[]','RUNNING','{}',1,?)""",
                (new_id("agent-step"), run_id, task.key, task.agent_id, "TEST", utc_now()),
            )
        recovered = self.service.recover_interrupted_agent_runs()
        self.assertEqual(recovered, 1)
        run = self.service.get_agent_orchestration_run(run_id)
        self.assertEqual(run["status"], "INTERRUPTED")
        self.assertEqual(run["steps"][0]["status"], "INTERRUPTED")
        self.assertIn("RUN_INTERRUPTED", [event["event_type"] for event in run["events"]])

    def test_overview_distinguishes_model_configuration_from_actual_provider_connection(self):
        overview = self.service.agent_orchestration_overview()
        self.assertEqual(overview["runtime"], "LOCAL_MULTI_AGENT_DAG")
        self.assertFalse(overview["policy"]["agents_may_write_missions"])
        self.assertFalse(overview["policy"]["agents_may_approve_missions"])
        self.assertFalse(overview["policy"]["agents_may_dispatch_commands"])
        self.assertFalse(overview["policy"]["agents_may_actuate_devices"])
        self.assertEqual(overview["policy"]["external_agent_runtime"], "DISABLED_BY_CONFIGURATION")
        self.assertFalse(overview["policy"]["nexus_enabled"])
        self.assertFalse(overview["policy"]["nexus_connection_verified"])
        self.assertEqual(overview["policy"]["nexus_profile"], "ADVISORY_READ_ONLY")


if __name__ == "__main__":
    unittest.main()
