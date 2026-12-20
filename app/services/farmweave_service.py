"""Application services for FarmWeave's first verified vertical slice."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.config import settings
from app.domain.state_machine import InvalidTransition, assert_transition
from app.domain.mission_preflight import evaluate_mission_preflight
from app.domain.skill_registry import CAPABILITIES, SKILLS, capability_catalog, skill_catalog
from app.gateways.agent.inspection_agent import InspectionAgent
from app.gateways.agent.registry import build_builtin_registry
from app.gateways.agent.orchestrator import MultiAgentOrchestrator, ORCHESTRATION_VERSION
from app.gateways.agent.rest_client import AgentTransportError, ExternalRestAgentClient
from app.gateways.agent.nexus_client import NexusAdvisoryClient, NexusTransportError
from app.gateways.model.gateway import ModelGateway
from app.gateways.model.providers import ProviderUnavailable
from app.gateways.robot.conformance import run_adapter_conformance
from app.gateways.robot.registry import RobotAdapterRegistry
from app.gateways.robot.simulator import SimulatedInspectionRobot
from app.gateways.robot.validation import (
    AdapterProtocolError, validate_async_execution_event, validate_dispatch_result,
)
from app.gateways.sensor.conformance import run_sensor_adapter_conformance, validate_sensor_observation
from app.gateways.sensor.registry import SensorAdapterRegistry
from app.gateways.sensor.simulator import SimulatedSoilSensor
from app.repositories.database import Database
from app.repositories.repository import json_dumps, json_loads


ROBOT_ASSET_TYPES = {"ground_robot", "uav", "tractor", "robotic_arm", "fixed_automation"}
ROBOT_PROTOCOL_FAMILIES = {
    "ROS2", "MAVLINK", "VDA5050", "ISOBUS", "OEM_API", "OPC_UA", "MODBUS",
    "CAN", "SERIAL", "MQTT", "CUSTOM",
}
ROBOT_SUPPORT_STATUSES = {"VENDOR_SUPPORTED", "COMMUNITY", "INTERNAL_MAINTAINED", "DEPRECATED", "UNASSESSED"}
ROBOT_EVIDENCE_CLASSES = {
    "NONE", "DOCUMENTARY", "CONFORMANCE_TEST", "SECURITY_TEST", "FAULT_TEST",
    "SAFETY_REVIEW", "VENDOR_SANDBOX", "HARDWARE_IN_LOOP", "FIELD_PILOT", "PRODUCTION", "SIMULATED",
}
ROBOT_REAL_TEST_EVIDENCE = {"VENDOR_SANDBOX", "HARDWARE_IN_LOOP", "FIELD_PILOT", "PRODUCTION"}
ROBOT_ACCEPTANCE_CHECKS = (
    ("identity_firmware_confirmed", "Confirm device identity, model and firmware"),
    ("interface_legal_access_verified", "Verify interface, SDK/API and legal access"),
    ("capabilities_operating_domain_documented", "Document capabilities and operating domain"),
    ("read_write_permissions_established", "Establish exact read/write permissions"),
    ("data_semantics_documented", "Document schemas, units, frames and time semantics"),
    ("adapter_conformance_tests_passed", "Pass adapter contract and conformance tests"),
    ("authentication_secrets_handled", "Verify authentication and secrets handling"),
    ("failure_recovery_tested", "Test timeout, disconnect, stale data and recovery"),
    ("safety_boundary_defined", "Define local safety boundary and human handover"),
    ("real_integration_test_passed", "Pass a vendor sandbox or real device integration test"),
)
ROBOT_CHECK_EVIDENCE_ALLOWED = {
    "identity_firmware_confirmed": {"DOCUMENTARY", "CONFORMANCE_TEST"},
    "interface_legal_access_verified": {"DOCUMENTARY"},
    "capabilities_operating_domain_documented": {"DOCUMENTARY", "CONFORMANCE_TEST"},
    "read_write_permissions_established": {"DOCUMENTARY", "SECURITY_TEST"},
    "data_semantics_documented": {"DOCUMENTARY", "CONFORMANCE_TEST"},
    "adapter_conformance_tests_passed": {"CONFORMANCE_TEST", "VENDOR_SANDBOX", "HARDWARE_IN_LOOP"},
    "authentication_secrets_handled": {"SECURITY_TEST"},
    "failure_recovery_tested": {"FAULT_TEST", "VENDOR_SANDBOX", "HARDWARE_IN_LOOP"},
    "safety_boundary_defined": {"SAFETY_REVIEW"},
    "real_integration_test_passed": ROBOT_REAL_TEST_EVIDENCE,
}


class ServiceError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "invalid_request"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}"


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class FarmWeaveService:
    def __init__(self, database: Database):
        self.db = database
        self.db.migrate()
        self._nexus_probe_state: dict[str, Any] = {"status": "NOT_PROBED", "checked_at": None, "result": None, "error": None}
        self.sensor = SimulatedSoilSensor()
        self.sensor_adapter_registry = SensorAdapterRegistry()
        # Sensor adapters are explicitly constructed and allowlisted by trusted
        # application code; candidate metadata is never imported as executable code.
        self.sensor_adapter_registry.register(self.sensor)
        self.robot = SimulatedInspectionRobot()
        self.robot_adapter_registry = RobotAdapterRegistry()
        # Only adapters explicitly constructed and allowlisted by application code
        # can enter the runtime. Database candidate records are metadata only.
        self.robot_adapter_registry.register(self.robot)
        self.agent = InspectionAgent()
        self.model_gateway = ModelGateway(self.db)
        self.model_agents_enabled = bool(self.model_gateway.runtime_settings().get("effective_agent_models_enabled"))
        self.agent_registry = build_builtin_registry(
            self.agent, model_agents_enabled=self.model_agents_enabled, nexus_enabled=settings.NEXUS_ENABLED,
        )
        self.agent_orchestrator = MultiAgentOrchestrator(
            self.agent_registry, self.model_gateway,
            max_workers=settings.AGENT_MAX_PARALLELISM,
        )
        self.recover_interrupted_agent_runs()
        self.recover_interrupted_maintenance_runs()
        self.seed_demo_data()
        self.seed_robot_adapter_catalog()
        self.recover_inflight_commands()

    def _agent_run_event(
        self, conn: sqlite3.Connection, run_id: str, event_type: str,
        actor_id: str, payload: dict[str, Any] | None = None,
    ) -> None:
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence_no),0)+1 AS next_seq FROM agent_run_events WHERE run_id=?",
            (run_id,),
        ).fetchone()
        conn.execute(
            """INSERT INTO agent_run_events
               (id,run_id,sequence_no,event_type,actor_id,payload_json,occurred_at)
               VALUES (?,?,?,?,?,?,?)""",
            (new_id("agent-event"), run_id, int(row["next_seq"]), event_type,
             actor_id, json_dumps(payload or {}), utc_now()),
        )

    def recover_interrupted_agent_runs(self) -> int:
        """Mark non-durable in-process agent waves interrupted; never auto-replay model calls."""
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            rows = conn.execute(
                "SELECT id FROM agent_runs WHERE status='RUNNING' ORDER BY started_at"
            ).fetchall()
            for row in rows:
                run_id = str(row["id"])
                conn.execute(
                    """UPDATE agent_runs SET status='INTERRUPTED',updated_at=?,completed_at=?,
                       error_code='PROCESS_RESTART',error_message=? WHERE id=? AND status='RUNNING'""",
                    (now, now, "The application restarted during an agent orchestration run. Review the recorded steps before starting a new observation.", run_id),
                )
                conn.execute(
                    """UPDATE agent_run_steps SET status='INTERRUPTED',completed_at=?,
                       error_code='PROCESS_RESTART',error_message=? WHERE run_id=? AND status='RUNNING'""",
                    (now, "The specialist did not record a completion before process restart.", run_id),
                )
                self._agent_run_event(conn, run_id, "RUN_INTERRUPTED", "system:startup-recovery", {"reason": "PROCESS_RESTART"})
                self._audit(conn, "system:startup-recovery", "AGENT_RUN_INTERRUPTED", "agent_run", run_id, {"reason": "PROCESS_RESTART"})
            return len(rows)

    def recover_interrupted_maintenance_runs(self) -> int:
        """Mark RUNNING maintenance cycles left by a previous process as interrupted."""
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            rows = conn.execute(
                "SELECT id FROM maintenance_runs WHERE status='RUNNING' ORDER BY started_at"
            ).fetchall()
            if not rows:
                return 0
            conn.execute(
                """UPDATE maintenance_runs SET status='INTERRUPTED', completed_at=?,
                   error_code='PROCESS_RESTART',
                   error_message='The application restarted before this maintenance cycle completed.'
                   WHERE status='RUNNING'""",
                (now,),
            )
            conn.execute(
                """DELETE FROM maintenance_runs WHERE status!='RUNNING' AND id NOT IN
                   (SELECT id FROM maintenance_runs ORDER BY started_at DESC LIMIT 5000)"""
            )
            self._audit(
                conn, "system:startup-recovery", "MAINTENANCE_RUNS_INTERRUPTED",
                "maintenance", "deadline-monitor",
                {"run_ids": [str(row["id"]) for row in rows], "count": len(rows)},
            )
            return len(rows)

    def run_maintenance_cycle(self, trigger_source: str = "SCHEDULED", now: str | None = None) -> dict[str, Any]:
        """Persist one maintenance cycle before, during and after its deadline sweep."""
        trigger = str(trigger_source).strip().upper()
        if trigger not in {"SCHEDULED", "MANUAL"}:
            raise ServiceError("Maintenance trigger must be SCHEDULED or MANUAL.", 400, "invalid_maintenance_trigger")

        run_id = new_id("MNT")
        started_at = utc_now()
        started_clock = time.monotonic()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO maintenance_runs
                   (id,trigger_source,status,started_at,result_json)
                   VALUES (?,?, 'RUNNING', ?, '{}')""",
                (run_id, trigger, started_at),
            )

        try:
            result = self.sweep_expired_commands(now)
            duration_ms = max(0, int((time.monotonic() - started_clock) * 1000))
            completed_at = utc_now()
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    """UPDATE maintenance_runs SET status='SUCCEEDED', completed_at=?, duration_ms=?,
                       expired_count=?, result_json=?, error_code=NULL, error_message=NULL WHERE id=? AND status='RUNNING'""",
                    (completed_at, duration_ms, int(result.get("expired_count", 0)), json_dumps(result), run_id),
                )
                # Keep a bounded history for a long-running local browser installation.
                conn.execute(
                    """DELETE FROM maintenance_runs WHERE id NOT IN
                       (SELECT id FROM maintenance_runs ORDER BY started_at DESC LIMIT 5000)"""
                )
            return {
                **result,
                "maintenance_run": {
                    "id": run_id, "trigger_source": trigger, "status": "SUCCEEDED",
                    "started_at": started_at, "completed_at": completed_at, "duration_ms": duration_ms,
                },
            }
        except Exception as exc:
            duration_ms = max(0, int((time.monotonic() - started_clock) * 1000))
            completed_at = utc_now()
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    """UPDATE maintenance_runs SET status='FAILED', completed_at=?, duration_ms=?,
                       error_code=?, error_message=? WHERE id=? AND status='RUNNING'""",
                    (completed_at, duration_ms, type(exc).__name__,
                     "Maintenance cycle failed; inspect the local server log for details."[:240], run_id),
                )
                conn.execute(
                    """DELETE FROM maintenance_runs WHERE status!='RUNNING' AND id NOT IN
                       (SELECT id FROM maintenance_runs ORDER BY started_at DESC LIMIT 5000)"""
                )
            raise

    def list_maintenance_runs(self, limit: int = 25) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("Maintenance history limit must be between 1 and 100.", 400, "invalid_limit")
        with self.db.connection() as conn:
            rows = conn.execute(
                """SELECT id,trigger_source,status,started_at,completed_at,duration_ms,expired_count,
                          error_code,error_message FROM maintenance_runs
                   ORDER BY started_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
            summary = conn.execute(
                """SELECT COUNT(*) AS total_runs,
                          COALESCE(SUM(CASE WHEN status='SUCCEEDED' THEN 1 ELSE 0 END),0) AS succeeded_runs,
                          COALESCE(SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END),0) AS failed_runs,
                          COALESCE(SUM(CASE WHEN status='INTERRUPTED' THEN 1 ELSE 0 END),0) AS interrupted_runs,
                          COALESCE(SUM(expired_count),0) AS expired_commands
                   FROM maintenance_runs"""
            ).fetchone()
        return {"runs": [dict(row) for row in rows], "summary": dict(summary), "retention_limit": 5000}

    def recover_inflight_commands(self) -> int:
        """Fail closed on command records left in-flight by a previous process.

        A process restart cannot prove whether an adapter received or completed
        a request. Such records become UNKNOWN and require operator review; they
        are never automatically dispatched again.
        """
        recovered = 0
        with self.db.transaction(immediate=True) as conn:
            rows = conn.execute(
                """SELECT c.id AS command_id, c.mission_id, c.task_id, c.status AS command_status,
                          m.status AS mission_status
                   FROM commands c JOIN missions m ON m.id=c.mission_id
                   WHERE c.status IN ('REQUESTED','ACKNOWLEDGED','RUNNING')
                     AND m.status IN ('RESERVED','DISPATCHED','ACCEPTED','RUNNING','VERIFYING','UNKNOWN')
                   ORDER BY c.created_at"""
            ).fetchall()
            for row in rows:
                mission_status = str(row["mission_status"])
                conn.execute("UPDATE commands SET status='UNKNOWN' WHERE id=?", (row["command_id"],))
                conn.execute("UPDATE tasks SET status='UNKNOWN', updated_at=? WHERE id=?", (utc_now(), row["task_id"]))
                if mission_status != "UNKNOWN":
                    try:
                        self._transition(
                            conn, row["mission_id"], "UNKNOWN", "system:startup-recovery",
                            {"command_id": row["command_id"], "reason": "PROCESS_RESTART_DURING_DISPATCH", "retry_allowed": False},
                        )
                    except InvalidTransition:
                        # A terminal or otherwise inconsistent mission state is
                        # not rewritten; preserve the command uncertainty in audit.
                        self._mission_event(
                            conn, row["mission_id"], "INFLIGHT_COMMAND_RECOVERED", mission_status, mission_status,
                            "system:startup-recovery", {"command_id": row["command_id"], "transition_blocked": True},
                        )
                else:
                    self._mission_event(
                        conn, row["mission_id"], "INFLIGHT_COMMAND_RECOVERED", "UNKNOWN", "UNKNOWN",
                        "system:startup-recovery", {"command_id": row["command_id"]},
                    )
                self._audit(
                    conn, "system:startup-recovery", "COMMAND_RECOVERED_UNKNOWN", "command", row["command_id"],
                    {"mission_id": row["mission_id"], "previous_command_status": row["command_status"],
                     "previous_mission_status": mission_status, "retry_allowed": False},
                )
                recovered += 1
        return recovered

    def seed_demo_data(self) -> None:
        # Do not call a sensor adapter while holding a SQLite transaction. A
        # future protocol driver may perform bounded I/O during read_observation.
        with self.db.connection() as conn:
            existing = int(conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0])
        if existing:
            return

        adapter = self.sensor_adapter_registry.get(self.sensor.adapter_id)
        sample = adapter.read_observation()
        validation = validate_sensor_observation(adapter, sample)
        if not validation["valid"]:
            raise ServiceError(
                "The demonstration sensor returned an observation outside its adapter contract.",
                502,
                "sensor_adapter_contract_violation",
            )

        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            # Another process may have seeded the workspace after the first check.
            if int(conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]):
                return
            assets = [
                (
                    "SENSOR-SIM-001",
                    "Soil Moisture Sensor · Field A",
                    "sensor",
                    "simulator",
                    "SIMULATED",
                    json_dumps(["observe:soil_moisture"]),
                    "Field A / Bed 03",
                    "SIMULATED",
                    now,
                    now,
                ),
                (
                    "UGV-SIM-001",
                    "Reference UGV · Inspection Simulator",
                    "ground_robot",
                    "simulator",
                    "READY_SIMULATED",
                    json_dumps(["inspect_zone"]),
                    "Field A / Service Lane",
                    "SIMULATED",
                    now,
                    now,
                ),
                (
                    "IRR-CTRL-READONLY",
                    "Irrigation Controller · Manual Registration",
                    "fixed_automation",
                    "manual_only",
                    "READ_ONLY_UNVERIFIED",
                    json_dumps(["manual:review_only"]),
                    "Pump Room",
                    "MANUAL",
                    now,
                    now,
                ),
            ]
            conn.executemany(
                """INSERT INTO assets
                (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                assets,
            )
            conn.execute(
                """INSERT INTO observations
                (id,source_id,asset_id,observed_at,received_at,quantity,value,unit,location_json,
                 calibration_ref,quality_flags_json,provenance_json,schema_version,evidence_class,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    sample.observation_id,
                    sample.source_id,
                    sample.asset_id,
                    sample.observed_at,
                    sample.received_at,
                    sample.quantity,
                    sample.value,
                    sample.unit,
                    json_dumps(sample.location),
                    sample.calibration_ref,
                    json_dumps(sample.quality_flags),
                    json_dumps(sample.provenance),
                    sample.schema_version,
                    sample.evidence_class,
                    now,
                ),
            )
            self._audit(
                conn,
                "system:bootstrap",
                "DEMO_DATA_SEEDED",
                "system",
                "local-demo",
                {"assets": 3, "observations": 1, "evidence_class": "SIMULATED"},
            )

    def _audit(
        self,
        conn: sqlite3.Connection,
        actor_id: str,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at)
            VALUES (?,?,?,?,?,?,?)""",
            (new_id("audit"), actor_id, action, entity_type, entity_id, json_dumps(details or {}), utc_now()),
        )

    def _mission_event(
        self,
        conn: sqlite3.Connection,
        mission_id: str,
        event_type: str,
        from_state: str | None,
        to_state: str | None,
        actor_id: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            """INSERT INTO mission_events
            (id,mission_id,event_type,from_state,to_state,actor_id,payload_json,occurred_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (
                new_id("mev"),
                mission_id,
                event_type,
                from_state,
                to_state,
                actor_id,
                json_dumps(payload or {}),
                utc_now(),
            ),
        )

    def _transition(
        self,
        conn: sqlite3.Connection,
        mission_id: str,
        target: str,
        actor_id: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        row = conn.execute("SELECT status FROM missions WHERE id=?", (mission_id,)).fetchone()
        if row is None:
            raise ServiceError("Mission was not found.", 404, "mission_not_found")
        current = str(row["status"])
        try:
            assert_transition(current, target)
        except InvalidTransition as exc:
            raise ServiceError(str(exc), 409, "invalid_state_transition") from exc
        now = utc_now()
        conn.execute(
            "UPDATE missions SET status=?, version=version+1, updated_at=? WHERE id=?",
            (target, now, mission_id),
        )
        self._mission_event(conn, mission_id, "STATE_TRANSITION", current, target, actor_id, payload)
        self._audit(
            conn,
            actor_id,
            "MISSION_STATE_CHANGED",
            "mission",
            mission_id,
            {"from": current, "to": target, **(payload or {})},
        )

    @staticmethod
    def _asset_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "asset_type": row["asset_type"],
            "integration_mode": row["integration_mode"],
            "status": row["status"],
            "capabilities": json_loads(row["capabilities_json"], []),
            "location": row["location"],
            "source_label": row["source_label"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _observation_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            freshness = max(0.0, (datetime.now(timezone.utc) - _parse_time(row["received_at"])).total_seconds())
        except (ValueError, TypeError):
            freshness = None
        return {
            "id": row["id"],
            "source_id": row["source_id"],
            "asset_id": row["asset_id"],
            "observed_at": row["observed_at"],
            "received_at": row["received_at"],
            "quantity": row["quantity"],
            "value": row["value"],
            "unit": row["unit"],
            "location": json_loads(row["location_json"], None),
            "calibration_ref": row["calibration_ref"],
            "quality_flags": json_loads(row["quality_flags_json"], []),
            "provenance": json_loads(row["provenance_json"], {}),
            "schema_version": row["schema_version"],
            "evidence_class": row["evidence_class"],
            "freshness_seconds": round(freshness, 2) if freshness is not None else None,
        }

    def safety_status(self) -> dict[str, Any]:
        """Return the persisted software dispatch inhibit; this is not a physical E-stop."""
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM site_control_state WHERE id='global'").fetchone()
        if row is None:
            raise ServiceError("Site control state is not initialized.", 503, "safety_state_unavailable")
        return {
            "dispatch_inhibited": bool(row["dispatch_inhibited"]),
            "state": "INHIBITED" if row["dispatch_inhibited"] else "DISPATCH_ENABLED",
            "reason": row["reason"],
            "changed_by": row["changed_by"],
            "updated_at": row["updated_at"],
            "scope": "LOCAL_SOFTWARE_DISPATCH_ONLY",
            "physical_estop_available": False,
            "physical_stop_claim": False,
            "note": "This software inhibit blocks new FarmWeave command reservations only. It does not stop an already moving device and is not a physical emergency stop.",
        }

    def set_dispatch_inhibit(self, enabled: Any, reason: Any, actor: str = "local_operator") -> dict[str, Any]:
        if not isinstance(enabled, bool):
            raise ServiceError("enabled must be a boolean.", 400, "invalid_dispatch_inhibit")
        normalized_reason = str(reason or "").strip()
        if len(normalized_reason) < 6 or len(normalized_reason) > 500:
            raise ServiceError("A reason between 6 and 500 characters is required.", 400, "dispatch_inhibit_reason_required")
        actor = str(actor or "").strip()
        if not actor or len(actor) > 120:
            raise ServiceError("A valid actor identity is required.", 400, "invalid_actor")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT dispatch_inhibited FROM site_control_state WHERE id='global'").fetchone()
            if row is None:
                raise ServiceError("Site control state is not initialized.", 503, "safety_state_unavailable")
            previous = bool(row["dispatch_inhibited"])
            conn.execute(
                """UPDATE site_control_state SET dispatch_inhibited=?, reason=?, changed_by=?, updated_at=?
                   WHERE id='global'""",
                (int(enabled), normalized_reason, actor, now),
            )
            if previous != enabled:
                self._audit(
                    conn, actor,
                    "SOFTWARE_DISPATCH_INHIBIT_ENABLED" if enabled else "SOFTWARE_DISPATCH_INHIBIT_RELEASED",
                    "site_control", "global",
                    {"previous": previous, "dispatch_inhibited": enabled, "reason": normalized_reason,
                     "scope": "LOCAL_SOFTWARE_DISPATCH_ONLY"},
                )
            else:
                self._audit(conn, actor, "SOFTWARE_DISPATCH_INHIBIT_CONFIRMED", "site_control", "global",
                            {"dispatch_inhibited": enabled, "reason": normalized_reason})
        return self.safety_status()

    def health(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "version": settings.APP_VERSION, "mode": "LOCAL_DEMO", "database": "sqlite"}

    def settings_summary(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            robot_adapters = conn.execute(
                "SELECT id,lifecycle_status AS state,adapter_version AS version,protocol_family FROM robot_adapters ORDER BY adapter_kind,name"
            ).fetchall()
        return {
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": "LOCAL_DEMO",
            "data_mode": "SIMULATED + EXTERNAL_REPORTED",
            "database": "SQLite",
            "model_gateway": self.model_gateway.status(),
            "test_agent_gateway": {
                "configured": bool(settings.TEST_AGENT_BASE_URL),
                "transport": "REST_ADAPTER",
                "authority": "ADVISORY_ONLY",
                "note": "An explicit server-side endpoint is required; candidate metadata alone never opens a connection.",
            },
            "device_heartbeat_stale_after_seconds": settings.DEVICE_HEARTBEAT_STALE_AFTER_SECONDS,
            "robot_adapters": [dict(row) for row in robot_adapters],
            "sensor_adapters": [
                {
                    **descriptor,
                    "conformance": run_sensor_adapter_conformance(
                        self.sensor_adapter_registry.get(descriptor["adapter_id"]),
                        probe_read=False,
                    ),
                }
                for descriptor in self.sensor_adapter_registry.describe()
            ] + [
                {
                    "id": "farmweave.sensor-connect.rest-json",
                    "state": "LOCAL_INGRESS_AVAILABLE",
                    "version": "0.3.0",
                    "scope": "EXTERNAL_REPORTED_ONLY",
                    "identity_verified": False,
                },
            ],
            "security_note": "Local-only development build. Do not expose to a network without authentication, TLS and a site security review.",
        }

    def list_assets(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM assets ORDER BY asset_type, name").fetchall()
            return [self._asset_dict(row) for row in rows]

    def create_asset(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        asset_type = str(payload.get("asset_type", "other")).strip().lower()
        location = str(payload.get("location", "")).strip() or None
        if not name or len(name) > 120:
            raise ServiceError("Enter an asset name between 1 and 120 characters.")
        allowed_types = {"sensor", "ground_robot", "uav", "tractor", "robotic_arm", "fixed_automation", "other"}
        if asset_type not in allowed_types:
            raise ServiceError("Unsupported asset type.")
        asset_id = new_id("ASSET").upper()
        now = utc_now()
        # New manual registrations are always read-only/manual until the full
        # integration acceptance gate is completed; no control skills are granted.
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO assets
                (id,name,asset_type,integration_mode,status,capabilities_json,location,source_label,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    asset_id,
                    name,
                    asset_type,
                    "manual_only",
                    "READ_ONLY_UNVERIFIED",
                    json_dumps(["manual:review_only"]),
                    location,
                    "MANUAL",
                    now,
                    now,
                ),
            )
            self._audit(conn, "local_operator", "ASSET_REGISTERED_MANUAL_ONLY", "asset", asset_id, {"type": asset_type})
            row = conn.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
            return self._asset_dict(row)

    def seed_robot_adapter_catalog(self) -> None:
        """Register the built-in simulator as a simulator, never as a physical driver."""
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT OR IGNORE INTO robot_adapters
                (id,name,protocol_family,vendor,adapter_version,support_status,documentation_ref,
                 declared_capabilities_json,adapter_kind,lifecycle_status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "adapter-sim-inspection-v1",
                    "FarmWeave Reference Inspection Simulator",
                    "SIMULATOR",
                    "FarmWeave",
                    "0.1.0",
                    "INTERNAL_MAINTAINED",
                    "app/gateways/robot/simulator.py",
                    json_dumps(["inspect_zone"]),
                    "BUILT_IN_SIMULATOR",
                    "SIMULATOR_ONLY",
                    now,
                    now,
                ),
            )
            asset = conn.execute("SELECT id FROM assets WHERE id='UGV-SIM-001'").fetchone()
            if asset:
                conn.execute(
                    """INSERT OR IGNORE INTO robot_integrations
                    (id,asset_id,adapter_id,lifecycle_status,discovery_level,read_access,task_interface,
                     control_scope,evidence_level,safety_assurance,connectivity,support_status,notes,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        "integration-simulator-ugv-sim-001",
                        "UGV-SIM-001",
                        "adapter-sim-inspection-v1",
                        "SIMULATOR_ONLY",
                        "SIMULATOR_SEEDED",
                        "SIMULATED",
                        "SIMULATED_TASK_INTERFACE",
                        "SIMULATOR_ONLY",
                        "SIMULATED",
                        "NOT_A_SAFETY_ASSESSMENT",
                        "LOCAL_PROCESS",
                        "INTERNAL_MAINTAINED",
                        "Reference simulator only. No physical robot or OEM interface is connected.",
                        now,
                        now,
                    ),
                )
                for check_key, _ in ROBOT_ACCEPTANCE_CHECKS:
                    conn.execute(
                        """INSERT OR IGNORE INTO robot_integration_checks
                        (id,integration_id,check_key,status,evidence_class,evidence_ref,notes,checked_by,checked_at)
                        VALUES (?,?,?,?,?,?,?,?,?)""",
                        (new_id("rchk"), "integration-simulator-ugv-sim-001", check_key, "NOT_ASSESSED", "NONE", "", "Simulator record; acceptance checks do not apply as physical evidence.", "system:bootstrap", now),
                    )

    @staticmethod
    def _robot_adapter_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "protocol_family": row["protocol_family"],
            "vendor": row["vendor"],
            "adapter_version": row["adapter_version"],
            "support_status": row["support_status"],
            "documentation_ref": row["documentation_ref"],
            "declared_capabilities": json_loads(row["declared_capabilities_json"], []),
            "adapter_kind": row["adapter_kind"],
            "lifecycle_status": row["lifecycle_status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _robot_check_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "check_key": row["check_key"],
            "status": row["status"],
            "evidence_class": row["evidence_class"],
            "evidence_ref": row["evidence_ref"],
            "notes": row["notes"],
            "checked_by": row["checked_by"],
            "checked_at": row["checked_at"],
        }

    def _robot_integration_dict(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        checks = conn.execute(
            "SELECT * FROM robot_integration_checks WHERE integration_id=? ORDER BY rowid", (row["id"],)
        ).fetchall()
        asset = conn.execute("SELECT id,name,asset_type,status,integration_mode FROM assets WHERE id=?", (row["asset_id"],)).fetchone()
        adapter = conn.execute("SELECT * FROM robot_adapters WHERE id=?", (row["adapter_id"],)).fetchone()
        passed = sum(1 for item in checks if item["status"] == "PASS")
        return {
            "id": row["id"],
            "asset_id": row["asset_id"],
            "adapter_id": row["adapter_id"],
            "lifecycle_status": row["lifecycle_status"],
            "discovery_level": row["discovery_level"],
            "read_access": row["read_access"],
            "task_interface": row["task_interface"],
            "control_scope": row["control_scope"],
            "evidence_level": row["evidence_level"],
            "safety_assurance": row["safety_assurance"],
            "connectivity": row["connectivity"],
            "support_status": row["support_status"],
            "notes": row["notes"],
            "reviewed_by": row["reviewed_by"],
            "review_reason": row["review_reason"],
            "reviewed_at": row["reviewed_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "check_count": len(checks),
            "checks_passed": passed,
            "checks": [self._robot_check_dict(item) for item in checks],
            "asset": dict(asset) if asset else None,
            "adapter": self._robot_adapter_dict(adapter) if adapter else None,
        }

    @staticmethod
    def _heartbeat_details(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict) or len(payload) > 8:
            raise ServiceError("Heartbeat details must be a small JSON object.", 400, "invalid_heartbeat_details")
        allowed = {"firmware_version", "battery_percent", "uptime_seconds", "link_quality", "transport_state", "reported_device_state"}
        if set(payload) - allowed:
            raise ServiceError("Heartbeat details contain unsupported fields.", 400, "invalid_heartbeat_details")
        result: dict[str, Any] = {}
        for key, value in payload.items():
            if key in {"firmware_version", "transport_state", "reported_device_state"}:
                if not isinstance(value, str) or not value.strip() or len(value) > 80 or any(ord(char) < 32 for char in value):
                    raise ServiceError(f"Heartbeat detail '{key}' must be short non-empty text.", 400, "invalid_heartbeat_details")
                result[key] = value.strip()
            elif key == "battery_percent" or key == "link_quality":
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 100:
                    raise ServiceError(f"Heartbeat detail '{key}' must be a finite number from 0 to 100.", 400, "invalid_heartbeat_details")
                result[key] = float(value)
            elif key == "uptime_seconds":
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ServiceError("Heartbeat uptime_seconds must be a finite non-negative number.", 400, "invalid_heartbeat_details")
                result[key] = float(value)
        return result

    def ingest_robot_heartbeat(self, payload: dict[str, Any], now: str | None = None) -> dict[str, Any]:
        """Store an unverified, bridge-reported heartbeat for a non-simulator integration."""
        allowed = {"integration_id", "source_id", "external_event_id", "sequence_no", "connection_state", "observed_at", "details"}
        if set(payload) - allowed:
            raise ServiceError("Heartbeat contains unsupported top-level fields.", 400, "invalid_heartbeat")
        integration_id = payload.get("integration_id")
        source_id = payload.get("source_id")
        event_id = payload.get("external_event_id")
        connection_state = payload.get("connection_state")
        observed_at = payload.get("observed_at")
        sequence_no = payload.get("sequence_no")
        for field, value, maximum in (
            ("integration_id", integration_id, 80), ("source_id", source_id, 120),
            ("external_event_id", event_id, 160), ("connection_state", connection_state, 20),
            ("observed_at", observed_at, 64),
        ):
            if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(char) < 32 for char in value):
                raise ServiceError(f"{field} must be non-empty bounded text.", 400, "invalid_heartbeat")
        if connection_state not in {"ONLINE", "DEGRADED", "OFFLINE"}:
            raise ServiceError("connection_state must be ONLINE, DEGRADED or OFFLINE.", 400, "invalid_heartbeat_state")
        if isinstance(sequence_no, bool) or not isinstance(sequence_no, int) or not 1 <= sequence_no <= 2**53 - 1:
            raise ServiceError("sequence_no must be a positive safe integer.", 400, "invalid_heartbeat_sequence")
        details = self._heartbeat_details(payload.get("details", {}))
        try:
            observed = _parse_time(observed_at)
            current = _parse_time(now) if now else datetime.now(timezone.utc)
        except (TypeError, ValueError) as exc:
            raise ServiceError("Heartbeat timestamps must be ISO-8601 values.", 400, "invalid_heartbeat_time") from exc
        if observed.tzinfo is None or observed.utcoffset() is None or current.tzinfo is None or current.utcoffset() is None:
            raise ServiceError("Heartbeat timestamps must include a timezone.", 400, "invalid_heartbeat_time")
        if (observed - current).total_seconds() > 300:
            raise ServiceError("Heartbeat observed_at is too far in the future.", 400, "future_heartbeat")

        canonical = {
            "integration_id": integration_id.strip(), "source_id": source_id.strip(),
            "external_event_id": event_id.strip(), "sequence_no": sequence_no,
            "connection_state": connection_state, "observed_at": observed.isoformat(),
            "details": details,
        }
        fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        received_at = utc_now()
        with self.db.transaction(immediate=True) as conn:
            integration = conn.execute(
                """SELECT ri.*,ra.adapter_kind,a.asset_type FROM robot_integrations ri
                   JOIN robot_adapters ra ON ra.id=ri.adapter_id
                   JOIN assets a ON a.id=ri.asset_id WHERE ri.id=?""",
                (integration_id.strip(),),
            ).fetchone()
            if integration is None:
                raise ServiceError("Robot integration was not found.", 404, "robot_integration_not_found")
            if integration["adapter_kind"] == "BUILT_IN_SIMULATOR" or integration["lifecycle_status"] == "SIMULATOR_ONLY":
                raise ServiceError("External heartbeat ingress is not used for the built-in simulator.", 409, "simulator_heartbeat_rejected")
            if integration["asset_type"] not in ROBOT_ASSET_TYPES:
                raise ServiceError("The linked asset is not a robotic asset.", 409, "heartbeat_asset_not_robotic")

            existing = conn.execute(
                "SELECT * FROM device_heartbeats WHERE source_id=? AND external_event_id=?",
                (source_id.strip(), event_id.strip()),
            ).fetchone()
            if existing:
                if existing["payload_fingerprint"] != fingerprint:
                    raise ServiceError("Heartbeat event identity was reused with different content.", 409, "heartbeat_idempotency_conflict")
                return {"duplicate": True, "heartbeat": self._heartbeat_dict(existing)}

            latest = conn.execute(
                """SELECT sequence_no FROM device_heartbeats
                   WHERE integration_id=? AND source_id=? ORDER BY sequence_no DESC LIMIT 1""",
                (integration_id.strip(), source_id.strip()),
            ).fetchone()
            if latest and sequence_no <= int(latest["sequence_no"]):
                raise ServiceError("Heartbeat sequence must increase for this integration and source.", 409, "heartbeat_sequence_replay")

            heartbeat_id = new_id("HB")
            conn.execute(
                """INSERT INTO device_heartbeats
                   (id,integration_id,asset_id,adapter_id,source_id,external_event_id,sequence_no,
                    connection_state,observed_at,received_at,evidence_class,payload_fingerprint,details_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,'EXTERNAL_REPORTED',?,?)""",
                (heartbeat_id, integration["id"], integration["asset_id"], integration["adapter_id"],
                 source_id.strip(), event_id.strip(), sequence_no, connection_state, observed.isoformat(),
                 received_at, fingerprint, json_dumps(details)),
            )
            self._audit(conn, "external_bridge:unverified", "ROBOT_HEARTBEAT_RECEIVED", "robot_integration", integration["id"], {
                "heartbeat_id": heartbeat_id, "source_id": source_id.strip(), "sequence_no": sequence_no,
                "connection_state_reported": connection_state, "evidence_class": "EXTERNAL_REPORTED",
                "identity_authenticated": False,
            })
            row = conn.execute("SELECT * FROM device_heartbeats WHERE id=?", (heartbeat_id,)).fetchone()
            return {"duplicate": False, "heartbeat": self._heartbeat_dict(row)}

    @staticmethod
    def _heartbeat_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "integration_id": row["integration_id"], "asset_id": row["asset_id"],
            "adapter_id": row["adapter_id"], "source_id": row["source_id"],
            "external_event_id": row["external_event_id"], "sequence_no": row["sequence_no"],
            "connection_state_reported": row["connection_state"], "observed_at": row["observed_at"],
            "received_at": row["received_at"], "evidence_class": row["evidence_class"],
            "details": json_loads(row["details_json"], {}), "identity_authenticated": False,
        }

    def device_status_overview(self, stale_after_seconds: float | None = None, now: str | None = None) -> dict[str, Any]:
        threshold = settings.DEVICE_HEARTBEAT_STALE_AFTER_SECONDS if stale_after_seconds is None else stale_after_seconds
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not 5 <= threshold <= 3600:
            raise ServiceError("Heartbeat stale threshold must be between 5 and 3600 seconds.", 400, "invalid_heartbeat_threshold")
        try:
            current = _parse_time(now) if now else datetime.now(timezone.utc)
        except (TypeError, ValueError) as exc:
            raise ServiceError("Current time must be ISO-8601.", 400, "invalid_heartbeat_time") from exc
        if current.tzinfo is None or current.utcoffset() is None:
            raise ServiceError("Current time must include a timezone.", 400, "invalid_heartbeat_time")
        with self.db.connection() as conn:
            integrations = conn.execute(
                """SELECT ri.id AS integration_id,ri.asset_id,ri.adapter_id,ri.lifecycle_status,
                          a.name AS asset_name,a.asset_type,ra.name AS adapter_name,ra.protocol_family,ra.adapter_kind
                   FROM robot_integrations ri JOIN assets a ON a.id=ri.asset_id
                   JOIN robot_adapters ra ON ra.id=ri.adapter_id
                   WHERE ra.adapter_kind!='BUILT_IN_SIMULATOR' ORDER BY a.name"""
            ).fetchall()
            statuses = []
            for integration in integrations:
                row = conn.execute(
                    "SELECT * FROM device_heartbeats WHERE integration_id=? ORDER BY received_at DESC, sequence_no DESC LIMIT 1",
                    (integration["integration_id"],),
                ).fetchone()
                if row is None:
                    liveness = "NO_HEARTBEAT"
                    age = None
                    reported = None
                    last = None
                else:
                    try:
                        observed_age = (current - _parse_time(row["observed_at"])).total_seconds()
                        received_age = (current - _parse_time(row["received_at"])).total_seconds()
                        age_value = max(0.0, observed_age)
                        receive_age_value = max(0.0, received_age)
                    except (TypeError, ValueError):
                        age_value = None
                        receive_age_value = None
                    age = round(age_value, 2) if age_value is not None else None
                    reported = row["connection_state"]
                    is_stale = (
                        age_value is None or receive_age_value is None
                        or age_value > threshold or receive_age_value > threshold
                    )
                    if is_stale:
                        liveness = "STALE_REPORT"
                    else:
                        liveness = {
                            "ONLINE": "RECENT_REPORT_ONLINE", "DEGRADED": "RECENT_REPORT_DEGRADED",
                            "OFFLINE": "RECENT_REPORT_OFFLINE",
                        }[reported]
                    last = self._heartbeat_dict(row)
                statuses.append({
                    "integration_id": integration["integration_id"], "asset_id": integration["asset_id"],
                    "asset_name": integration["asset_name"], "asset_type": integration["asset_type"],
                    "adapter_id": integration["adapter_id"], "adapter_name": integration["adapter_name"],
                    "protocol_family": integration["protocol_family"], "adapter_kind": integration["adapter_kind"],
                    "integration_status": integration["lifecycle_status"], "liveness": liveness,
                    "last_reported_connection_state": reported, "age_seconds": age,
                    "receive_age_seconds": round(receive_age_value, 2) if row is not None and receive_age_value is not None else None,
                    "last_heartbeat": last, "evidence_class": "EXTERNAL_REPORTED" if last else "NONE",
                    "identity_authenticated": False, "physical_device_verified": False,
                })
        return {
            "stale_after_seconds": float(threshold), "devices": statuses,
            "summary": {
                "integrations_total": len(statuses),
                "no_heartbeat": sum(1 for item in statuses if item["liveness"] == "NO_HEARTBEAT"),
                "stale_reports": sum(1 for item in statuses if item["liveness"] == "STALE_REPORT"),
                "recent_reported_online": sum(1 for item in statuses if item["liveness"] == "RECENT_REPORT_ONLINE"),
                "recent_reported_degraded": sum(1 for item in statuses if item["liveness"] == "RECENT_REPORT_DEGRADED"),
                "recent_reported_offline": sum(1 for item in statuses if item["liveness"] == "RECENT_REPORT_OFFLINE"),
            },
            "interpretation": "Bridge-reported status only. No device identity authentication or physical connectivity verification is performed.",
        }

    def run_robot_adapter_conformance(self, adapter_id: str) -> dict[str, Any]:
        try:
            adapter = self.robot_adapter_registry.get(adapter_id)
        except KeyError as exc:
            raise ServiceError("Adapter is not present in the trusted in-process runtime allowlist.", 404, "runtime_adapter_not_found") from exc
        result = run_adapter_conformance(adapter)
        if not result.get("asset_id") or not isinstance(result.get("asset_id"), str):
            raise ServiceError("The runtime adapter did not expose a valid asset identity.", 409, "conformance_asset_missing")
        with self.db.transaction(immediate=True) as conn:
            asset = conn.execute("SELECT id FROM assets WHERE id=?", (result["asset_id"],)).fetchone()
            registered = conn.execute("SELECT id FROM robot_adapters WHERE id=?", (adapter_id,)).fetchone()
            if asset is None or registered is None:
                raise ServiceError("Runtime adapter identity is not represented in the asset and adapter registries.", 409, "conformance_identity_unregistered")
            run_id = new_id("CONF")
            created_at = utc_now()
            result["run_id"] = run_id
            result["created_at"] = created_at
            conn.execute(
                """INSERT INTO adapter_conformance_runs
                   (id,adapter_id,asset_id,status,checks_passed,checks_total,result_json,created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (run_id, adapter_id, result["asset_id"], result["status"], result["checks_passed"],
                 result["checks_total"], json_dumps(result), created_at),
            )
            self._audit(conn, "local_operator", "ROBOT_ADAPTER_CONFORMANCE_RUN", "robot_adapter", adapter_id, {
                "run_id": run_id, "status": result["status"], "checks_passed": result["checks_passed"],
                "checks_total": result["checks_total"], "dispatch_invoked": False,
                "execution_authorized": False,
            })
            conn.execute(
                "DELETE FROM adapter_conformance_runs WHERE id NOT IN (SELECT id FROM adapter_conformance_runs ORDER BY created_at DESC LIMIT 500)"
            )
        return result

    def list_robot_adapter_conformance_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("Conformance history limit must be between 1 and 100.", 400, "invalid_limit")
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT id,adapter_id,asset_id,status,checks_passed,checks_total,result_json,created_at FROM adapter_conformance_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**dict(row), "result": json_loads(row["result_json"], {})} for row in rows]

    def robot_connect_overview(self) -> dict[str, Any]:
        # Adapter health calls are deliberately made outside any SQLite
        # connection/transaction. A future device adapter may perform bounded
        # I/O here and must not hold database resources while doing so.
        runtime_adapters = []
        for descriptor in self.robot_adapter_registry.describe():
            runtime_adapter = self.robot_adapter_registry.get(descriptor["adapter_id"])
            try:
                snapshot = asdict(runtime_adapter.health_snapshot(descriptor["asset_id"]))
            except Exception as exc:
                snapshot = {
                    "adapter_id": descriptor["adapter_id"],
                    "asset_id": descriptor["asset_id"],
                    "connection_state": "UNKNOWN",
                    "observed_at": utc_now(),
                    "evidence_class": "NONE",
                    "physical_device_connected": descriptor["physical_device_connected"],
                    "details": {"health_error_type": type(exc).__name__},
                }
            runtime_adapters.append({**descriptor, "health": snapshot})

        with self.db.connection() as conn:
            adapter_rows = conn.execute("SELECT * FROM robot_adapters ORDER BY adapter_kind, name").fetchall()
            integration_rows = conn.execute("SELECT * FROM robot_integrations ORDER BY updated_at DESC").fetchall()
            robot_assets = conn.execute(
                "SELECT id,name,asset_type,status,integration_mode FROM assets WHERE asset_type IN ('ground_robot','uav','tractor','robotic_arm','fixed_automation') ORDER BY name"
            ).fetchall()
            adapters = [self._robot_adapter_dict(row) for row in adapter_rows]
            integrations = [self._robot_integration_dict(conn, row) for row in integration_rows]
            return {
                "adapters": adapters,
                "integrations": integrations,
                "runtime_adapters": runtime_adapters,
                "device_status": self.device_status_overview(),
                "conformance_runs": self.list_robot_adapter_conformance_runs(10),
                "robot_assets": [dict(row) for row in robot_assets],
                "acceptance_checks": [
                    {"key": key, "label": label} for key, label in ROBOT_ACCEPTANCE_CHECKS
                ],
                "summary": {
                    "adapters_total": len(adapters),
                    "integration_records": len(integrations),
                    "operator_reviewed": sum(1 for item in integrations if item["lifecycle_status"] == "OPERATOR_REVIEWED"),
                    "physical_adapters": sum(1 for item in adapters if item["adapter_kind"] != "BUILT_IN_SIMULATOR"),
                    "runtime_adapters_loaded": len(runtime_adapters),
                },
                "control_policy": "NO_PHYSICAL_COMMAND_PATH_FROM_ROBOT_CONNECT_ASSESSMENT",
            }

    def register_robot_adapter(self, payload: dict[str, Any]) -> dict[str, Any]:
        def text_field(name: str, maximum: int, required: bool = False) -> str | None:
            value = payload.get(name)
            if value is None and not required:
                return None
            if not isinstance(value, str):
                raise ServiceError(f"{name} must be text.", 400, "invalid_robot_adapter")
            value = value.strip()
            if required and not value:
                raise ServiceError(f"{name} is required.", 400, "invalid_robot_adapter")
            if len(value) > maximum or any(ord(char) < 32 for char in value):
                raise ServiceError(f"{name} exceeds its allowed length or contains control characters.", 400, "invalid_robot_adapter")
            return value or None

        name = text_field("name", 120, True)
        protocol = text_field("protocol_family", 30, True).upper()
        if protocol not in ROBOT_PROTOCOL_FAMILIES:
            raise ServiceError("Unsupported protocol family.", 400, "unsupported_robot_protocol")
        version = text_field("adapter_version", 40, True)
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?", version or ""):
            raise ServiceError("Adapter version must use a semantic version such as 0.1.0.", 400, "invalid_adapter_version")
        vendor = text_field("vendor", 120)
        documentation_ref = text_field("documentation_ref", 300)
        support_status = text_field("support_status", 30) or "UNASSESSED"
        support_status = support_status.upper()
        if support_status not in ROBOT_SUPPORT_STATUSES:
            raise ServiceError("Unsupported adapter support status.", 400, "invalid_adapter_support_status")
        capabilities = payload.get("declared_capabilities", [])
        if not isinstance(capabilities, list) or len(capabilities) > 30:
            raise ServiceError("declared_capabilities must be an array of up to 30 items.", 400, "invalid_adapter_capabilities")
        clean_capabilities: list[str] = []
        for capability in capabilities:
            if not isinstance(capability, str) or not capability.strip() or len(capability.strip()) > 80:
                raise ServiceError("Each declared capability must be non-empty text up to 80 characters.", 400, "invalid_adapter_capabilities")
            normalized = capability.strip()
            if normalized not in clean_capabilities:
                clean_capabilities.append(normalized)
        now = utc_now()
        adapter_id = new_id("RADP")
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO robot_adapters
                (id,name,protocol_family,vendor,adapter_version,support_status,documentation_ref,
                 declared_capabilities_json,adapter_kind,lifecycle_status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (adapter_id, name, protocol, vendor, version, support_status, documentation_ref,
                 json_dumps(clean_capabilities), "EXTERNAL_CANDIDATE", "REGISTERED_UNVERIFIED", now, now),
            )
            self._audit(conn, "local_operator", "ROBOT_ADAPTER_REGISTERED_UNVERIFIED", "robot_adapter", adapter_id,
                        {"protocol_family": protocol, "adapter_kind": "EXTERNAL_CANDIDATE", "control_enabled": False})
            row = conn.execute("SELECT * FROM robot_adapters WHERE id=?", (adapter_id,)).fetchone()
            return self._robot_adapter_dict(row)

    def create_robot_integration(self, payload: dict[str, Any]) -> dict[str, Any]:
        asset_id = str(payload.get("asset_id", "")).strip()
        adapter_id = str(payload.get("adapter_id", "")).strip()
        notes = payload.get("notes", "")
        if not asset_id or not adapter_id:
            raise ServiceError("Choose both a robot asset and an adapter.", 400, "invalid_robot_integration")
        if not isinstance(notes, str) or len(notes) > 1000:
            raise ServiceError("Integration notes must be text up to 1000 characters.", 400, "invalid_robot_integration")
        now = utc_now()
        integration_id = new_id("RINT")
        with self.db.transaction(immediate=True) as conn:
            asset = conn.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
            if asset is None:
                raise ServiceError("Robot asset was not found.", 404, "robot_asset_not_found")
            if asset["asset_type"] not in ROBOT_ASSET_TYPES:
                raise ServiceError("Selected asset is not a robot or automation asset.", 400, "asset_not_robotic")
            adapter = conn.execute("SELECT * FROM robot_adapters WHERE id=?", (adapter_id,)).fetchone()
            if adapter is None:
                raise ServiceError("Robot adapter was not found.", 404, "robot_adapter_not_found")
            existing = conn.execute("SELECT id FROM robot_integrations WHERE asset_id=? AND adapter_id=?", (asset_id, adapter_id)).fetchone()
            if existing:
                raise ServiceError("This asset already has an integration record for the selected adapter.", 409, "robot_integration_exists")
            simulator_pair = adapter["adapter_kind"] == "BUILT_IN_SIMULATOR"
            lifecycle = "SIMULATOR_ONLY" if simulator_pair else "MANUAL_ONLY"
            read_access = "SIMULATED" if simulator_pair else "NONE"
            task_interface = "SIMULATED_TASK_INTERFACE" if simulator_pair else "NONE"
            evidence_level = "SIMULATED" if simulator_pair else "NONE"
            safety_assurance = "NOT_A_SAFETY_ASSESSMENT" if simulator_pair else "UNASSESSED"
            conn.execute(
                """INSERT INTO robot_integrations
                (id,asset_id,adapter_id,lifecycle_status,discovery_level,read_access,task_interface,
                 control_scope,evidence_level,safety_assurance,connectivity,support_status,notes,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (integration_id, asset_id, adapter_id, lifecycle, "MANUALLY_REGISTERED", read_access, task_interface,
                 "NO_WRITE", evidence_level, safety_assurance, "LOCAL_PROCESS" if simulator_pair else "UNKNOWN",
                 adapter["support_status"], notes.strip(), now, now),
            )
            for check_key, _ in ROBOT_ACCEPTANCE_CHECKS:
                conn.execute(
                    """INSERT INTO robot_integration_checks
                    (id,integration_id,check_key,status,evidence_class,evidence_ref,notes,checked_by,checked_at)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (new_id("rchk"), integration_id, check_key, "NOT_ASSESSED", "NONE", "", "", "local_operator", now),
                )
            self._audit(conn, "local_operator", "ROBOT_INTEGRATION_CREATED_MANUAL_ONLY", "robot_integration", integration_id,
                        {"asset_id": asset_id, "adapter_id": adapter_id, "control_scope": "NO_WRITE", "lifecycle_status": lifecycle})
            row = conn.execute("SELECT * FROM robot_integrations WHERE id=?", (integration_id,)).fetchone()
            return self._robot_integration_dict(conn, row)

    def update_robot_integration_checks(self, integration_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        submitted = payload.get("checks")
        if not isinstance(submitted, list) or not submitted or len(submitted) > len(ROBOT_ACCEPTANCE_CHECKS):
            raise ServiceError("checks must contain one or more acceptance-check records.", 400, "invalid_robot_checks")
        expected = {key for key, _ in ROBOT_ACCEPTANCE_CHECKS}
        seen: set[str] = set()
        clean: list[dict[str, str]] = []
        allowed_statuses = {"NOT_ASSESSED", "PASS", "FAIL"}
        for item in submitted:
            if not isinstance(item, dict):
                raise ServiceError("Each acceptance check must be an object.", 400, "invalid_robot_checks")
            key = str(item.get("check_key", "")).strip()
            if key not in expected or key in seen:
                raise ServiceError("Unknown or duplicate acceptance check key.", 400, "invalid_robot_check_key")
            seen.add(key)
            status = str(item.get("status", "NOT_ASSESSED")).strip().upper()
            evidence_class = str(item.get("evidence_class", "NONE")).strip().upper()
            evidence_ref = item.get("evidence_ref", "")
            notes = item.get("notes", "")
            if status not in allowed_statuses or evidence_class not in ROBOT_EVIDENCE_CLASSES:
                raise ServiceError("Invalid acceptance-check status or evidence class.", 400, "invalid_robot_check_value")
            if not isinstance(evidence_ref, str) or len(evidence_ref) > 500 or not isinstance(notes, str) or len(notes) > 1000:
                raise ServiceError("Evidence reference or notes exceed the allowed limits.", 400, "invalid_robot_check_text")
            evidence_ref = evidence_ref.strip()
            notes = notes.strip()
            if status == "PASS" and (not evidence_ref or evidence_class == "NONE"):
                raise ServiceError("A passing check requires an evidence class and evidence reference.", 400, "robot_check_evidence_required")
            if key == "real_integration_test_passed" and status == "PASS" and evidence_class not in ROBOT_REAL_TEST_EVIDENCE:
                raise ServiceError("The real integration test requires vendor sandbox, hardware-in-loop, field-pilot or production evidence.", 400, "real_integration_evidence_required")
            if status == "PASS" and evidence_class == "SIMULATED":
                raise ServiceError(
                    "Simulated evidence cannot pass a physical robot integration acceptance check.",
                    400,
                    "simulated_evidence_cannot_pass_physical_gate",
                )
            if status == "PASS" and evidence_class not in ROBOT_CHECK_EVIDENCE_ALLOWED[key]:
                raise ServiceError(
                    f"Evidence class {evidence_class} is not suitable for acceptance check {key}.",
                    400,
                    "robot_check_evidence_mismatch",
                )
            if status == "NOT_ASSESSED":
                evidence_class = "NONE"
                evidence_ref = ""
            clean.append({"check_key": key, "status": status, "evidence_class": evidence_class, "evidence_ref": evidence_ref, "notes": notes})

        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            integration = conn.execute("SELECT * FROM robot_integrations WHERE id=?", (integration_id,)).fetchone()
            if integration is None:
                raise ServiceError("Robot integration was not found.", 404, "robot_integration_not_found")
            if integration["lifecycle_status"] == "SIMULATOR_ONLY":
                raise ServiceError("The built-in simulator does not use the physical integration acceptance gate.", 409, "simulator_gate_not_applicable")
            for item in clean:
                conn.execute(
                    """UPDATE robot_integration_checks
                    SET status=?,evidence_class=?,evidence_ref=?,notes=?,checked_by='local_operator',checked_at=?
                    WHERE integration_id=? AND check_key=?""",
                    (item["status"], item["evidence_class"], item["evidence_ref"], item["notes"], now, integration_id, item["check_key"]),
                )
            checks = conn.execute("SELECT check_key,status FROM robot_integration_checks WHERE integration_id=?", (integration_id,)).fetchall()
            if any(item["status"] == "FAIL" for item in checks):
                lifecycle = "BLOCKED"
            elif checks and all(item["status"] == "PASS" for item in checks):
                lifecycle = "READY_FOR_REVIEW"
            elif any(item["status"] != "NOT_ASSESSED" for item in checks):
                lifecycle = "IN_REVIEW"
            else:
                lifecycle = "MANUAL_ONLY"
            conn.execute(
                "UPDATE robot_integrations SET lifecycle_status=?,reviewed_by=NULL,review_reason=NULL,reviewed_at=NULL,updated_at=? WHERE id=?",
                (lifecycle, now, integration_id),
            )
            self._audit(conn, "local_operator", "ROBOT_ACCEPTANCE_CHECKS_UPDATED", "robot_integration", integration_id,
                        {"updated_checks": [item["check_key"] for item in clean], "lifecycle_status": lifecycle, "control_scope": "NO_WRITE"})
            row = conn.execute("SELECT * FROM robot_integrations WHERE id=?", (integration_id,)).fetchone()
            return self._robot_integration_dict(conn, row)

    def review_robot_integration(self, integration_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        decision = str(payload.get("decision", "")).strip().upper()
        reason = payload.get("reason", "")
        reviewed_by = payload.get("reviewed_by", "local_operator")
        if decision not in {"APPROVE", "REJECT"}:
            raise ServiceError("Review decision must be APPROVE or REJECT.", 400, "invalid_robot_review")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000:
            raise ServiceError("A review reason between 1 and 1000 characters is required.", 400, "robot_review_reason_required")
        if not isinstance(reviewed_by, str) or not reviewed_by.strip() or len(reviewed_by.strip()) > 120:
            raise ServiceError("Reviewer identity must be text up to 120 characters.", 400, "invalid_robot_reviewer")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            integration = conn.execute("SELECT * FROM robot_integrations WHERE id=?", (integration_id,)).fetchone()
            if integration is None:
                raise ServiceError("Robot integration was not found.", 404, "robot_integration_not_found")
            if integration["lifecycle_status"] == "SIMULATOR_ONLY":
                raise ServiceError("Simulator records cannot be approved as physical integrations.", 409, "simulator_not_physically_approvable")
            checks = conn.execute("SELECT * FROM robot_integration_checks WHERE integration_id=?", (integration_id,)).fetchall()
            if decision == "APPROVE":
                checks_by_key = {item["check_key"]: item for item in checks}
                all_pass = (
                    set(checks_by_key) == {key for key, _ in ROBOT_ACCEPTANCE_CHECKS}
                    and all(
                        item["status"] == "PASS"
                        and item["evidence_ref"]
                        and item["evidence_class"] in ROBOT_CHECK_EVIDENCE_ALLOWED[item["check_key"]]
                        for item in checks
                    )
                )
                real_test = checks_by_key.get("real_integration_test_passed")
                if not all_pass or real_test is None or real_test["evidence_class"] not in ROBOT_REAL_TEST_EVIDENCE:
                    raise ServiceError("All ten acceptance checks must pass, including a non-simulated integration test, before review approval.", 409, "robot_acceptance_gate_incomplete")
                lifecycle = "OPERATOR_REVIEWED"
            else:
                lifecycle = "BLOCKED"
            conn.execute(
                """UPDATE robot_integrations SET lifecycle_status=?,reviewed_by=?,review_reason=?,reviewed_at=?,updated_at=?
                WHERE id=?""",
                (lifecycle, reviewed_by.strip(), reason.strip(), now, now, integration_id),
            )
            self._audit(conn, reviewed_by.strip(), "ROBOT_INTEGRATION_OPERATOR_REVIEWED" if decision == "APPROVE" else "ROBOT_INTEGRATION_REVIEW_REJECTED",
                        "robot_integration", integration_id,
                        {"decision": decision, "reason": reason.strip(), "lifecycle_status": lifecycle,
                         "control_scope": "NO_WRITE", "physical_command_enabled": False})
            row = conn.execute("SELECT * FROM robot_integrations WHERE id=?", (integration_id,)).fetchone()
            return self._robot_integration_dict(conn, row)

    def list_observations(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM observations ORDER BY observed_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._observation_dict(row) for row in rows]

    @staticmethod
    def _ingest_text(payload: dict[str, Any], field: str, maximum: int, required: bool = True) -> str | None:
        value = payload.get(field)
        if value is None and not required:
            return None
        if not isinstance(value, str):
            raise ServiceError(f"{field} must be a string.", 400, "invalid_observation_envelope")
        value = value.strip()
        if not value and required:
            raise ServiceError(f"{field} is required.", 400, "invalid_observation_envelope")
        if len(value) > maximum:
            raise ServiceError(f"{field} exceeds the {maximum}-character limit.", 400, "invalid_observation_envelope")
        if any(ord(char) < 32 for char in value):
            raise ServiceError(f"{field} contains unsupported control characters.", 400, "invalid_observation_envelope")
        return value or None

    @staticmethod
    def _normalise_external_time(value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ServiceError("observed_at must be a valid ISO 8601 timestamp.", 400, "invalid_observation_time") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ServiceError("observed_at must include a timezone offset (for example, Z).", 400, "timezone_required")
        now = datetime.now(timezone.utc)
        if parsed.astimezone(timezone.utc) > now + timedelta(minutes=5):
            raise ServiceError("observed_at is more than five minutes in the future.", 400, "future_observation_time")
        return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def ingest_external_observation(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Accept a canonical REST observation without asserting source authenticity.

        FarmWeave assigns received_at and evidence_class. The sender cannot label
        its own data as SIMULATED, HIL or physically validated.
        """
        allowed = {
            "external_event_id", "source_id", "asset_id", "observed_at",
            "quantity", "value", "unit", "location", "calibration_ref",
            "quality_flags", "provenance", "schema_version",
        }
        if any(not isinstance(field, str) for field in payload):
            raise ServiceError("All observation envelope keys must be strings.", 400, "invalid_observation_envelope")
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise ServiceError(
                "Unsupported fields in sensor ingress envelope: " + ", ".join(unknown),
                400,
                "unknown_observation_fields",
            )

        external_event_id = self._ingest_text(payload, "external_event_id", 128)
        source_id = self._ingest_text(payload, "source_id", 128)
        asset_id = self._ingest_text(payload, "asset_id", 128)
        quantity = self._ingest_text(payload, "quantity", 80)
        unit = self._ingest_text(payload, "unit", 32)
        observed_at = self._normalise_external_time(self._ingest_text(payload, "observed_at", 80))

        raw_value = payload.get("value")
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            raise ServiceError("value must be a finite JSON number.", 400, "invalid_observation_value")
        value = float(raw_value)
        if not math.isfinite(value):
            raise ServiceError("value must be a finite JSON number.", 400, "invalid_observation_value")

        schema_version = self._ingest_text(payload, "schema_version", 32, required=False) or "1.0.0"
        if schema_version != "1.0.0":
            raise ServiceError(
                f"Unsupported observation schema version: {schema_version}.",
                400,
                "unsupported_observation_schema",
            )

        location = payload.get("location")
        if location is not None and not isinstance(location, dict):
            raise ServiceError("location must be an object or null.", 400, "invalid_observation_location")
        calibration_ref = self._ingest_text(payload, "calibration_ref", 160, required=False)
        raw_flags = payload.get("quality_flags", [])
        if not isinstance(raw_flags, list) or len(raw_flags) > 32:
            raise ServiceError("quality_flags must be an array containing at most 32 strings.", 400, "invalid_quality_flags")
        quality_flags: list[str] = []
        for flag in raw_flags:
            if not isinstance(flag, str) or not flag.strip() or len(flag.strip()) > 64:
                raise ServiceError("Each quality flag must be a non-empty string of at most 64 characters.", 400, "invalid_quality_flags")
            if flag.strip() not in quality_flags:
                quality_flags.append(flag.strip())
        if "EXTERNAL_REPORTED_SOURCE" not in quality_flags:
            quality_flags.append("EXTERNAL_REPORTED_SOURCE")

        provenance = payload.get("provenance", {})
        if not isinstance(provenance, dict):
            raise ServiceError("provenance must be an object.", 400, "invalid_observation_provenance")
        try:
            provenance_bytes = json.dumps(
                provenance, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ServiceError("provenance must contain only standard JSON values.", 400, "invalid_observation_provenance") from exc
        if len(provenance_bytes) > 16_384:
            raise ServiceError("provenance exceeds the 16 KiB limit.", 400, "invalid_observation_provenance")
        if location is not None:
            try:
                location_bytes = json.dumps(
                    location, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise ServiceError("location must contain only standard JSON values.", 400, "invalid_observation_location") from exc
            if len(location_bytes) > 8_192:
                raise ServiceError("location exceeds the 8 KiB limit.", 400, "invalid_observation_location")

        received_at = utc_now()
        fingerprint_payload = {
            "source_id": source_id,
            "asset_id": asset_id,
            "observed_at": observed_at,
            "quantity": quantity,
            "value": value,
            "unit": unit,
            "location": location,
            "calibration_ref": calibration_ref,
            "quality_flags": [flag for flag in quality_flags if flag != "EXTERNAL_REPORTED_SOURCE"],
            "provenance": provenance,
            "schema_version": schema_version,
        }
        # Sort keys so object-key order does not change idempotency identity.
        canonical_payload = json.dumps(
            fingerprint_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        fingerprint = hashlib.sha256(canonical_payload).hexdigest()

        with self.db.transaction(immediate=True) as conn:
            asset_row = conn.execute(
                "SELECT id, asset_type FROM assets WHERE id=?", (asset_id,)
            ).fetchone()
            if asset_row is None:
                raise ServiceError("The sensor asset is not registered in FarmWeave.", 404, "sensor_asset_not_found")
            if asset_row["asset_type"] != "sensor":
                raise ServiceError("Observations can only be attached to a registered sensor asset.", 400, "asset_not_sensor")

            receipt = conn.execute(
                "SELECT observation_id, payload_fingerprint FROM sensor_ingest_receipts WHERE source_id=? AND external_event_id=?",
                (source_id, external_event_id),
            ).fetchone()
            if receipt is not None:
                if receipt["payload_fingerprint"] != fingerprint:
                    raise ServiceError(
                        "This external_event_id was already used with a different payload.",
                        409,
                        "ingest_idempotency_conflict",
                    )
                existing_row = conn.execute(
                    "SELECT * FROM observations WHERE id=?", (receipt["observation_id"],)
                ).fetchone()
                if existing_row is None:
                    raise ServiceError("The prior ingest receipt has no observation record.", 409, "ingest_receipt_inconsistent")
                self._audit(
                    conn, "sensor-connect:rest", "OBSERVATION_INGEST_REPLAYED", "observation",
                    receipt["observation_id"], {"source_id": source_id, "external_event_id": external_event_id},
                )
                return {"duplicate": True, "observation": self._observation_dict(existing_row)}

            observation_id = new_id("OBS").upper()
            trusted_provenance = {
                "source_reported": provenance,
                "farmweave_ingress": {
                    "adapter_id": "farmweave.sensor-connect.rest-json",
                    "adapter_version": "0.3.0",
                    "transport": "HTTP_JSON",
                    "source_identity": "UNVERIFIED",
                    "evidence_note": "The payload was received, but the physical source and calibration were not independently verified.",
                },
            }
            conn.execute(
                """INSERT INTO observations
                (id,source_id,asset_id,observed_at,received_at,quantity,value,unit,location_json,
                 calibration_ref,quality_flags_json,provenance_json,schema_version,evidence_class,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    observation_id, source_id, asset_id, observed_at, received_at, quantity, value, unit,
                    json_dumps(location) if location is not None else None, calibration_ref,
                    json_dumps(quality_flags), json_dumps(trusted_provenance), schema_version,
                    "EXTERNAL_REPORTED", received_at,
                ),
            )
            conn.execute(
                """INSERT INTO sensor_ingest_receipts
                (source_id,external_event_id,observation_id,payload_fingerprint,received_at)
                VALUES (?,?,?,?,?)""",
                (source_id, external_event_id, observation_id, fingerprint, received_at),
            )
            self._audit(
                conn, "sensor-connect:rest", "EXTERNAL_OBSERVATION_INGESTED", "observation",
                observation_id, {
                    "source_id": source_id, "asset_id": asset_id,
                    "external_event_id": external_event_id, "evidence_class": "EXTERNAL_REPORTED",
                    "identity_verified": False,
                },
            )
            row = conn.execute("SELECT * FROM observations WHERE id=?", (observation_id,)).fetchone()
            return {"duplicate": False, "observation": self._observation_dict(row)}

    def create_simulated_observation(self) -> dict[str, Any]:
        adapter = self.sensor_adapter_registry.get(self.sensor.adapter_id)
        # Device I/O, if a future adapter performs any, must happen outside DB locks.
        with self.db.connection() as conn:
            asset = conn.execute("SELECT id FROM assets WHERE id=?", (adapter.asset_id,)).fetchone()
        if asset is None:
            raise ServiceError("The demonstration sensor is not registered.", 409, "sensor_missing")

        try:
            sample = adapter.read_observation()
        except Exception as exc:
            raise ServiceError(
                f"The sensor adapter could not provide a reading ({type(exc).__name__}).",
                502,
                "sensor_adapter_read_failed",
            ) from exc
        validation = validate_sensor_observation(adapter, sample)
        if not validation["valid"]:
            raise ServiceError(
                "The sensor adapter returned an observation outside its runtime contract.",
                502,
                "sensor_adapter_contract_violation",
            )

        with self.db.transaction(immediate=True) as conn:
            # Recheck the asset binding before writing the already acquired sample.
            asset = conn.execute("SELECT id FROM assets WHERE id=?", (adapter.asset_id,)).fetchone()
            if asset is None:
                raise ServiceError("The demonstration sensor is not registered.", 409, "sensor_missing")
            conn.execute(
                """INSERT INTO observations
                (id,source_id,asset_id,observed_at,received_at,quantity,value,unit,location_json,
                 calibration_ref,quality_flags_json,provenance_json,schema_version,evidence_class,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    sample.observation_id,
                    sample.source_id,
                    sample.asset_id,
                    sample.observed_at,
                    sample.received_at,
                    sample.quantity,
                    sample.value,
                    sample.unit,
                    json_dumps(sample.location),
                    sample.calibration_ref,
                    json_dumps(sample.quality_flags),
                    json_dumps(sample.provenance),
                    sample.schema_version,
                    sample.evidence_class,
                    sample.received_at,
                ),
            )
            self._audit(
                conn,
                "sensor-adapter:runtime",
                "SIMULATED_OBSERVATION_INGESTED",
                "observation",
                sample.observation_id,
                {"source_id": sample.source_id, "evidence_class": sample.evidence_class,
                 "adapter_id": adapter.adapter_id},
            )
            row = conn.execute("SELECT * FROM observations WHERE id=?", (sample.observation_id,)).fetchone()
            return self._observation_dict(row)

    def _agent_registry_descriptions(self) -> list[dict[str, Any]]:
        agents = self.agent_registry.describe()
        probe = self._nexus_probe_state
        for agent in agents:
            if agent.get("id") != "farmweave.agent.nexus-advisor":
                continue
            if not settings.NEXUS_ENABLED:
                agent.update({"state": "DISABLED_BY_CONFIGURATION", "connected": False})
            elif probe.get("status") == "SERVICE_REACHABLE":
                agent.update({
                    "state": "SERVICE_REACHABLE", "connected": True,
                    "connection_checked_at": probe.get("checked_at"),
                    "service_runtime_mode": (probe.get("result") or {}).get("runtime_mode", "unknown"),
                })
            elif probe.get("status") == "PROBE_FAILED":
                agent.update({"state": "PROBE_FAILED", "connected": False, "connection_checked_at": probe.get("checked_at")})
            else:
                agent.update({"state": "CONFIGURED_NOT_PROBED", "connected": False})
        return agents

    def probe_nexus_service(self, actor_id: str) -> dict[str, Any]:
        if not settings.NEXUS_ENABLED:
            raise ServiceError("NEXUS integration is disabled by server configuration.", 409, "nexus_disabled")
        try:
            client = NexusAdvisoryClient(
                settings.NEXUS_BASE_URL, settings.NEXUS_AUTH_USER, settings.NEXUS_AUTH_PASSWORD,
                settings.NEXUS_ALLOWED_HOSTS, settings.NEXUS_TIMEOUT_SECONDS, settings.NEXUS_POLL_INTERVAL_SECONDS,
            )
            result = client.probe_service()
        except (NexusTransportError, ValueError, TypeError) as exc:
            checked_at = utc_now()
            self._nexus_probe_state = {"status": "PROBE_FAILED", "checked_at": checked_at, "result": None, "error": str(exc)[:220]}
            with self.db.transaction(immediate=True) as conn:
                self._audit(conn, actor_id, "NEXUS_SERVICE_PROBE_FAILED", "agent_service", "nexus", {"error": str(exc)[:220]})
            raise ServiceError(f"NEXUS service probe failed: {str(exc)[:220]}", 503, "nexus_probe_failed") from exc
        checked_at = utc_now()
        self._nexus_probe_state = {"status": "SERVICE_REACHABLE", "checked_at": checked_at, "result": result, "error": None}
        with self.db.transaction(immediate=True) as conn:
            self._audit(conn, actor_id, "NEXUS_SERVICE_PROBED", "agent_service", "nexus", {
                "status": result["status"], "database": result["database"],
                "runtime_mode": result["runtime_mode"], "model_inference_tested": False,
            })
        return {**result, "checked_at": checked_at}

    def list_agents(self) -> list[dict[str, Any]]:
        native = {
            "id": self.agent.agent_id,
            "name": self.agent.name,
            "version": self.agent.version,
            "provider": "FarmWeave Native",
            "mode": "DETERMINISTIC",
            "role": "LEGACY_INSPECTION_RULE",
            "state": "READY",
            "permissions": ["read:observations", "propose:inspection_mission"],
            "authority": "ADVISORY_ONLY",
            "trust_status": "BUILT_IN_CODE",
            "connected": True,
            "execution_enabled": False,
            "note": "Bounded deterministic demonstration rule. The multi-agent coordinator invokes it through a typed specialist contract.",
        }
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_candidates ORDER BY created_at DESC,agent_name COLLATE NOCASE"
            ).fetchall()
        candidates = [
            {
                "id": row["id"], "name": row["agent_name"], "version": row["version"],
                "provider": row["provider"], "mode": row["transport"],
                "state": row["lifecycle_status"],
                "permissions": json_loads(row["requested_permissions_json"], []),
                "declared_capabilities": json_loads(row["declared_capabilities_json"], []),
                "authority": row["authority"], "trust_status": row["trust_status"],
                "connected": bool(row["connected"]), "execution_enabled": bool(row["execution_enabled"]),
                "documentation_ref": row["documentation_ref"],
                "note": "Metadata-only candidate. No endpoint, credentials, remote connection, tool execution or mission authority is configured.",
            }
            for row in rows
        ]
        return [native, *self._agent_registry_descriptions(), *candidates]

    def _agent_step_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            **dict(row),
            "required": bool(row["required"]),
            "depends_on": json_loads(row["depends_on_json"], []),
            "output": json_loads(row["output_json"], {}),
        }

    def list_agent_orchestration_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("Agent orchestration history limit must be between 1 and 100.", 400, "invalid_limit")
        with self.db.connection() as conn:
            rows = conn.execute(
                """SELECT r.*,o.quantity,o.value,o.unit,o.evidence_class
                   FROM agent_runs r JOIN observations o ON o.id=r.observation_id
                   ORDER BY r.started_at DESC LIMIT ?""",
                (limit,),
            ).fetchall()
            result = []
            for row in rows:
                step_counts = conn.execute(
                    """SELECT COUNT(*) AS total,
                       SUM(CASE WHEN status='COMPLETED' THEN 1 ELSE 0 END) AS completed,
                       SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed,
                       SUM(CASE WHEN status='SKIPPED' THEN 1 ELSE 0 END) AS skipped
                       FROM agent_run_steps WHERE run_id=?""",
                    (row["id"],),
                ).fetchone()
                item = dict(row)
                item["summary"] = json_loads(item.pop("summary_json"), {})
                item["step_counts"] = {key: int(step_counts[key] or 0) for key in ("total", "completed", "failed", "skipped")}
                result.append(item)
        return result

    def get_agent_orchestration_run(self, run_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            run = conn.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone()
            if run is None:
                raise ServiceError("Agent orchestration run was not found.", 404, "agent_run_not_found")
            steps = conn.execute(
                "SELECT * FROM agent_run_steps WHERE run_id=? ORDER BY sequence_no",
                (run_id,),
            ).fetchall()
            events = conn.execute(
                "SELECT sequence_no,event_type,actor_id,payload_json,occurred_at FROM agent_run_events WHERE run_id=? ORDER BY sequence_no",
                (run_id,),
            ).fetchall()
        result = dict(run)
        result["summary"] = json_loads(result.pop("summary_json"), {})
        result["steps"] = [self._agent_step_to_dict(item) for item in steps]
        result["events"] = [
            {**dict(item), "payload": json_loads(item["payload_json"], {})}
            for item in events
        ]
        return result

    def agent_orchestration_overview(self) -> dict[str, Any]:
        recent = self.list_agent_orchestration_runs(8)
        latest = self.get_agent_orchestration_run(recent[0]["id"]) if recent else None
        model_configured = self.model_agents_enabled
        return {
            "orchestration_version": ORCHESTRATION_VERSION,
            "runtime": "LOCAL_MULTI_AGENT_DAG",
            "agents": self._agent_registry_descriptions(),
            "recent_runs": recent,
            "latest_run": latest,
            "policy": {
                "max_parallel_agents": settings.AGENT_MAX_PARALLELISM,
                "model_specialists_enabled_by_configuration": model_configured,
                "model_provider": settings.MODEL_PROVIDER,
                "model_agents_require_non_demo_operator": True,
                "agents_may_write_missions": False,
                "agents_may_approve_missions": False,
                "agents_may_dispatch_commands": False,
                "agents_may_actuate_devices": False,
                "human_approval_required_for_mission_proposals": True,
                "external_agent_runtime": "NEXUS_OPTIONAL_ADVISORY" if settings.NEXUS_ENABLED else "DISABLED_BY_CONFIGURATION",
                "nexus_enabled": settings.NEXUS_ENABLED,
                "nexus_mode": settings.NEXUS_MODE,
                "nexus_profile": "ADVISORY_READ_ONLY",
                "nexus_base_host": __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(settings.NEXUS_BASE_URL).hostname or "invalid",
                "nexus_connection_verified": self._nexus_probe_state.get("status") == "SERVICE_REACHABLE",
                "nexus_probe_status": self._nexus_probe_state.get("status", "NOT_PROBED"),
                "nexus_probe_checked_at": self._nexus_probe_state.get("checked_at"),
                "nexus_probe_result": self._nexus_probe_state.get("result"),
                "nexus_remote_write_tools_allowed": False,
                "nexus_device_control_allowed": False,
            },
        }

    def register_agent_candidate(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Register external agent metadata without creating a connection or executable plugin."""
        allowed_fields = {
            "name", "provider", "version", "transport", "documentation_ref",
            "declared_capabilities", "requested_permissions",
        }
        unknown = set(payload) - allowed_fields
        if unknown:
            forbidden = {"endpoint", "url", "base_url", "api_key", "token", "secret", "credentials", "command_scope"}
            if unknown & forbidden:
                raise ServiceError("Agent endpoints and credentials are not accepted in this metadata-only workflow.", 400, "agent_connection_not_supported")
            raise ServiceError("Unknown agent candidate fields were supplied.", 400, "unknown_agent_candidate_fields")

        name = str(payload.get("name", "")).strip()
        provider = str(payload.get("provider", "")).strip()
        version = str(payload.get("version", "")).strip()
        transport = str(payload.get("transport", "")).strip().upper()
        documentation_ref = str(payload.get("documentation_ref", "")).strip() or None
        if not name or len(name) > 120:
            raise ServiceError("Agent name must be between 1 and 120 characters.", 400, "invalid_agent_name")
        if not provider or len(provider) > 120:
            raise ServiceError("Provider must be between 1 and 120 characters.", 400, "invalid_agent_provider")
        if not version or len(version) > 40 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,39}", version):
            raise ServiceError("Agent version must be a bounded version identifier.", 400, "invalid_agent_version")
        allowed_transports = {"A2A", "REST_ADAPTER", "GRPC_ADAPTER", "SDK_ADAPTER", "CUSTOM_ADAPTER"}
        if transport not in allowed_transports:
            raise ServiceError("Select a supported agent transport category.", 400, "invalid_agent_transport")
        if documentation_ref:
            if len(documentation_ref) > 500 or not documentation_ref.startswith("https://") or any(ord(c) < 32 for c in documentation_ref):
                raise ServiceError("Documentation reference must be a bounded HTTPS URL.", 400, "invalid_agent_documentation_ref")

        capabilities = payload.get("declared_capabilities", [])
        if not isinstance(capabilities, list) or not 1 <= len(capabilities) <= 20:
            raise ServiceError("Declare between one and twenty capability identifiers.", 400, "invalid_agent_capabilities")
        capability_pattern = re.compile(r"^[a-z][a-z0-9_.:-]{2,63}$")
        normalised_capabilities: list[str] = []
        for item in capabilities:
            if not isinstance(item, str) or not capability_pattern.fullmatch(item.strip()):
                raise ServiceError("Capability identifiers must use lowercase names and safe punctuation.", 400, "invalid_agent_capabilities")
            value = item.strip()
            if value in normalised_capabilities:
                raise ServiceError("Capability identifiers must be unique.", 400, "duplicate_agent_capability")
            normalised_capabilities.append(value)

        allowed_permissions = {
            "read:observations", "read:assets", "read:missions", "read:capabilities",
            "read:skills", "propose:missions",
        }
        permissions = payload.get("requested_permissions", ["read:observations", "propose:missions"])
        if not isinstance(permissions, list) or len(permissions) > len(allowed_permissions):
            raise ServiceError("Requested permissions must be a bounded list.", 400, "invalid_agent_permissions")
        if any(not isinstance(item, str) or item not in allowed_permissions for item in permissions):
            raise ServiceError("Agent candidates may request read or proposal permissions only.", 403, "agent_permission_not_allowed")
        if len(set(permissions)) != len(permissions):
            raise ServiceError("Requested permissions must be unique.", 400, "duplicate_agent_permission")

        candidate_id = new_id("agent-candidate")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            try:
                conn.execute(
                    """INSERT INTO agent_candidates
                    (id,agent_name,provider,version,transport,documentation_ref,declared_capabilities_json,
                     requested_permissions_json,lifecycle_status,trust_status,authority,connected,execution_enabled,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (candidate_id, name, provider, version, transport, documentation_ref,
                     json_dumps(normalised_capabilities), json_dumps(permissions),
                     "REGISTERED_UNVERIFIED", "UNVERIFIED", "ADVISORY_ONLY", 0, 0, now, now),
                )
            except sqlite3.IntegrityError as exc:
                raise ServiceError("This provider, agent name and version are already registered.", 409, "agent_candidate_duplicate") from exc
            self._audit(
                conn, "local_operator", "AGENT_CANDIDATE_REGISTERED", "agent_candidate", candidate_id,
                {"provider": provider, "transport": transport, "trust_status": "UNVERIFIED",
                 "connected": False, "execution_enabled": False, "authority": "ADVISORY_ONLY"},
            )
            row = conn.execute("SELECT * FROM agent_candidates WHERE id=?", (candidate_id,)).fetchone()
        return {
            "id": row["id"], "name": row["agent_name"], "provider": row["provider"],
            "version": row["version"], "transport": row["transport"],
            "declared_capabilities": json_loads(row["declared_capabilities_json"], []),
            "requested_permissions": json_loads(row["requested_permissions_json"], []),
            "lifecycle_status": row["lifecycle_status"], "trust_status": row["trust_status"],
            "authority": row["authority"], "connected": bool(row["connected"]),
            "execution_enabled": bool(row["execution_enabled"]), "documentation_ref": row["documentation_ref"],
        }

    def test_external_rest_agent(self, candidate_id: str, observation_id: str) -> dict[str, Any]:
        """Call one explicitly configured REST test agent; accept advisory output only."""
        with self.db.connection() as conn:
            candidate = conn.execute("SELECT * FROM agent_candidates WHERE id=?", (candidate_id,)).fetchone()
            observation_row = conn.execute("SELECT * FROM observations WHERE id=?", (observation_id,)).fetchone()
            if candidate is None:
                raise ServiceError("Agent candidate was not found.", 404, "agent_candidate_not_found")
            if observation_row is None:
                raise ServiceError("Observation was not found.", 404, "observation_not_found")
            observation = self._observation_dict(observation_row)
        if candidate["transport"] != "REST_ADAPTER":
            raise ServiceError("Only REST_ADAPTER candidates can be tested through this endpoint.", 400, "agent_transport_not_supported")
        permissions = json_loads(candidate["requested_permissions_json"], [])
        if "propose:missions" not in permissions:
            raise ServiceError("The candidate did not request proposal permission.", 403, "agent_proposal_permission_missing")
        if not settings.TEST_AGENT_BASE_URL:
            raise ServiceError("FARMW_TEST_AGENT_URL is not configured on the server.", 503, "test_agent_not_configured")
        request_payload = {
            "contract": "farmweave.external-agent-proposal.v1",
            "request_id": new_id("agent-request"),
            "agent": {"expected_name": candidate["agent_name"], "expected_version": candidate["version"]},
            "authority": "ADVISORY_ONLY",
            "observation": {
                "id": observation["id"], "quantity": observation["quantity"],
                "value": observation["value"], "unit": observation["unit"],
                "observed_at": observation["observed_at"], "received_at": observation["received_at"],
                "evidence_class": observation["evidence_class"],
                "quality_flags": observation["quality_flags"],
            },
            "output_contract": {
                "decision": ["NO_ACTION", "PROPOSE_INSPECTION"],
                "allowed_skill": ["inspect_zone"],
                "may_issue_commands": False,
                "may_approve_missions": False,
            },
        }
        started = time.perf_counter()
        try:
            client = ExternalRestAgentClient(
                settings.TEST_AGENT_BASE_URL,
                candidate["agent_name"],
                settings.TEST_AGENT_ALLOWED_HOSTS,
                settings.TEST_AGENT_TOKEN,
                settings.TEST_AGENT_TIMEOUT_SECONDS,
            )
            result = client.propose(request_payload)
        except AgentTransportError as exc:
            with self.db.transaction(immediate=True) as conn:
                self._audit(
                    conn, "agent-gateway:" + candidate["id"], "EXTERNAL_AGENT_TEST_FAILED",
                    "agent_candidate", candidate["id"],
                    {"observation_id": observation_id, "error": str(exc)[:240], "authority": "ADVISORY_ONLY"},
                )
            raise ServiceError(str(exc), 502, "external_agent_test_failed") from exc
        duration_ms = int((time.perf_counter() - started) * 1000)
        with self.db.transaction(immediate=True) as conn:
            self._audit(
                conn, "agent-gateway:" + candidate["id"], "EXTERNAL_AGENT_ADVISORY_RECEIVED",
                "agent_candidate", candidate["id"],
                {"observation_id": observation_id, "decision": result["decision"],
                 "requested_skill": result["requested_skill"], "duration_ms": duration_ms,
                 "authority": "ADVISORY_ONLY", "execution_enabled": False},
            )
        return {
            "candidate_id": candidate["id"], "agent_name": candidate["agent_name"],
            "observation_id": observation_id, "result": result,
            "duration_ms": duration_ms, "trust_status": candidate["trust_status"],
            "connected": False, "execution_enabled": False,
            "note": "One advisory REST exchange completed. Candidate trust and connection status remain unchanged; no mission or command was created.",
        }

    def capability_overview(self) -> dict[str, Any]:
        runtime = self.robot_adapter_registry.describe()
        skills = skill_catalog()
        for skill in skills["definitions"]:
            matching = [
                adapter for adapter in runtime
                if skill["skill_id"] in adapter["supported_skills"]
                and set(skill["required_capabilities"]).issubset(set(adapter.get("capabilities", [])))
            ]
            skill["runtime_compatible_adapters"] = [item["adapter_id"] for item in matching]
            skill["runtime_available"] = bool(matching)
        return {
            "capabilities": capability_catalog(),
            "skills": skills,
            "runtime_adapters": runtime,
            "scope": "LOCAL_SIMULATOR_ONLY",
            "physical_control_enabled": False,
        }

    def run_inspection_agent(
        self, observation_id: str, *, actor_id: str = "local_operator",
        allow_model_agents: bool = False,
    ) -> dict[str, Any]:
        """Run the local specialist team and commit only its validated proposal."""
        if not observation_id:
            raise ServiceError("Select an observation first.")
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM observations WHERE id=?", (observation_id,)).fetchone()
            if row is None:
                raise ServiceError("Observation was not found.", 404, "observation_not_found")
            observation = self._observation_dict(row)
            existing_mission = conn.execute(
                "SELECT id FROM missions WHERE source_observation_id=?", (observation_id,)
            ).fetchone()
            asset_rows = conn.execute(
                "SELECT * FROM assets WHERE status='READY_SIMULATED' AND integration_mode='simulator' ORDER BY id"
            ).fetchall()
            assets = [self._asset_dict(item) for item in asset_rows]
            prior_run = conn.execute(
                "SELECT id FROM agent_runs WHERE observation_id=?", (observation_id,)
            ).fetchone()
        if existing_mission:
            mission = self.get_mission(existing_mission["id"])
            prior = self.get_agent_orchestration_run(prior_run["id"]) if prior_run else None
            return {"created": False, "existing": True, "mission": mission, "orchestration": prior}
        if prior_run:
            prior = self.get_agent_orchestration_run(prior_run["id"])
            return {
                "created": False, "existing": False,
                "proposal": prior.get("summary", {}).get("proposal"),
                "orchestration": prior,
            }

        run_id = new_id("agent-run")
        now = utc_now()
        plan = self.agent_orchestrator.task_plan()
        with self.db.transaction(immediate=True) as conn:
            try:
                conn.execute(
                    """INSERT INTO agent_runs
                       (id,observation_id,status,orchestration_version,actor_id,summary_json,started_at,updated_at)
                       VALUES (?,?,?,?,?,'{}',?,?)""",
                    (run_id, observation_id, "RUNNING", ORCHESTRATION_VERSION, actor_id, now, now),
                )
            except sqlite3.IntegrityError:
                row = conn.execute("SELECT id FROM agent_runs WHERE observation_id=?", (observation_id,)).fetchone()
                if row:
                    raise ServiceError("An orchestration run for this observation already exists; retrieve its run record.", 409, "agent_run_already_exists")
                raise
            for index, task in enumerate(plan, 1):
                agent = self.agent_registry.get(task.agent_id)
                conn.execute(
                    """INSERT INTO agent_run_steps
                       (id,run_id,step_key,agent_id,role,required,depends_on_json,status,output_json,sequence_no)
                       VALUES (?,?,?,?,?,?,?,'PENDING','{}',?)""",
                    (new_id("agent-step"), run_id, task.key, task.agent_id, agent.role,
                     1 if task.required else 0, json_dumps(list(task.depends_on)), index),
                )
            self._agent_run_event(conn, run_id, "RUN_CREATED", actor_id, {
                "observation_id": observation_id,
                "orchestration_version": ORCHESTRATION_VERSION,
                "planned_agents": [task.agent_id for task in plan],
                "parallelism_limit": self.agent_orchestrator.max_workers,
            })
            self._audit(conn, actor_id, "MULTI_AGENT_RUN_CREATED", "agent_run", run_id, {
                "observation_id": observation_id,
                "planned_steps": len(plan),
                "model_agents_requested": bool(allow_model_agents),
            })

        def on_started(task, agent):
            started_at = utc_now()
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE agent_run_steps SET status='RUNNING',started_at=? WHERE run_id=? AND step_key=? AND status='PENDING'",
                    (started_at, run_id, task.key),
                )
                self._agent_run_event(conn, run_id, "AGENT_STARTED", agent.agent_id, {
                    "step_key": task.key, "role": agent.role, "agent_version": agent.version,
                })

        def on_completed(step_result):
            finished_at = utc_now()
            db_status = step_result.status
            output_json = json_dumps(step_result.output)
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    """UPDATE agent_run_steps SET status=?,output_json=?,error_code=?,error_message=?,
                       completed_at=?,duration_ms=? WHERE run_id=? AND step_key=?""",
                    (db_status, output_json, step_result.error_code, step_result.error_message,
                     finished_at, step_result.duration_ms, run_id, step_result.key),
                )
                self._agent_run_event(conn, run_id, "AGENT_" + db_status, step_result.agent_id, {
                    "step_key": step_result.key, "role": step_result.role,
                    "duration_ms": step_result.duration_ms,
                    "error_code": step_result.error_code,
                    "output_keys": sorted(step_result.output.keys()),
                })

        try:
            use_model_agents = bool(
                allow_model_agents and self.model_agents_enabled
            )
            orchestration = self.agent_orchestrator.run(
                run_id, observation, assets,
                allow_model_agents=use_model_agents,
                on_started=on_started,
                on_completed=on_completed,
            )
        except Exception as exc:
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    """UPDATE agent_runs SET status='FAILED',updated_at=?,completed_at=?,
                       error_code=?,error_message=? WHERE id=?""",
                    (utc_now(), utc_now(), type(exc).__name__, str(exc)[:300], run_id),
                )
                self._agent_run_event(conn, run_id, "RUN_FAILED", "system:agent-orchestrator", {
                    "error_code": type(exc).__name__, "error_message": str(exc)[:300],
                })
                self._audit(conn, "system:agent-orchestrator", "MULTI_AGENT_RUN_FAILED", "agent_run", run_id, {"error_code": type(exc).__name__})
            raise ServiceError("The multi-agent orchestration run failed. Inspect its persisted step records.", 500, "agent_orchestration_failed") from exc

        outputs = dict(orchestration.outputs)
        coordinator = dict(outputs.get("coordinator", {}))
        proposal = dict(coordinator.get("proposal", outputs.get("inspection_intent", {}).get("proposal", {})))
        decision = str(coordinator.get("decision", "BLOCKED"))
        if orchestration.status == "DEGRADED_BLOCKED":
            decision = "BLOCKED"
            coordinator["create_mission"] = False
        created_mission = None
        proposal_id = str(proposal.get("proposal_id") or new_id("proposal"))
        proposal["proposal_id"] = proposal_id
        summary = {
            "decision": decision,
            "proposal": proposal,
            "coordinator": coordinator,
            "agent_count": len(orchestration.steps),
            "completed_agents": sum(1 for item in orchestration.steps if item.status == "COMPLETED"),
            "skipped_agents": sum(1 for item in orchestration.steps if item.status == "SKIPPED"),
            "failed_agents": sum(1 for item in orchestration.steps if item.status == "FAILED"),
            "model_agents_invoked": any(item.key.startswith("llm_") and item.status in {"COMPLETED", "FAILED"} for item in orchestration.steps),
            "model_agents_completed": sum(1 for item in orchestration.steps if item.key.startswith("llm_") and item.status == "COMPLETED"),
            "authority": "ADVISORY_ONLY",
            "execution_enabled": False,
        }

        try:
            with self.db.transaction(immediate=True) as conn:
                # Re-check the source-observation uniqueness boundary before creating a mission.
                existing = conn.execute("SELECT id FROM missions WHERE source_observation_id=?", (observation_id,)).fetchone()
                if existing:
                    created_mission = self._mission_detail(conn, existing["id"])
                elif bool(coordinator.get("create_mission")) and decision == "WAITING_FOR_HUMAN_APPROVAL":
                    task_id = new_id("task")
                    mission_id = new_id("mission")
                    skill = proposal.get("recommended_skill") or "inspect_zone"
                    target_asset = proposal.get("target_asset_id")
                    final_status = "WAITING_APPROVAL" if target_asset else "BLOCKED"
                    conn.execute(
                        """INSERT INTO missions
                           (id,title,mission_type,status,source_observation_id,assigned_asset_id,summary,version,created_at,updated_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (mission_id, "Field A · Visual inspection", "INSPECTION", "PROPOSED",
                         observation_id, target_asset, str(proposal.get("reason", ""))[:1200], 1, now, now),
                    )
                    self._mission_event(conn, mission_id, "MISSION_CREATED_FROM_MULTI_AGENT_PROPOSAL", None, "PROPOSED", "farmweave.agent.mission-coordinator", {
                        "agent_run_id": run_id, "agent_count": len(orchestration.steps),
                        "evidence_class": observation.get("evidence_class"),
                    })
                    self._audit(conn, "farmweave.agent.mission-coordinator", "MULTI_AGENT_PROPOSAL_CREATED", "mission", mission_id, {
                        "agent_run_id": run_id, "proposal": proposal,
                    })
                    self._transition(conn, mission_id, "VALIDATING", "system:policy", {"checks": ["multi_agent_evidence", "sensor_semantics", "capability_match", "independent_critic"]})
                    if target_asset:
                        self._transition(conn, mission_id, "WAITING_APPROVAL", "system:policy", {"human_approval_required": True, "agent_run_id": run_id})
                    else:
                        self._transition(conn, mission_id, "BLOCKED", "system:policy", {"reason": "No compatible simulated asset found."})
                    conn.execute(
                        """INSERT INTO tasks
                           (id,mission_id,task_type,status,skill,assigned_asset_id,depends_on_json,parameters_json,created_at,updated_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (task_id, mission_id, "INSPECTION", final_status, skill, target_asset,
                         json_dumps([]), json_dumps({"zone": "Field A / Bed 03", "mode": "SIMULATED"}), now, now),
                    )
                    conn.execute(
                        """INSERT INTO proposals
                           (id,mission_id,agent_id,output_json,status,created_at,orchestration_run_id)
                           VALUES (?,?,?,?,?,?,?)""",
                        (proposal_id, mission_id, "farmweave.agent.mission-coordinator", json_dumps(proposal),
                         "PENDING_HUMAN_REVIEW" if target_asset else "BLOCKED", now, run_id),
                    )
                    summary["mission_id"] = mission_id
                    created_mission = self._mission_detail(conn, mission_id)
                run_status = orchestration.status
                if decision == "BLOCKED" and run_status == "COMPLETED":
                    run_status = "BLOCKED"
                conn.execute(
                    """UPDATE agent_runs SET status=?,mission_id=?,proposal_id=?,decision=?,summary_json=?,
                       updated_at=?,completed_at=? WHERE id=?""",
                    (run_status, created_mission["id"] if created_mission else None,
                     proposal_id if proposal else None, decision, json_dumps(summary), utc_now(), utc_now(), run_id),
                )
                self._agent_run_event(conn, run_id, "RUN_COMPLETED", "farmweave.agent.mission-coordinator", {
                    "status": run_status, "decision": decision,
                    "mission_id": created_mission["id"] if created_mission else None,
                    "human_approval_required": bool(coordinator.get("human_approval_required")),
                })
                self._audit(conn, actor_id, "MULTI_AGENT_RUN_COMPLETED", "agent_run", run_id, summary)
        except Exception as exc:
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE agent_runs SET status='FAILED',updated_at=?,completed_at=?,error_code=?,error_message=? WHERE id=?",
                    (utc_now(), utc_now(), type(exc).__name__, str(exc)[:300], run_id),
                )
                self._agent_run_event(conn, run_id, "RUN_COMMIT_FAILED", "system:agent-orchestrator", {"error_code": type(exc).__name__})
            raise

        run_detail = self.get_agent_orchestration_run(run_id)
        if created_mission:
            return {"created": True, "existing": False, "mission": created_mission, "proposal": proposal, "orchestration": run_detail}
        return {"created": False, "existing": False, "proposal": proposal, "orchestration": run_detail}

    def approve_mission(self, mission_id: str, reason: str = "Approved for simulated inspection.", actor_id: str = "local_operator") -> dict[str, Any]:
        reason = str(reason).strip()[:500] or "Approved for simulated inspection."
        actor = str(actor_id or "").strip()
        if not actor or len(actor) > 120:
            raise ServiceError("A valid actor identity is required.", 400, "invalid_actor")
        with self.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if mission is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")
            if mission["status"] != "WAITING_APPROVAL":
                raise ServiceError("Only a mission awaiting human review can be approved.", 409, "approval_not_allowed")
            conn.execute(
                "INSERT INTO decisions(id,mission_id,actor_id,decision,reason,created_at) VALUES (?,?,?,?,?,?)",
                (new_id("decision"), mission_id, actor, "APPROVED", reason, utc_now()),
            )
            conn.execute("UPDATE tasks SET status='READY', updated_at=? WHERE mission_id=?", (utc_now(), mission_id))
            self._transition(conn, mission_id, "READY", actor, {"decision": "APPROVED", "reason": reason})
            self._audit(conn, actor, "HUMAN_APPROVAL_RECORDED", "mission", mission_id, {"reason": reason})
            return self._mission_detail(conn, mission_id)

    def reject_mission(self, mission_id: str, reason: str = "Rejected by local operator.", actor_id: str = "local_operator") -> dict[str, Any]:
        reason = str(reason).strip()[:500] or "Rejected by local operator."
        actor = str(actor_id or "").strip()
        if not actor or len(actor) > 120:
            raise ServiceError("A valid actor identity is required.", 400, "invalid_actor")
        with self.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if mission is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")
            if mission["status"] != "WAITING_APPROVAL":
                raise ServiceError("Only a mission awaiting human review can be rejected.", 409, "rejection_not_allowed")
            conn.execute(
                "INSERT INTO decisions(id,mission_id,actor_id,decision,reason,created_at) VALUES (?,?,?,?,?,?)",
                (new_id("decision"), mission_id, actor, "REJECTED", reason, utc_now()),
            )
            conn.execute("UPDATE tasks SET status='CANCELLED', updated_at=? WHERE mission_id=?", (utc_now(), mission_id))
            self._transition(conn, mission_id, "CANCELLED", actor, {"decision": "REJECTED", "reason": reason})
            self._audit(conn, actor, "HUMAN_REJECTION_RECORDED", "mission", mission_id, {"reason": reason})
            return self._mission_detail(conn, mission_id)

    def reconcile_mission(self, mission_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Record a local operator reconciliation decision for an UNKNOWN outcome.

        This workflow can block a task or record a failed outcome, but it cannot
        assert physical completion or make a command eligible for automatic retry.
        Evidence references are operator-supplied claims and remain unverified.
        """
        action = str(payload.get("action", "")).strip().upper()
        reason = payload.get("reason", "")
        evidence_ref = payload.get("evidence_ref", "")
        if action not in {"NOT_EXECUTED_CONFIRMED", "EXECUTION_FAILED_CONFIRMED", "KEEP_UNKNOWN"}:
            raise ServiceError("Unsupported reconciliation action.", 400, "invalid_reconciliation_action")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise ServiceError("A reconciliation reason of up to 500 characters is required.", 400, "invalid_reconciliation_reason")
        if any(ord(char) < 32 for char in reason):
            raise ServiceError("Reconciliation reason contains control characters.", 400, "invalid_reconciliation_reason")
        if evidence_ref is None:
            evidence_ref = ""
        if not isinstance(evidence_ref, str) or len(evidence_ref.strip()) > 500 or any(ord(char) < 32 for char in evidence_ref):
            raise ServiceError("Evidence reference must be text up to 500 characters.", 400, "invalid_reconciliation_evidence")
        evidence_ref = evidence_ref.strip()
        if action != "KEEP_UNKNOWN" and not evidence_ref:
            raise ServiceError("An external evidence reference is required for this reconciliation decision.", 400, "reconciliation_evidence_required")

        actor = "local_operator"
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if mission is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")
            if mission["status"] != "UNKNOWN":
                raise ServiceError("Only UNKNOWN missions can be reconciled through this workflow.", 409, "reconciliation_not_allowed")
            command = conn.execute("SELECT * FROM commands WHERE mission_id=? ORDER BY created_at DESC LIMIT 1", (mission_id,)).fetchone()
            if command is None or command["status"] != "UNKNOWN":
                raise ServiceError("An UNKNOWN command record is required for reconciliation.", 409, "unknown_command_not_found")

            decision_id = new_id("decision")
            decision_reason = reason.strip()
            if evidence_ref:
                decision_reason += f" | Operator evidence reference: {evidence_ref}"
            conn.execute(
                "INSERT INTO decisions(id,mission_id,actor_id,decision,reason,created_at) VALUES (?,?,?,?,?,?)",
                (decision_id, mission_id, actor, action, decision_reason, now),
            )

            if action == "KEEP_UNKNOWN":
                self._mission_event(conn, mission_id, "OPERATOR_RECONCILIATION_RECORDED", "UNKNOWN", "UNKNOWN", actor,
                                    {"action": action, "reason": reason.strip()})
                self._audit(conn, actor, "MISSION_RECONCILIATION_PENDING", "mission", mission_id,
                            {"action": action, "reason": reason.strip(), "command_id": command["id"]})
            else:
                target = "BLOCKED" if action == "NOT_EXECUTED_CONFIRMED" else "FAILED"
                task_status = "BLOCKED" if target == "BLOCKED" else "FAILED"
                conn.execute("UPDATE tasks SET status=?, updated_at=? WHERE mission_id=?", (task_status, now, mission_id))
                conn.execute(
                    """INSERT INTO evidence
                    (id,mission_id,evidence_type,source_id,evidence_json,verification_status,evidence_class,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        new_id("evidence"), mission_id, "OPERATOR_RECONCILIATION_REFERENCE", evidence_ref,
                        json_dumps({"action": action, "evidence_ref": evidence_ref, "reason": reason.strip(),
                                    "independently_verified": False}),
                        "OPERATOR_REPORTED_UNVERIFIED", "EXTERNAL_REPORTED", now,
                    ),
                )
                self._transition(conn, mission_id, target, actor, {
                    "reconciliation_action": action, "evidence_ref": evidence_ref,
                    "automatic_retry": False, "evidence_independently_verified": False,
                })
                self._audit(conn, actor, "MISSION_RECONCILED_WITH_UNVERIFIED_REFERENCE", "mission", mission_id,
                            {"action": action, "evidence_ref": evidence_ref, "target_status": target,
                             "automatic_retry": False})

            detail = self._mission_detail(conn, mission_id)
            detail["reconciliation_recorded"] = True
            return detail

    def _mark_dispatch_unknown(self, mission_id: str, command_id: str, error_type: str) -> dict[str, Any]:
        """Fail closed when a post-dispatch outcome cannot be trusted."""
        with self.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT status FROM missions WHERE id=?", (mission_id,)).fetchone()
            current_status = mission["status"] if mission else "MISSING"
            if current_status in {"DISPATCHED", "UNKNOWN"}:
                conn.execute("UPDATE commands SET status='UNKNOWN' WHERE id=?", (command_id,))
                conn.execute(
                    "UPDATE tasks SET status='UNKNOWN', updated_at=? WHERE id=(SELECT task_id FROM commands WHERE id=?)",
                    (utc_now(), command_id),
                )
                if current_status == "DISPATCHED":
                    self._transition(
                        conn, mission_id, "UNKNOWN", "system:command-gateway",
                        {"command_id": command_id, "reconciliation_required": True},
                    )
            self._audit(
                conn, "system:command-gateway", "COMMAND_OUTCOME_UNKNOWN", "command", command_id,
                {"mission_id": mission_id, "error_type": error_type, "observed_mission_status": current_status, "retry_allowed": False},
            )
            detail = self._mission_detail(conn, mission_id)
            detail["dispatch_outcome"] = "UNKNOWN" if current_status in {"DISPATCHED", "UNKNOWN"} else current_status
            detail["dispatch_replayed"] = False
            return detail

    def mission_preflight(self, mission_id: str) -> dict[str, Any]:
        """Return a read-only, deterministic readiness assessment for a mission."""
        with self.db.connection() as conn:
            mission_row = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if mission_row is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")
            task_row = conn.execute(
                "SELECT * FROM tasks WHERE mission_id=? ORDER BY created_at LIMIT 1", (mission_id,)
            ).fetchone()
            asset_row = conn.execute(
                "SELECT * FROM assets WHERE id=?", (mission_row["assigned_asset_id"],)
            ).fetchone() if mission_row["assigned_asset_id"] else None
            observation_row = conn.execute(
                "SELECT * FROM observations WHERE id=?", (mission_row["source_observation_id"],)
            ).fetchone()
            approval = conn.execute(
                "SELECT id FROM decisions WHERE mission_id=? AND decision='APPROVED' ORDER BY created_at DESC LIMIT 1",
                (mission_id,),
            ).fetchone()
            site_control = conn.execute("SELECT dispatch_inhibited FROM site_control_state WHERE id='global'").fetchone()
            mission = dict(mission_row)
            task = {
                **dict(task_row),
                "parameters": json_loads(task_row["parameters_json"], {}),
            } if task_row else {}
            asset = self._asset_dict(asset_row) if asset_row else {}
            observation = self._observation_dict(observation_row) if observation_row else {}

        adapter = None
        health = None
        try:
            candidate = self.robot_adapter_registry.get(self.robot.adapter_id)
            if asset and candidate.supports_asset(asset.get("id", "")):
                adapter = candidate
                health = candidate.health_snapshot(asset["id"])
        except Exception:
            # Adapter health failures are represented as a failed preflight check.
            adapter = None
            health = None

        result = evaluate_mission_preflight({
            "mission": mission,
            "task": task,
            "asset": asset,
            "observation": observation,
            "approved": approval is not None,
            "dispatch_inhibited": bool(site_control["dispatch_inhibited"]) if site_control else False,
            "adapter": adapter,
            "health": health,
        })
        result["mission_id"] = mission_id
        result["mission_version"] = mission.get("version")
        result["asset_id"] = asset.get("id")
        result["adapter_id"] = getattr(adapter, "adapter_id", None)
        return result

    def dispatch_mission(self, mission_id: str) -> dict[str, Any]:
        preflight = self.mission_preflight(mission_id)
        command_id = new_id("command")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
            if mission is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")

            # A repeated HTTP request must never dispatch a second physical effect.
            # In-flight, unknown and completed states return the existing command
            # record as a replay; UNKNOWN specifically requires reconciliation.
            if mission["status"] != "READY":
                existing_command = conn.execute(
                    "SELECT id,status FROM commands WHERE mission_id=? ORDER BY created_at DESC LIMIT 1",
                    (mission_id,),
                ).fetchone()
                replayable_states = {"RESERVED", "DISPATCHED", "ACCEPTED", "RUNNING", "VERIFYING", "UNKNOWN", "COMPLETED"}
                if existing_command and mission["status"] in replayable_states:
                    detail = self._mission_detail(conn, mission_id)
                    detail["dispatch_replayed"] = True
                    detail["dispatch_outcome"] = existing_command["status"]
                    return detail
                raise ServiceError("Mission must be approved and READY before dispatch.", 409, "dispatch_not_allowed")

            site_control = conn.execute(
                "SELECT dispatch_inhibited, reason FROM site_control_state WHERE id='global'"
            ).fetchone()
            if site_control and bool(site_control["dispatch_inhibited"]) and preflight["can_dispatch"]:
                preflight["can_dispatch"] = False
                preflight["status"] = "BLOCKED"
                preflight["failed_checks"] = list(preflight.get("failed_checks", [])) + ["dispatch_inhibit"]
                preflight["checks"] = list(preflight.get("checks", [])) + [{
                    "key": "dispatch_inhibit", "status": "FAIL",
                    "detail": "Software dispatch inhibit was enabled after the initial preflight evaluation. " + str(site_control["reason"]),
                }]

            preflight_id = new_id("preflight")
            preflight_result_json = json_dumps(preflight)
            conn.execute(
                """INSERT INTO mission_preflight_runs
                (id,mission_id,status,checks_json,result_json,created_at) VALUES (?,?,?,?,?,?)""",
                (preflight_id, mission_id, preflight["status"], json_dumps(preflight["checks"]), preflight_result_json, now),
            )
            self._audit(
                conn, "system:mission-preflight", "MISSION_PREFLIGHT_EVALUATED", "mission", mission_id,
                {"preflight_id": preflight_id, "status": preflight["status"],
                 "failed_checks": preflight["failed_checks"], "scope": preflight["scope"]},
            )
            if not preflight["can_dispatch"]:
                detail = self._mission_detail(conn, mission_id)
                detail["preflight"] = preflight
                detail["dispatch_outcome"] = "PRECHECK_BLOCKED"
                detail["dispatch_replayed"] = False
                return detail

            approved = conn.execute(
                "SELECT id FROM decisions WHERE mission_id=? AND decision='APPROVED' ORDER BY created_at DESC LIMIT 1",
                (mission_id,),
            ).fetchone()
            if not approved:
                raise ServiceError("A recorded human approval is required.", 403, "approval_required")
            asset = conn.execute("SELECT * FROM assets WHERE id=?", (mission["assigned_asset_id"],)).fetchone()
            task = conn.execute("SELECT * FROM tasks WHERE mission_id=? ORDER BY created_at LIMIT 1", (mission_id,)).fetchone()
            if not asset or not task:
                raise ServiceError("Mission assignment is incomplete.", 409, "assignment_incomplete")
            capabilities = json_loads(asset["capabilities_json"], [])
            if asset["integration_mode"] != "simulator" or asset["status"] != "READY_SIMULATED":
                raise ServiceError("The assigned asset is not an enabled simulator.", 403, "asset_not_dispatchable")
            try:
                runtime_adapter = self.robot_adapter_registry.get(self.robot.adapter_id)
            except KeyError as exc:
                raise ServiceError("No runtime adapter is allowlisted for this asset.", 503, "robot_adapter_not_loaded") from exc
            if not runtime_adapter.supports_asset(asset["id"]):
                raise ServiceError("The in-process adapter does not support the assigned asset identity.", 403, "adapter_asset_mismatch")
            skill_definition = SKILLS.get(str(task["skill"]))
            if (
                task["skill"] not in capabilities
                or task["skill"] not in runtime_adapter.supported_skills
                or skill_definition is None
                or not set(skill_definition.required_capabilities).issubset(set(runtime_adapter.capabilities))
            ):
                raise ServiceError("The assigned asset or runtime adapter does not satisfy the trusted skill capability contract.", 403, "capability_not_supported")

            # Deterministic, mission/task-scoped idempotency key. This is a local
            # command identity, not a claim that a third-party robot deduplicates it.
            idempotency_key = f"mission:{mission_id}:task:{task['id']}:dispatch:v1"
            expires_at = (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat(timespec="seconds").replace("+00:00", "Z")
            self._transition(conn, mission_id, "RESERVED", "system:orchestrator", {"resource": asset["id"]})
            conn.execute(
                """INSERT INTO commands
                (id,mission_id,task_id,asset_id,adapter_id,skill,parameters_json,status,idempotency_key,expires_at,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    command_id, mission_id, task["id"], asset["id"], runtime_adapter.adapter_id,
                    task["skill"], task["parameters_json"], "REQUESTED", idempotency_key, expires_at, now,
                ),
            )
            conn.execute("UPDATE tasks SET status='DISPATCHED', updated_at=? WHERE id=?", (now, task["id"]))
            self._transition(conn, mission_id, "DISPATCHED", "system:command-gateway", {"command_id": command_id, "adapter": runtime_adapter.adapter_id})
            self._audit(conn, "system:command-gateway", "COMMAND_REQUESTED", "command", command_id, {
                "mission_id": mission_id, "skill": task["skill"], "idempotency_key": idempotency_key,
                "expires_at": expires_at,
            })
            command_parameters = json_loads(task["parameters_json"], {})
            skill = str(task["skill"])

        # Adapter calls happen outside the database transaction. Any timeout,
        # malformed receipt, or untrusted event sequence becomes UNKNOWN. Never
        # blindly retry because the external side effect may already have occurred.
        try:
            raw_result = runtime_adapter.dispatch(command_id, skill, command_parameters)
            result = validate_dispatch_result(
                raw_result, runtime_adapter.adapter_id,
                allow_deferred_events=bool(getattr(runtime_adapter, "supports_deferred_events", False)),
            )
        except Exception as exc:
            return self._mark_dispatch_unknown(mission_id, command_id, type(exc).__name__)

        try:
            with self.db.transaction(immediate=True) as conn:
                mission = conn.execute("SELECT status FROM missions WHERE id=?", (mission_id,)).fetchone()
                if mission is None or mission["status"] != "DISPATCHED":
                    raise AdapterProtocolError("Mission state changed while dispatch was in progress.")

                conn.execute(
                    """INSERT INTO acknowledgements(id,command_id,state,source,received_at,details_json)
                    VALUES (?,?,?,?,?,?)""",
                    (result.acknowledgement_id, command_id, result.acknowledgement_state,
                     result.acknowledgement_source, utc_now(), json_dumps(result.acknowledgement_details)),
                )
                self._mission_event(
                    conn, mission_id, "COMMAND_ACKNOWLEDGED", "DISPATCHED", "DISPATCHED",
                    "adapter:" + runtime_adapter.adapter_id,
                    {"acknowledgement_id": result.acknowledgement_id, "state": result.acknowledgement_state},
                )
                self._audit(conn, "adapter:" + runtime_adapter.adapter_id,
                            "COMMAND_ACKNOWLEDGED", "command", command_id,
                            {"state": result.acknowledgement_state})

                if result.acknowledgement_state == "REJECTED":
                    conn.execute("UPDATE commands SET status='REJECTED' WHERE id=?", (command_id,))
                    conn.execute("UPDATE tasks SET status='FAILED', updated_at=? WHERE id=(SELECT task_id FROM commands WHERE id=?)", (utc_now(), command_id))
                    self._transition(conn, mission_id, "FAILED", "system:command-gateway", {
                        "command_id": command_id, "reason": "Adapter explicitly rejected the command.",
                    })
                    self._audit(conn, "system:command-gateway", "COMMAND_REJECTED", "command", command_id,
                                {"adapter_id": runtime_adapter.adapter_id})
                    detail = self._mission_detail(conn, mission_id)
                    detail["dispatch_outcome"] = "REJECTED"
                    detail["dispatch_replayed"] = False
                    return detail

                conn.execute("UPDATE commands SET status='ACKNOWLEDGED' WHERE id=?", (command_id,))
                conn.execute("UPDATE tasks SET status='ACCEPTED', updated_at=? WHERE id=(SELECT task_id FROM commands WHERE id=?)", (utc_now(), command_id))
                self._transition(conn, mission_id, "ACCEPTED", "system:command-gateway", {"acknowledgement_id": result.acknowledgement_id})
                if not result.execution_events:
                    self._audit(
                        conn, "system:execution-monitor", "COMMAND_AWAITING_ASYNC_EVENTS", "command", command_id,
                        {"mission_id": mission_id, "adapter_id": runtime_adapter.adapter_id,
                         "execution_mode": runtime_adapter.execution_mode, "physical_control_enabled": False},
                    )
                    detail = self._mission_detail(conn, mission_id)
                    detail["dispatch_outcome"] = "ACCEPTED_ASYNC"
                    detail["dispatch_replayed"] = False
                    detail["awaiting_execution_events"] = True
                    return detail
                for sequence_no, event in enumerate(result.execution_events, start=1):
                    conn.execute(
                        """INSERT INTO execution_events(id,command_id,state,occurred_at,payload_json,evidence_class)
                        VALUES (?,?,?,?,?,?)""",
                        (event["id"], command_id, event["state"], event["occurred_at"], json_dumps(event["payload"]), "SIMULATED"),
                    )
                    fingerprint = hashlib.sha256(json.dumps(
                        {"adapter_id": runtime_adapter.adapter_id, **event},
                        ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"),
                    ).encode("utf-8")).hexdigest()
                    conn.execute(
                        """INSERT INTO command_event_receipts
                        (command_id,adapter_id,external_event_id,sequence_no,payload_fingerprint,received_at)
                        VALUES (?,?,?,?,?,?)""",
                        (command_id, runtime_adapter.adapter_id, event["id"], sequence_no, fingerprint, utc_now()),
                    )
                    self._mission_event(conn, mission_id, "EXECUTION_EVENT", None, event["state"],
                                        "adapter:" + runtime_adapter.adapter_id, event["payload"])
                    if event["state"] == "RUNNING":
                        self._transition(conn, mission_id, "RUNNING", "system:execution-monitor", {"command_id": command_id})
                    elif event["state"] == "COMPLETED":
                        self._transition(conn, mission_id, "VERIFYING", "system:outcome-verifier", {"evidence_class": "SIMULATED"})

                conn.execute("UPDATE commands SET status='COMPLETED' WHERE id=?", (command_id,))
                conn.execute("UPDATE tasks SET status='COMPLETED', updated_at=? WHERE id=(SELECT task_id FROM commands WHERE id=?)", (utc_now(), command_id))
                self._transition(
                    conn, mission_id, "COMPLETED", "system:outcome-verifier",
                    {"verification": "SIMULATOR_CONFIRMED", "warning": "This is not physical-world evidence."},
                )
                evidence_id = new_id("evidence")
                conn.execute(
                    """INSERT INTO evidence
                    (id,mission_id,evidence_type,source_id,evidence_json,verification_status,evidence_class,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (evidence_id, mission_id, "SIMULATED_EXECUTION_RESULT", runtime_adapter.adapter_id,
                     json_dumps({"command_id": command_id, "events": result.execution_events, "physical_verification": False}),
                     "SIMULATOR_CONFIRMED_NOT_PHYSICAL", "SIMULATED", utc_now()),
                )
                self._audit(conn, "system:outcome-verifier", "SIMULATED_OUTCOME_RECORDED", "evidence", evidence_id,
                            {"mission_id": mission_id, "command_id": command_id})
                detail = self._mission_detail(conn, mission_id)
                detail["dispatch_outcome"] = "COMPLETED_SIMULATED"
                detail["dispatch_replayed"] = False
                return detail
        except Exception as exc:
            # A persistence/conformance failure after the adapter was invoked is
            # ambiguous: preserve UNKNOWN rather than reporting a false success.
            return self._mark_dispatch_unknown(mission_id, command_id, type(exc).__name__)

    def ingest_execution_event(self, command_id: str, adapter_id: str, event: dict[str, Any]) -> dict[str, Any]:
        """Persist one ordered event from a trusted, in-process runtime adapter.

        This method is not a public unauthenticated device endpoint. The current
        release accepts only the code-bundled simulator adapter. A future device
        bridge must add authenticated transport and an explicit physical-safety
        review before calling this boundary.
        """
        if not isinstance(event, dict):
            raise ServiceError("Execution event must be a JSON object.", 400, "invalid_execution_event")
        with self.db.transaction(immediate=True) as conn:
            command = conn.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if command is None:
                raise ServiceError("Command was not found.", 404, "command_not_found")
            mission = conn.execute("SELECT * FROM missions WHERE id=?", (command["mission_id"],)).fetchone()
            if mission is None:
                raise ServiceError("Mission was not found.", 404, "mission_not_found")
            if adapter_id != command["adapter_id"]:
                raise ServiceError("Event adapter does not match the command adapter.", 403, "adapter_source_mismatch")
            try:
                adapter = self.robot_adapter_registry.get(adapter_id)
            except KeyError as exc:
                raise ServiceError("Event adapter is not in the runtime allowlist.", 403, "adapter_not_allowlisted") from exc
            if not getattr(adapter, "supports_deferred_events", False):
                raise ServiceError("This adapter has no deferred-event contract.", 403, "async_events_not_supported")
            if not adapter.supports_asset(command["asset_id"]):
                raise ServiceError("Event adapter does not support the command asset.", 403, "adapter_asset_mismatch")
            if not str(adapter.execution_mode).startswith("SIMULATOR"):
                raise ServiceError("Physical adapter event ingress is disabled in this build.", 403, "physical_event_ingress_disabled")

            previous_receipt = conn.execute(
                "SELECT * FROM command_event_receipts WHERE command_id=? AND adapter_id=? AND external_event_id=?",
                (command_id, adapter_id, str(event.get("id", ""))),
            ).fetchone()
            # Validate identity and strict payload structure before comparing a replay.
            if previous_receipt:
                try:
                    canonical = json.dumps(
                        {"adapter_id": adapter_id, **event}, ensure_ascii=False, sort_keys=True,
                        allow_nan=False, separators=(",", ":"),
                    )
                except (TypeError, ValueError) as exc:
                    raise ServiceError("Execution event is not strict JSON data.", 400, "invalid_execution_event") from exc
                fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                if fingerprint != previous_receipt["payload_fingerprint"]:
                    raise ServiceError("An event identifier was reused with different content.", 409, "event_idempotency_conflict")
                detail = self._mission_detail(conn, command["mission_id"])
                detail["event_duplicate"] = True
                detail["event_sequence_no"] = previous_receipt["sequence_no"]
                return detail

            if mission["status"] not in {"ACCEPTED", "RUNNING"} or command["status"] not in {"ACKNOWLEDGED", "RUNNING"}:
                raise ServiceError("Command is not awaiting execution events.", 409, "command_not_awaiting_events")
            count_row = conn.execute(
                "SELECT COUNT(*) AS total FROM command_event_receipts WHERE command_id=?", (command_id,)
            ).fetchone()
            expected_sequence = int(count_row["total"]) + 1
            last_event = conn.execute(
                """SELECT ee.occurred_at,ee.state FROM execution_events ee
                JOIN command_event_receipts cer ON cer.command_id=ee.command_id AND cer.external_event_id=ee.id
                WHERE ee.command_id=? ORDER BY cer.sequence_no DESC LIMIT 1""",
                (command_id,),
            ).fetchone()
            previous_state = mission["status"]
            try:
                normalized = validate_async_execution_event(
                    event, expected_sequence=expected_sequence, previous_state=previous_state,
                    command_created_at=command["created_at"],
                    previous_occurred_at=last_event["occurred_at"] if last_event else None,
                )
                canonical = json.dumps(
                    {"adapter_id": adapter_id, **normalized}, ensure_ascii=False, sort_keys=True,
                    allow_nan=False, separators=(",", ":"),
                )
            except (AdapterProtocolError, TypeError, ValueError) as exc:
                raise ServiceError(str(exc), 400, "invalid_execution_event") from exc
            fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

            sequence_conflict = conn.execute(
                "SELECT external_event_id FROM command_event_receipts WHERE command_id=? AND sequence_no=?",
                (command_id, expected_sequence),
            ).fetchone()
            if sequence_conflict:
                raise ServiceError("Execution sequence number has already been used.", 409, "event_sequence_conflict")

            received_at = utc_now()
            conn.execute(
                """INSERT INTO execution_events(id,command_id,state,occurred_at,payload_json,evidence_class)
                VALUES (?,?,?,?,?,?)""",
                (normalized["id"], command_id, normalized["state"], normalized["occurred_at"],
                 json_dumps(normalized["payload"]), "SIMULATED"),
            )
            conn.execute(
                """INSERT INTO command_event_receipts
                (command_id,adapter_id,external_event_id,sequence_no,payload_fingerprint,received_at)
                VALUES (?,?,?,?,?,?)""",
                (command_id, adapter_id, normalized["id"], expected_sequence, fingerprint, received_at),
            )
            state = normalized["state"]
            self._mission_event(
                conn, command["mission_id"], "EXECUTION_EVENT", mission["status"], state,
                "adapter:" + adapter_id, {"event_id": normalized["id"], "sequence_no": expected_sequence,
                                           "evidence_class": "SIMULATED", "payload": normalized["payload"]},
            )
            if state == "RUNNING":
                conn.execute("UPDATE commands SET status='RUNNING' WHERE id=?", (command_id,))
                conn.execute("UPDATE tasks SET status='RUNNING',updated_at=? WHERE id=?", (received_at, command["task_id"]))
                self._transition(conn, command["mission_id"], "RUNNING", "system:execution-monitor",
                                 {"command_id": command_id, "event_id": normalized["id"], "sequence_no": expected_sequence})
            elif state == "FAILED":
                conn.execute("UPDATE commands SET status='FAILED' WHERE id=?", (command_id,))
                conn.execute("UPDATE tasks SET status='FAILED',updated_at=? WHERE id=?", (received_at, command["task_id"]))
                self._transition(conn, command["mission_id"], "FAILED", "system:execution-monitor",
                                 {"command_id": command_id, "event_id": normalized["id"], "sequence_no": expected_sequence})
            elif state == "COMPLETED":
                conn.execute("UPDATE commands SET status='COMPLETED' WHERE id=?", (command_id,))
                conn.execute("UPDATE tasks SET status='COMPLETED',updated_at=? WHERE id=?", (received_at, command["task_id"]))
                self._transition(conn, command["mission_id"], "VERIFYING", "system:outcome-verifier",
                                 {"command_id": command_id, "evidence_class": "SIMULATED"})
                self._transition(
                    conn, command["mission_id"], "COMPLETED", "system:outcome-verifier",
                    {"verification": "SIMULATOR_CONFIRMED", "warning": "This is not physical-world evidence."},
                )
                evidence_id = new_id("evidence")
                conn.execute(
                    """INSERT INTO evidence
                    (id,mission_id,evidence_type,source_id,evidence_json,verification_status,evidence_class,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (evidence_id, command["mission_id"], "SIMULATED_EXECUTION_RESULT", adapter_id,
                     json_dumps({"command_id": command_id, "event_id": normalized["id"],
                                 "physical_verification": False, "event_sequence": expected_sequence}),
                     "SIMULATOR_CONFIRMED_NOT_PHYSICAL", "SIMULATED", received_at),
                )
            self._audit(
                conn, "adapter:" + adapter_id, "EXECUTION_EVENT_INGESTED", "command", command_id,
                {"mission_id": command["mission_id"], "event_id": normalized["id"],
                 "sequence_no": expected_sequence, "state": state, "evidence_class": "SIMULATED"},
            )
            detail = self._mission_detail(conn, command["mission_id"])
            detail["event_duplicate"] = False
            detail["event_sequence_no"] = expected_sequence
            detail["event_state"] = state
            return detail

    def advance_simulated_execution(self, command_id: str, expected_sequence_no: Any) -> dict[str, Any]:
        """Advance one expected step; repeated HTTP requests cannot skip a step."""
        if isinstance(expected_sequence_no, bool) or not isinstance(expected_sequence_no, int) or expected_sequence_no < 1:
            raise ServiceError("A positive expected sequence number is required.", 400, "invalid_event_sequence")
        with self.db.connection() as conn:
            command = conn.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if command is None:
                raise ServiceError("Command was not found.", 404, "command_not_found")
            adapter_id = str(command["adapter_id"])
            try:
                adapter = self.robot_adapter_registry.get(adapter_id)
            except KeyError as exc:
                raise ServiceError("Runtime adapter is not allowlisted.", 403, "adapter_not_allowlisted") from exc
            if not getattr(adapter, "supports_deferred_events", False) or not str(adapter.execution_mode).startswith("SIMULATOR"):
                raise ServiceError("This command is not attached to an asynchronous simulator.", 403, "simulator_step_not_available")
            count = int(conn.execute(
                "SELECT COUNT(*) FROM command_event_receipts WHERE command_id=?", (command_id,)
            ).fetchone()[0])
            if expected_sequence_no <= count:
                existing = conn.execute(
                    """SELECT ee.id,ee.state,ee.occurred_at,ee.payload_json,cer.sequence_no
                    FROM command_event_receipts cer JOIN execution_events ee
                    ON ee.command_id=cer.command_id AND ee.id=cer.external_event_id
                    WHERE cer.command_id=? AND cer.sequence_no=?""",
                    (command_id, expected_sequence_no),
                ).fetchone()
                if existing is None:
                    raise ServiceError("The requested simulator step cannot be replayed.", 409, "event_replay_unavailable")
                detail = self._mission_detail(conn, command["mission_id"])
                detail["event_duplicate"] = True
                detail["event_sequence_no"] = existing["sequence_no"]
                detail["event_state"] = existing["state"]
                return detail
            if expected_sequence_no != count + 1:
                raise ServiceError("Simulator step is out of sequence.", 409, "event_sequence_mismatch")
            parameters = json_loads(command["parameters_json"], {})
            skill = str(command["skill"])
            command_created_at = str(command["created_at"])
        event = adapter.next_execution_event(
            command_id, skill, parameters, expected_sequence_no, command_created_at
        )
        if event is None:
            raise ServiceError("The simulator has no pending execution events.", 409, "no_pending_simulator_events")
        return self.ingest_execution_event(command_id, adapter_id, event)

    def sweep_expired_commands(self, now: str | None = None) -> dict[str, Any]:
        """Move overdue acknowledged/running commands to UNKNOWN; never retry them."""
        now_value = now or utc_now()
        try:
            current_time = _parse_time(now_value)
            if current_time.tzinfo is None or current_time.utcoffset() is None:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise ServiceError("Sweep time must be a timezone-aware timestamp.", 400, "invalid_sweep_time") from exc

        expired: list[dict[str, str]] = []
        with self.db.transaction(immediate=True) as conn:
            rows = conn.execute(
                """SELECT c.id AS command_id,c.mission_id,c.task_id,c.status AS command_status,
                          c.expires_at,m.status AS mission_status
                   FROM commands c JOIN missions m ON m.id=c.mission_id
                   WHERE c.status IN ('REQUESTED','ACKNOWLEDGED','RUNNING')
                     AND m.status IN ('DISPATCHED','ACCEPTED','RUNNING','UNKNOWN')
                   ORDER BY c.created_at"""
            ).fetchall()
            for row in rows:
                overdue = False
                try:
                    expiry = _parse_time(str(row["expires_at"]))
                    if expiry.tzinfo is None or expiry.utcoffset() is None:
                        overdue = True
                    else:
                        overdue = expiry.astimezone(timezone.utc) <= current_time.astimezone(timezone.utc)
                except (TypeError, ValueError):
                    # An invalid deadline cannot be trusted; fail closed.
                    overdue = True
                if not overdue:
                    continue

                changed = conn.execute(
                    "UPDATE commands SET status='UNKNOWN' WHERE id=? AND status IN ('REQUESTED','ACKNOWLEDGED','RUNNING')",
                    (row["command_id"],),
                ).rowcount
                if not changed:
                    continue
                conn.execute("UPDATE tasks SET status='UNKNOWN',updated_at=? WHERE id=?", (now_value, row["task_id"]))
                mission_status = str(row["mission_status"])
                if mission_status != "UNKNOWN":
                    try:
                        self._transition(
                            conn, row["mission_id"], "UNKNOWN", "system:execution-deadline-monitor",
                            {"command_id": row["command_id"], "reason": "EXECUTION_DEADLINE_EXPIRED", "retry_allowed": False},
                        )
                    except InvalidTransition:
                        self._mission_event(
                            conn, row["mission_id"], "COMMAND_DEADLINE_EXPIRED", mission_status, mission_status,
                            "system:execution-deadline-monitor", {"command_id": row["command_id"], "transition_blocked": True},
                        )
                else:
                    self._mission_event(
                        conn, row["mission_id"], "COMMAND_DEADLINE_EXPIRED", "UNKNOWN", "UNKNOWN",
                        "system:execution-deadline-monitor", {"command_id": row["command_id"]},
                    )
                self._audit(
                    conn, "system:execution-deadline-monitor", "COMMAND_EXECUTION_DEADLINE_EXPIRED",
                    "command", row["command_id"],
                    {"mission_id": row["mission_id"], "previous_command_status": row["command_status"],
                     "expires_at": row["expires_at"], "swept_at": now_value, "retry_allowed": False},
                )
                expired.append({"command_id": row["command_id"], "mission_id": row["mission_id"]})

        return {
            "checked_at": now_value,
            "expired_count": len(expired),
            "expired": expired,
            "policy": "MARK_UNKNOWN_NO_AUTOMATIC_RETRY",
        }

    def list_missions(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """SELECT m.*, o.quantity AS observation_quantity, o.value AS observation_value,
                o.unit AS observation_unit, a.name AS asset_name
                FROM missions m LEFT JOIN observations o ON o.id=m.source_observation_id
                LEFT JOIN assets a ON a.id=m.assigned_asset_id
                ORDER BY m.updated_at DESC"""
            ).fetchall()
            return [
                {
                    **dict(row),
                    "observation": {
                        "quantity": row["observation_quantity"],
                        "value": row["observation_value"],
                        "unit": row["observation_unit"],
                    },
                    "asset_name": row["asset_name"],
                }
                for row in rows
            ]

    def _mission_detail(self, conn: sqlite3.Connection, mission_id: str) -> dict[str, Any]:
        mission_row = conn.execute("SELECT * FROM missions WHERE id=?", (mission_id,)).fetchone()
        if mission_row is None:
            raise ServiceError("Mission was not found.", 404, "mission_not_found")
        mission = dict(mission_row)
        task_rows = conn.execute("SELECT * FROM tasks WHERE mission_id=? ORDER BY created_at", (mission_id,)).fetchall()
        tasks = [
            {
                **dict(row),
                "depends_on": json_loads(row["depends_on_json"], []),
                "parameters": json_loads(row["parameters_json"], {}),
            }
            for row in task_rows
        ]
        proposal_row = conn.execute("SELECT * FROM proposals WHERE mission_id=? ORDER BY created_at DESC LIMIT 1", (mission_id,)).fetchone()
        proposal = None
        if proposal_row:
            proposal = {**dict(proposal_row), "output": json_loads(proposal_row["output_json"], {})}
        decisions = [dict(row) for row in conn.execute("SELECT * FROM decisions WHERE mission_id=? ORDER BY created_at", (mission_id,)).fetchall()]
        commands = [dict(row) for row in conn.execute("SELECT * FROM commands WHERE mission_id=? ORDER BY created_at", (mission_id,)).fetchall()]
        for command in commands:
            command["parameters"] = json_loads(command.pop("parameters_json"), {})
            command["acknowledgements"] = [dict(row) for row in conn.execute("SELECT * FROM acknowledgements WHERE command_id=? ORDER BY received_at", (command["id"],)).fetchall()]
            command["execution_events"] = [
                {**dict(row), "payload": json_loads(row["payload_json"], {})}
                for row in conn.execute(
                    """SELECT ee.*,cer.sequence_no,cer.adapter_id AS event_adapter_id,cer.received_at AS event_received_at
                    FROM execution_events ee LEFT JOIN command_event_receipts cer
                    ON cer.command_id=ee.command_id AND cer.external_event_id=ee.id
                    WHERE ee.command_id=? ORDER BY COALESCE(cer.sequence_no,0),ee.occurred_at""",
                    (command["id"],),
                ).fetchall()
            ]
            receipt_count = int(conn.execute(
                "SELECT COUNT(*) FROM command_event_receipts WHERE command_id=?", (command["id"],)
            ).fetchone()[0])
            command["next_event_sequence"] = receipt_count + 1
            command["simulator_step_available"] = bool(
                command["adapter_id"] == self.robot.adapter_id
                and command["status"] in {"ACKNOWLEDGED", "RUNNING"}
                and mission["status"] in {"ACCEPTED", "RUNNING"}
            )
        evidence = [
            {**dict(row), "evidence": json_loads(row["evidence_json"], {})}
            for row in conn.execute("SELECT * FROM evidence WHERE mission_id=? ORDER BY created_at", (mission_id,)).fetchall()
        ]
        preflight_rows = conn.execute(
            "SELECT * FROM mission_preflight_runs WHERE mission_id=? ORDER BY created_at DESC LIMIT 10",
            (mission_id,),
        ).fetchall()
        preflight_runs = [
            {**dict(row), "checks": json_loads(row["checks_json"], []), "result": json_loads(row["result_json"], {})}
            for row in preflight_rows
        ]
        events = [
            {**dict(row), "payload": json_loads(row["payload_json"], {})}
            for row in conn.execute("SELECT * FROM mission_events WHERE mission_id=? ORDER BY occurred_at", (mission_id,)).fetchall()
        ]
        observation_row = conn.execute("SELECT * FROM observations WHERE id=?", (mission["source_observation_id"],)).fetchone()
        asset_row = conn.execute("SELECT * FROM assets WHERE id=?", (mission["assigned_asset_id"],)).fetchone() if mission["assigned_asset_id"] else None
        mission["tasks"] = tasks
        mission["proposal"] = proposal
        mission["decisions"] = decisions
        mission["commands"] = commands
        mission["evidence"] = evidence
        mission["preflight_runs"] = preflight_runs
        mission["events"] = events
        mission["observation"] = self._observation_dict(observation_row) if observation_row else None
        mission["asset"] = self._asset_dict(asset_row) if asset_row else None
        return mission

    def get_mission(self, mission_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            return self._mission_detail(conn, mission_id)

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 250))
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            return [
                {**dict(row), "details": json_loads(row["details_json"], {})}
                for row in rows
            ]

    def model_status(self, scope: str = "default") -> dict[str, Any]:
        return self.model_gateway.status(scope)

    def model_runtime_settings(self) -> dict[str, Any]:
        return self.model_gateway.runtime_settings()

    def activate_model_provider(self, provider_id: str, model_id: str, enable_agent_models: bool, actor_id: str) -> dict[str, Any]:
        result = self.model_gateway.activate_provider(provider_id, model_id, enable_agent_models, actor_id)
        self.model_agents_enabled = bool(self.model_gateway.runtime_settings().get("effective_agent_models_enabled"))
        self.agent_registry.model_agents_enabled = self.model_agents_enabled
        return result

    def model_provider_catalog(self) -> dict[str, Any]:
        return self.model_gateway.catalog_status()

    def save_model_provider_credentials(self, provider_id: str, api_key: str, base_url: str, actor_id: str) -> dict[str, Any]:
        result = self.model_gateway.save_provider_credentials(provider_id, api_key, base_url)
        with self.db.transaction(immediate=True) as conn:
            self._audit(
                conn, actor_id, "MODEL_PROVIDER_CREDENTIAL_SAVED", "model_provider", provider_id,
                {"api_key_present": bool(result.get("api_key_present")), "base_url_override": bool(result.get("base_url_override")), "storage": "LOCAL_ENCRYPTED_VAULT"},
            )
        return result

    def remove_model_provider_credentials(self, provider_id: str, actor_id: str) -> dict[str, Any]:
        result = self.model_gateway.remove_provider_credentials(provider_id)
        with self.db.transaction(immediate=True) as conn:
            self._audit(conn, actor_id, "MODEL_PROVIDER_CREDENTIAL_REMOVED", "model_provider", provider_id, {"removed": bool(result.get("removed"))})
        return result

    def discover_model_provider_models(self, provider_id: str) -> dict[str, Any]:
        return self.model_gateway.discover_models(provider_id)

    def select_model_route(self, scope: str, provider_id: str, model_id: str, actor_id: str) -> dict[str, Any]:
        result = self.model_gateway.select_route(scope, provider_id, model_id, actor_id)
        self.model_agents_enabled = bool(self.model_gateway.runtime_settings().get("effective_agent_models_enabled"))
        self.agent_registry.model_agents_enabled = self.model_agents_enabled
        return result

    def model_agent_routes(self) -> dict[str, Any]:
        return self.model_gateway.agent_routes()

    def select_model_agent_route(self, role_key: str, provider_id: str, model_id: str, actor_id: str) -> dict[str, Any]:
        result = self.model_gateway.select_agent_route(role_key, provider_id, model_id, actor_id)
        self.model_agents_enabled = bool(self.model_gateway.runtime_settings().get("effective_agent_models_enabled"))
        self.agent_registry.model_agents_enabled = self.model_agents_enabled
        return result

    def clear_model_agent_route(self, role_key: str, actor_id: str) -> dict[str, Any]:
        return self.model_gateway.clear_agent_route(role_key, actor_id)

    def model_usage_summary(self, limit: int = 60) -> dict[str, Any]:
        return self.model_gateway.usage_summary(limit)

    def test_model_generation(self, scope: str, provider_id: str, model_id: str) -> dict[str, Any]:
        return self.model_gateway.test_generation(scope, provider_id, model_id)

    def probe_model_provider(self, provider_id: str | None = None, scope: str = "default") -> dict[str, Any]:
        try:
            result = self.model_gateway.probe(scope=scope, provider_id=provider_id)
        except ProviderUnavailable as exc:
            route = self.model_gateway.route_for(scope)
            result = {
                "provider": provider_id or route["provider_id"],
                "reachable": False,
                "configured": False,
                "model_configured": bool(route.get("model_id")),
                "model_available": False,
                "status": "UNAVAILABLE",
                "error_code": "provider_unavailable",
                "note": str(exc),
            }
        with self.db.transaction(immediate=True) as conn:
            self._audit(
                conn,
                "model-gateway:" + str(result.get("provider", "unknown")),
                "MODEL_PROVIDER_PROBED",
                "model_provider",
                str(result.get("provider", "unknown")),
                {
                    "status": result.get("status"),
                    "reachable": bool(result.get("reachable")),
                    "model_available": result.get("model_available"),
                    "error_code": result.get("error_code"),
                },
            )
        return result

    def model_advice(self, observation_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM observations WHERE id=?", (observation_id,)).fetchone()
            if row is None:
                raise ServiceError("Observation was not found.", 404, "observation_not_found")
            observation = self._observation_dict(row)
        try:
            result = self.model_gateway.summarize(observation)
        except ProviderUnavailable as exc:
            raise ServiceError(str(exc), 503, "model_provider_unavailable") from exc
        with self.db.transaction(immediate=True) as conn:
            self._audit(
                conn,
                "model-gateway:" + result.provider,
                "ADVISORY_SUMMARY_GENERATED",
                "observation",
                observation_id,
                {"provider": result.provider, "model": result.model, "advisory_only": True},
            )
        return {
            "text": result.text,
            "provider": result.provider,
            "model": result.model,
            "advisory_only": result.advisory_only,
            "evidence_class": observation["evidence_class"],
        }

    def overview(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            asset_count = conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
            simulated_assets = conn.execute("SELECT COUNT(*) FROM assets WHERE integration_mode='simulator'").fetchone()[0]
            waiting = conn.execute("SELECT COUNT(*) FROM missions WHERE status='WAITING_APPROVAL'").fetchone()[0]
            active_missions = conn.execute("SELECT COUNT(*) FROM missions WHERE status IN ('READY','RESERVED','DISPATCHED','ACCEPTED','RUNNING','VERIFYING')").fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM missions WHERE status='COMPLETED'").fetchone()[0]
            observations = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            recent = conn.execute(
                """SELECT m.id,m.title,m.status,m.updated_at,a.name AS asset_name
                FROM missions m LEFT JOIN assets a ON a.id=m.assigned_asset_id
                ORDER BY m.updated_at DESC LIMIT 5"""
            ).fetchall()
            activity = conn.execute("SELECT * FROM audit_events ORDER BY created_at DESC LIMIT 6").fetchall()
            return {
                "environment": "LOCAL_DEMO",
                "evidence_mode": "SIMULATED + EXTERNAL_REPORTED",
                "assets_total": asset_count,
                "simulated_assets": simulated_assets,
                "pending_approvals": waiting,
                "active_missions": active_missions,
                "completed_missions": completed,
                "observations_total": observations,
                "recent_missions": [dict(row) for row in recent],
                "recent_activity": [
                    {**dict(row), "details": json_loads(row["details_json"], {})}
                    for row in activity
                ],
            }
