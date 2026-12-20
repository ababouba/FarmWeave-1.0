from __future__ import annotations

import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from app.gateways.model.providers import ProviderResult, ProviderUnavailable
from app.config import settings
from app.repositories.database import Database, SCHEMA_VERSION
from app.services.agent_collaboration import AgentCollaborationService, DynamicTeamPlanner, FarmToolBroker, ModelCallBudget
from app.services.farmweave_service import ServiceError, FarmWeaveService
from app.services.agent_chat import AgentChatService


class FakeCollaborationGateway:
    def __init__(self, provider="fake-provider", fail_on=None):
        self.provider = provider
        self.fail_on = fail_on
        self.calls = []

    def chat_for_scope(self, scope, messages, images=None):
        self.calls.append((scope, messages, images or []))
        if self.provider == self.fail_on:
            raise ProviderUnavailable("fake provider unavailable")
        prompt = messages[-1]["content"]
        role = "specialist"
        if "Independent Evidence & Logic Critic" in messages[0]["content"]:
            role = "critic"
        elif "Team Coordinator & Synthesizer" in messages[0]["content"]:
            role = "coordinator"
        return ProviderResult(f"{role} review: evidence is incomplete; verify before action.", self.provider, "fake-model")

    def chat(self, messages, images=None):
        return self.chat_for_scope("chat", messages, images)


class PlanningCollaborationGateway(FakeCollaborationGateway):
    def __init__(self, planner_payloads=None, provider="fake-planner"):
        super().__init__(provider=provider)
        self.planner_payloads = list(planner_payloads or [])
        self.planner_calls = []
        self.agent_calls = []

    def is_configured(self, scope):
        return True

    def complete_json(self, system_prompt, payload, max_tokens=500):
        self.planner_calls.append((system_prompt, payload, max_tokens))
        result = self.planner_payloads.pop(0) if self.planner_payloads else {"specialists": []}
        return ProviderResult(json.dumps(result), self.provider, "planner-model")

    def chat_for_agent(self, role_key, messages, images=None):
        self.agent_calls.append((role_key, messages, images or []))
        return self.chat_for_scope("agents", messages, images)


class AgentCollaborationTests(unittest.TestCase):
    def setUp(self):
        # The collaboration tests exercise live-model paths through deterministic
        # fake providers; production still defaults the global master switch OFF.
        self._agent_llm_enabled = patch.object(settings, "AGENT_LLM_ENABLED", True)
        self._agent_llm_enabled.start()
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "farmweave.sqlite3")
        self.db.migrate()
        self.gateway = FakeCollaborationGateway()
        self.chat = AgentChatService(self.db, self.root / "data", self.gateway)
        self.collab = self.chat.collaboration
        self.conversation = self.chat.create_conversation("user:alice", "team")

    def tearDown(self):
        self.temp.cleanup()
        self._agent_llm_enabled.stop()

    def _send(self, text):
        return self.chat.send_message("user:alice", "OPERATOR", self.conversation["id"], text)

    def test_database_migrates_to_v15_collaboration_memory_and_agent_routes(self):
        with self.db.connection() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            for table in ("agent_memory_records", "agent_collaboration_runs", "agent_collaboration_steps", "agent_collaboration_events"):
                self.assertIsNotNone(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())

    def test_dynamic_planner_routes_arabic_and_english_requests_with_bounded_allowlist(self):
        plan = DynamicTeamPlanner().build("راجع ري التربة والمستشعرات وخطة الروبوت والصيانة والسلامة")
        keys = {item["key"] for item in plan["specialists"]}
        self.assertIn("evidence_analyst", keys)
        self.assertIn("safety_reviewer", keys)
        self.assertIn("irrigation_specialist", keys)
        self.assertLessEqual(len(keys), 5)
        self.assertEqual(plan["authority"], "ADVISORY_ONLY")
        self.assertFalse(plan["execution_enabled"])

    def test_tool_broker_exposes_only_allowlisted_read_only_data(self):
        tools = FarmToolBroker(self.db)
        irrigation = tools.execute_for_role("irrigation_specialist")
        self.assertEqual(set(irrigation), {"observations.latest", "assets.list"})
        safety = tools.execute_for_role("safety_reviewer")
        self.assertIn("safety.status", safety)
        self.assertFalse(safety["safety.status"]["physical_estop_available"])
        self.assertFalse(any("write" in item or "dispatch" in item for item in irrigation))

    def test_memory_is_explicit_owner_scoped_and_retrieved_by_relevance(self):
        memory = self.collab.create_memory("user:alice", {
            "title": "North greenhouse soil moisture note",
            "content": "The north greenhouse sensor is simulated and uses m3/m3 units.",
            "tags": ["soil", "sensor", "greenhouse"],
            "conversation_id": self.conversation["id"],
        })
        self.assertEqual(memory["verification_status"], "USER_UNVERIFIED")
        self.assertEqual(len(self.collab.relevant_memories("user:alice", "soil moisture sensor")), 1)
        self.assertEqual(self.collab.list_memory("user:bob"), [])
        with self.assertRaises(ServiceError) as exc:
            self.collab.delete_memory("user:bob", memory["id"])
        self.assertEqual(exc.exception.code, "memory_not_found")
        self.collab.delete_memory("user:alice", memory["id"])
        self.assertEqual(self.collab.list_memory("user:alice"), [])

    def test_saved_memory_is_added_to_normal_chat_only_as_unverified_context(self):
        self.collab.create_memory("user:alice", {
            "title": "Sensor note", "content": "The moisture reading is simulated.", "tags": ["sensor"]
        })
        result = self._send("What does the sensor note imply?")
        system = self.gateway.calls[-1][1][0]["content"]
        self.assertIn("User-saved workspace memories (unverified hints", system)
        self.assertIn("The moisture reading is simulated", system)
        self.assertIn("specialist review", result["messages"][-1]["content"])

    def test_team_review_runs_specialists_in_agents_scope_then_critic_and_coordinator(self):
        self._send("Review the soil moisture sensor and irrigation plan for the north field.")
        self.gateway.calls.clear()
        plan = self.collab.preview_plan("user:alice", self.conversation["id"])
        keys = {item["key"] for item in plan["specialists"]}
        self.assertIn("irrigation_specialist", keys)
        result = self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["summary"]["authority"], "ADVISORY_ONLY")
        self.assertFalse(result["summary"]["execution_enabled"])
        self.assertEqual(result["steps"][-1]["step_key"], "team_coordinator")
        nexus_step = next(step for step in result["steps"] if step["step_key"] == "nexus_advisor")
        self.assertEqual(nexus_step["status"], "SKIPPED")
        self.assertTrue(all(call[0] == "agents" for call in self.gateway.calls))
        conversation = self.chat.get_conversation("user:alice", self.conversation["id"])
        team_message = conversation["messages"][-1]
        self.assertEqual(team_message["metadata"]["collaboration_run_id"], result["id"])
        self.assertIn("specialists_completed", team_message["metadata"]["collaboration_report"])

    def test_model_planner_and_one_bounded_replan_add_only_allowlisted_roles(self):
        self._send("Review crop leaf symptoms and irrigation evidence, then identify missing checks.")
        gateway = PlanningCollaborationGateway([
            {"specialists": [
                {"key": "crop_specialist", "reason": "Crop evidence is central."},
                {"key": "safety_reviewer"},
                {"key": "evidence_analyst"},
                {"key": "invented_admin", "reason": "malicious or invalid role"},
            ], "task_type": "crop_review", "planning_note": "Initial pass."},
            {"follow_up_roles": [
                {"key": "irrigation_specialist", "reason": "Crop report requires soil moisture context."},
                {"key": "invented_dispatch", "reason": "must be rejected"},
            ], "replan_note": "One missing agronomic perspective."},
        ])
        service = AgentCollaborationService(self.db, gateway)
        result = service.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(result["status"], "COMPLETED")
        summary = result["summary"]
        self.assertEqual(summary["planner"]["mode"], "LLM_ASSISTED_ALLOWLISTED_PLANNING")
        self.assertEqual(summary["dynamic_replanner"]["status"], "COMPLETED")
        keys = [item["key"] for item in result["plan"]["specialists"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("evidence_analyst", keys)
        self.assertIn("safety_reviewer", keys)
        self.assertIn("crop_specialist", keys)
        self.assertIn("irrigation_specialist", keys)
        self.assertNotIn("invented_admin", keys)
        self.assertNotIn("invented_dispatch", keys)
        self.assertLessEqual(len(result["plan"]["specialists"]), 5)
        self.assertEqual(summary["specialists_follow_up"], 1)
        self.assertLessEqual(summary["model_budget"]["used"], summary["model_budget"]["limit"])
        self.assertFalse(summary["execution_enabled"])
        self.assertEqual(len(gateway.planner_calls), 2)
        self.assertEqual({call[0] for call in gateway.agent_calls} - {"independent_critic", "team_coordinator"}, set(keys))

    def test_model_planner_rejects_unknown_roles_and_budget_is_hard_thread_safe_ceiling(self):
        planner = DynamicTeamPlanner()
        gateway = PlanningCollaborationGateway([{"specialists": ["unknown_role", "robotics_specialist"]}])
        budget = ModelCallBudget(1)
        plan, meta = planner.build_with_model("Inspect robot telemetry.", gateway, budget)
        self.assertEqual(meta["status"], "COMPLETED")
        self.assertIn("robotics_specialist", {item["key"] for item in plan["specialists"]})
        self.assertNotIn("unknown_role", {item["key"] for item in plan["specialists"]})
        self.assertFalse(budget.reserve("over-budget"))
        self.assertEqual(budget.snapshot()["used"], 1)

        parallel_budget = ModelCallBudget(7)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=20) as executor:
            reservations = list(executor.map(lambda index: parallel_budget.reserve(f"worker-{index}"), range(50)))
        self.assertEqual(sum(1 for value in reservations if value), 7)
        self.assertEqual(parallel_budget.snapshot()["used"], 7)

    def test_initial_model_planner_falls_back_to_deterministic_plan_on_invalid_output(self):
        self._send("Review crop symptoms and irrigation data.")
        gateway = PlanningCollaborationGateway([])
        gateway.complete_json = lambda *args, **kwargs: ProviderResult("not valid JSON", "fake-planner", "planner-model")
        service = AgentCollaborationService(self.db, gateway)
        result = service.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(result["summary"]["planner"]["mode"], "DETERMINISTIC_FALLBACK")
        self.assertEqual(result["summary"]["planner"]["status"], "FALLBACK")
        self.assertIn("irrigation_specialist", {item["key"] for item in result["plan"]["specialists"]})
        self.assertLessEqual(result["summary"]["model_budget"]["used"], settings.AGENT_MAX_MODEL_CALLS)

    def test_dynamic_replanner_falls_back_when_model_returns_invalid_payload(self):
        planner = DynamicTeamPlanner()
        gateway = PlanningCollaborationGateway([{"not_follow_up_roles": []}])
        budget = ModelCallBudget(3)
        selected, meta = planner.replan_with_model(
            "Review field status.", ["evidence_analyst", "safety_reviewer"],
            [{"role_key": "evidence_analyst", "text": "Need more telemetry."}], gateway, budget,
        )
        self.assertEqual(selected, [])
        self.assertEqual(meta["status"], "FALLBACK")
        self.assertLessEqual(budget.snapshot()["used"], 3)

    def test_global_agent_llm_switch_blocks_all_farmweave_model_calls_and_preview_is_deterministic(self):
        self._send("Review the irrigation sensor data and possible risks.")
        self.gateway.calls.clear()
        with patch.object(settings, "AGENT_LLM_ENABLED", False):
            preview = self.collab.preview_plan("user:alice", self.conversation["id"])
            self.assertEqual(preview["planner_preview_mode"], "AGENT_MODELS_DISABLED")
            self.assertFalse(preview["dynamic_replanning_available"])
            self.assertIn("global agent-model switch is OFF", preview["planner_preview_note"])
            result = self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(result["summary"]["model_budget"]["used"], 0)
        self.assertEqual(self.gateway.calls, [])
        self.assertEqual(result["summary"]["planner"]["mode"], "DETERMINISTIC_FALLBACK")
        self.assertFalse(result["summary"]["execution_enabled"])

    def test_model_planning_does_not_spend_calls_on_deterministic_mock_route(self):
        class MockRoutedGateway(PlanningCollaborationGateway):
            def agent_route_for(self, role_key):
                return {"role_key": role_key, "provider_id": "mock", "model_id": "farmweave-deterministic-mock", "configured": True}
        gateway = MockRoutedGateway([])
        self.assertFalse(DynamicTeamPlanner._model_available(gateway, "planner"))
        self.assertFalse(DynamicTeamPlanner._model_available(gateway, "dynamic_replanner"))
        budget = ModelCallBudget(10)
        plan, meta = DynamicTeamPlanner().build_with_model("Review field data.", gateway, budget)
        self.assertEqual(meta["mode"], "DETERMINISTIC_FALLBACK")
        self.assertEqual(budget.snapshot()["used"], 0)

    def test_plan_preview_is_free_and_reports_whether_model_planning_can_run(self):
        self._send("Review crop symptoms and sensor moisture evidence.")
        gateway = PlanningCollaborationGateway([])
        gateway.agent_route_for = lambda role_key: {
            "role_key": role_key, "provider_id": "openai", "model_id": "gpt-test", "configured": True,
        }
        service = AgentCollaborationService(self.db, gateway)
        preview = service.preview_plan("user:alice", self.conversation["id"])
        self.assertEqual(preview["planner_preview_mode"], "MODEL_ASSISTED_ON_RUN")
        self.assertIn("no-cost preliminary preview", preview["planner_preview_note"])
        self.assertEqual(preview["model_call_limit"], settings.AGENT_MAX_MODEL_CALLS)
        self.assertLessEqual(preview["max_parallelism"], 4)
        self.assertEqual(gateway.planner_calls, [])

    def test_replanner_route_can_be_ready_even_when_initial_planner_uses_deterministic_fallback(self):
        self._send("Review crop symptoms and irrigation evidence.")
        gateway = PlanningCollaborationGateway([])
        gateway.agent_route_for = lambda role_key: {
            "role_key": role_key,
            "provider_id": "mock" if role_key == "planner" else "openai",
            "model_id": "farmweave-deterministic-mock" if role_key == "planner" else "gpt-test",
            "configured": True,
        }
        service = AgentCollaborationService(self.db, gateway)
        preview = service.preview_plan("user:alice", self.conversation["id"])
        self.assertEqual(preview["planner_preview_mode"], "DETERMINISTIC_FALLBACK_ON_RUN")
        self.assertTrue(preview["dynamic_replanning_available"])
        self.assertEqual(preview["dynamic_followup_limit"], settings.AGENT_MAX_FOLLOWUP_SPECIALISTS)

    def test_mock_provider_is_not_misrepresented_as_live_multi_agent_reasoning(self):
        self._send("Review the farm data.")
        mock_gateway = FakeCollaborationGateway(provider="mock")
        service = AgentCollaborationService(self.db, mock_gateway)
        result = service.run_team_review("user:alice", self.conversation["id"], "OPERATOR")
        self.assertEqual(result["status"], "DEGRADED")
        self.assertEqual(result["summary"]["specialists_completed"], 0)
        self.assertIn("Configure a non-Mock provider", self.chat.get_conversation("user:alice", self.conversation["id"])["messages"][-1]["content"])

    def test_demo_role_cannot_launch_paid_team_workflow(self):
        self._send("Review soil moisture.")
        with self.assertRaises(ServiceError) as exc:
            self.collab.run_team_review("user:alice", self.conversation["id"], "DEMO")
        self.assertEqual(exc.exception.code, "demo_external_model_blocked")


    def test_planner_uses_token_boundaries_and_selects_operations_fallback(self):
        farm_plan = DynamicTeamPlanner().build("Please review the farm status and give a general overview.")
        farm_keys = {item["key"] for item in farm_plan["specialists"]}
        self.assertIn("operations_planner", farm_keys)
        self.assertNotIn("robotics_specialist", farm_keys)
        robot_plan = DynamicTeamPlanner().build("Inspect the robot arm and tractor capabilities.")
        self.assertIn("robotics_specialist", {item["key"] for item in robot_plan["specialists"]})
        arabic_plan = DynamicTeamPlanner().build("راجع الري في الحقل")
        self.assertIn("irrigation_specialist", {item["key"] for item in arabic_plan["specialists"]})

    def test_team_review_routes_verified_images_only_to_evidence_and_relevant_specialists(self):
        png = b"\x89PNG\r\n\x1a\n" + (b"farmweave-image-bytes" * 3)
        upload = self.chat.save_attachment("user:alice", self.conversation["id"], "leaf.png", "image/png", png)
        self.chat.send_message("user:alice", "OPERATOR", self.conversation["id"], "Inspect this crop leaf image for visible symptoms.", [upload["id"]])
        self.gateway.calls.clear()
        preview = self.collab.preview_plan("user:alice", self.conversation["id"])
        self.assertEqual(preview["attached_images"], 1)
        self.assertIn("crop_specialist", preview["image_review_roles"])
        result = self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        calls_with_images = [call for call in self.gateway.calls if call[2]]
        roles_with_images = {"evidence_analyst" if "Evidence & Provenance Analyst" in call[1][0]["content"] else
                             "crop_specialist" if "Crop & Plant Specialist" in call[1][0]["content"] else "other"
                             for call in calls_with_images}
        self.assertEqual(roles_with_images, {"evidence_analyst", "crop_specialist"})
        self.assertTrue(all(call[2][0]["mime_type"] == "image/png" for call in calls_with_images))
        self.assertEqual(result["summary"]["attached_images"], 1)
        evidence_step = next(step for step in result["steps"] if step["step_key"] == "evidence_analyst")
        self.assertEqual(evidence_step["result"]["input_media"]["verified_images"], 1)

    def test_team_review_rejects_image_attachment_if_integrity_changed(self):
        png = b"\x89PNG\r\n\x1a\n" + b"original-image"
        upload = self.chat.save_attachment("user:alice", self.conversation["id"], "crop.png", "image/png", png)
        self.chat.send_message("user:alice", "OPERATOR", self.conversation["id"], "Review crop leaf image", [upload["id"]])
        with self.db.connection() as conn:
            row = conn.execute("SELECT stored_name FROM agent_chat_attachments WHERE id=?", (upload["id"],)).fetchone()
        (self.chat.attachment_dir / row["stored_name"]).write_bytes(b"tampered-image")
        with self.assertRaises(ServiceError) as exc:
            self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(exc.exception.code, "team_image_integrity_failed")


    def test_configured_nexus_runs_as_an_independent_external_advisor(self):
        self._send("Review soil moisture, irrigation and sensor evidence.")
        nexus_output = {
            "status": "COMPLETED", "review_status": "CHALLENGE",
            "key_findings": ["NEXUS identified a missing calibration check."],
            "risks": ["Do not infer irrigation need from one reading."],
            "missing_evidence": ["Repeated calibrated measurements."],
            "recommended_checks": ["Verify the sensor independently."],
            "limitations": [], "confidence": 0.81, "nexus_run_id": "nexus-test-1", "nexus_mode": "debate",
        }
        with patch("app.services.agent_collaboration.settings.NEXUS_ENABLED", True), \
             patch("app.services.agent_collaboration.settings.NEXUS_MODE", "debate"), \
             patch("app.services.agent_collaboration.NexusAdvisoryAgent.run", return_value=nexus_output):
            plan = self.collab.preview_plan("user:alice", self.conversation["id"])
            self.assertEqual(plan["external_advisors"][0]["key"], "nexus_advisor")
            result = self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        self.assertEqual(result["summary"]["nexus_advisor"]["status"], "COMPLETED")
        nexus_step = next(step for step in result["steps"] if step["step_key"] == "nexus_advisor")
        self.assertEqual(nexus_step["status"], "COMPLETED")
        self.assertIn("NEXUS review status: CHALLENGE", nexus_step["result"]["text"])
        coordinator_call = next(call for call in reversed(self.gateway.calls) if "Team Coordinator & Synthesizer" in call[1][0]["content"])
        self.assertIn("nexus_advisor", coordinator_call[1][1]["content"])

    def test_startup_marks_inflight_collaboration_runs_interrupted_without_replay(self):
        run_id = "collab-restart-test"
        now = "2026-12-17T00:00:00Z"
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO agent_collaboration_runs(id,conversation_id,owner_key,status,request_text,planner_version,plan_json,summary_json,started_at) VALUES(?,?,?,'RUNNING',?,?,?,?,?)",
                (run_id, self.conversation["id"], "user:alice", "recovery test", "0.15.0", "{}", "{}", now),
            )
            conn.execute(
                "INSERT INTO agent_collaboration_steps(id,run_id,step_key,role_key,role_name,status,tools_json,result_json,created_at) VALUES(?,?,?,?,?,'RUNNING','[]','{}',?)",
                ("step-restart-test", run_id, "crop_specialist", "crop_specialist", "Crop Specialist", now),
            )
        AgentCollaborationService(self.db, self.gateway)
        with self.db.connection() as conn:
            run = conn.execute("SELECT status,summary_json FROM agent_collaboration_runs WHERE id=?", (run_id,)).fetchone()
            step = conn.execute("SELECT status,error_code FROM agent_collaboration_steps WHERE run_id=?", (run_id,)).fetchone()
            event = conn.execute("SELECT event_type,payload_json FROM agent_collaboration_events WHERE run_id=? ORDER BY sequence_no DESC LIMIT 1", (run_id,)).fetchone()
        self.assertEqual(run["status"], "INTERRUPTED")
        self.assertEqual(step["status"], "INTERRUPTED")
        self.assertEqual(step["error_code"], "PROCESS_RESTARTED")
        self.assertEqual(event["event_type"], "TEAM_RUN_INTERRUPTED")
        self.assertIn("not replayed automatically", run["summary_json"])

    def test_unexpected_team_run_exception_is_persisted_as_failed_not_left_running(self):
        self._send("Review sensor readings and evidence.")
        def explode(*args, **kwargs):
            raise RuntimeError("database-like failure")
        self.collab._record_step = explode
        with self.assertRaises(RuntimeError):
            self.collab.run_team_review("user:alice", self.conversation["id"], "SUPERVISOR")
        with self.db.connection() as conn:
            row = conn.execute("SELECT status,completed_at FROM agent_collaboration_runs WHERE conversation_id=? ORDER BY started_at DESC LIMIT 1", (self.conversation["id"],)).fetchone()
        self.assertEqual(row["status"], "FAILED")
        self.assertIsNotNone(row["completed_at"])

    def test_source_message_must_belong_to_owner_conversation_before_saving_memory(self):
        sent = self._send("Remember this note.")
        message_id = sent["messages"][0]["id"]
        with self.assertRaises(ServiceError) as exc:
            self.collab.create_memory("user:bob", {
                "title": "not mine", "content": "private", "conversation_id": self.conversation["id"], "message_id": message_id
            })
        self.assertEqual(exc.exception.code, "conversation_not_found")

