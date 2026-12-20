"""SQLite database lifecycle and schema migration."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 17

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    integration_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    capabilities_json TEXT NOT NULL DEFAULT '[]',
    location TEXT,
    source_label TEXT NOT NULL DEFAULT 'MANUAL',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type);
CREATE INDEX IF NOT EXISTS idx_assets_status ON assets(status);

CREATE TABLE IF NOT EXISTS observations (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    quantity TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    location_json TEXT,
    calibration_ref TEXT,
    quality_flags_json TEXT NOT NULL DEFAULT '[]',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    schema_version TEXT NOT NULL DEFAULT '1.0.0',
    evidence_class TEXT NOT NULL DEFAULT 'SIMULATED',
    created_at TEXT NOT NULL,
    FOREIGN KEY(asset_id) REFERENCES assets(id)
);
CREATE INDEX IF NOT EXISTS idx_observations_observed ON observations(observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_observations_source ON observations(source_id);

CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    mission_type TEXT NOT NULL,
    status TEXT NOT NULL,
    source_observation_id TEXT NOT NULL UNIQUE,
    assigned_asset_id TEXT,
    summary TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(source_observation_id) REFERENCES observations(id),
    FOREIGN KEY(assigned_asset_id) REFERENCES assets(id)
);
CREATE INDEX IF NOT EXISTS idx_missions_status ON missions(status);
CREATE INDEX IF NOT EXISTS idx_missions_updated ON missions(updated_at DESC);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    status TEXT NOT NULL,
    skill TEXT NOT NULL,
    assigned_asset_id TEXT,
    depends_on_json TEXT NOT NULL DEFAULT '[]',
    parameters_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE,
    FOREIGN KEY(assigned_asset_id) REFERENCES assets(id)
);
CREATE INDEX IF NOT EXISTS idx_tasks_mission ON tasks(mission_id);

CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    output_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    adapter_id TEXT NOT NULL,
    skill TEXT NOT NULL,
    parameters_json TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id),
    FOREIGN KEY(task_id) REFERENCES tasks(id),
    FOREIGN KEY(asset_id) REFERENCES assets(id)
);
CREATE INDEX IF NOT EXISTS idx_commands_mission ON commands(mission_id);

CREATE TABLE IF NOT EXISTS acknowledgements (
    id TEXT PRIMARY KEY,
    command_id TEXT NOT NULL,
    state TEXT NOT NULL,
    source TEXT NOT NULL,
    received_at TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY(command_id) REFERENCES commands(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS execution_events (
    id TEXT PRIMARY KEY,
    command_id TEXT NOT NULL,
    state TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    evidence_class TEXT NOT NULL DEFAULT 'SIMULATED',
    FOREIGN KEY(command_id) REFERENCES commands(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_execution_command ON execution_events(command_id, occurred_at);

CREATE TABLE IF NOT EXISTS evidence (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    evidence_class TEXT NOT NULL DEFAULT 'SIMULATED',
    created_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS mission_events (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT,
    actor_id TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    occurred_at TEXT NOT NULL,
    FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_mission_events_mission ON mission_events(mission_id, occurred_at);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
"""


class Database:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=8.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 8000")
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def migrate(self) -> None:
        with self.connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            current = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if current < 1:
                conn.executescript(SCHEMA_SQL)
                conn.execute("PRAGMA user_version = 1")
                current = 1
            if current < 2:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS sensor_ingest_receipts (
                        source_id TEXT NOT NULL,
                        external_event_id TEXT NOT NULL,
                        observation_id TEXT NOT NULL,
                        payload_fingerprint TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        PRIMARY KEY(source_id, external_event_id),
                        FOREIGN KEY(observation_id) REFERENCES observations(id) ON DELETE CASCADE
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sensor_ingest_observation ON sensor_ingest_receipts(observation_id)"
                )
                conn.execute("PRAGMA user_version = 2")
            if current < 3:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS robot_adapters (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        protocol_family TEXT NOT NULL,
                        vendor TEXT,
                        adapter_version TEXT NOT NULL,
                        support_status TEXT NOT NULL,
                        documentation_ref TEXT,
                        declared_capabilities_json TEXT NOT NULL DEFAULT '[]',
                        adapter_kind TEXT NOT NULL DEFAULT 'EXTERNAL_CANDIDATE',
                        lifecycle_status TEXT NOT NULL DEFAULT 'REGISTERED_UNVERIFIED',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_robot_adapters_protocol ON robot_adapters(protocol_family);
                    CREATE INDEX IF NOT EXISTS idx_robot_adapters_status ON robot_adapters(lifecycle_status);

                    CREATE TABLE IF NOT EXISTS robot_integrations (
                        id TEXT PRIMARY KEY,
                        asset_id TEXT NOT NULL,
                        adapter_id TEXT NOT NULL,
                        lifecycle_status TEXT NOT NULL DEFAULT 'MANUAL_ONLY',
                        discovery_level TEXT NOT NULL DEFAULT 'MANUALLY_REGISTERED',
                        read_access TEXT NOT NULL DEFAULT 'NONE',
                        task_interface TEXT NOT NULL DEFAULT 'NONE',
                        control_scope TEXT NOT NULL DEFAULT 'NO_WRITE',
                        evidence_level TEXT NOT NULL DEFAULT 'NONE',
                        safety_assurance TEXT NOT NULL DEFAULT 'UNASSESSED',
                        connectivity TEXT NOT NULL DEFAULT 'UNKNOWN',
                        support_status TEXT NOT NULL DEFAULT 'UNASSESSED',
                        notes TEXT NOT NULL DEFAULT '',
                        reviewed_by TEXT,
                        review_reason TEXT,
                        reviewed_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(asset_id, adapter_id),
                        FOREIGN KEY(asset_id) REFERENCES assets(id),
                        FOREIGN KEY(adapter_id) REFERENCES robot_adapters(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_robot_integrations_asset ON robot_integrations(asset_id);
                    CREATE INDEX IF NOT EXISTS idx_robot_integrations_status ON robot_integrations(lifecycle_status);

                    CREATE TABLE IF NOT EXISTS robot_integration_checks (
                        id TEXT PRIMARY KEY,
                        integration_id TEXT NOT NULL,
                        check_key TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'NOT_ASSESSED',
                        evidence_class TEXT NOT NULL DEFAULT 'NONE',
                        evidence_ref TEXT NOT NULL DEFAULT '',
                        notes TEXT NOT NULL DEFAULT '',
                        checked_by TEXT NOT NULL DEFAULT 'local_operator',
                        checked_at TEXT NOT NULL,
                        UNIQUE(integration_id, check_key),
                        FOREIGN KEY(integration_id) REFERENCES robot_integrations(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_robot_checks_integration ON robot_integration_checks(integration_id);
                    """
                )
                conn.execute("PRAGMA user_version = 3")
                current = 3
            if current < 4:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS mission_preflight_runs (
                        id TEXT PRIMARY KEY,
                        mission_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        checks_json TEXT NOT NULL,
                        result_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(mission_id) REFERENCES missions(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_mission_preflight_mission
                    ON mission_preflight_runs(mission_id, created_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 4")
                current = 4
            if current < 5:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS command_event_receipts (
                        command_id TEXT NOT NULL,
                        adapter_id TEXT NOT NULL,
                        external_event_id TEXT NOT NULL,
                        sequence_no INTEGER NOT NULL,
                        payload_fingerprint TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        PRIMARY KEY(command_id, adapter_id, external_event_id),
                        UNIQUE(command_id, sequence_no),
                        FOREIGN KEY(command_id) REFERENCES commands(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_command_event_receipts_sequence
                    ON command_event_receipts(command_id, sequence_no);
                    """
                )
                conn.execute("PRAGMA user_version = 5")
                current = 5
            if current < 6:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS agent_candidates (
                        id TEXT PRIMARY KEY,
                        agent_name TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        version TEXT NOT NULL,
                        transport TEXT NOT NULL,
                        documentation_ref TEXT,
                        declared_capabilities_json TEXT NOT NULL DEFAULT '[]',
                        requested_permissions_json TEXT NOT NULL DEFAULT '[]',
                        lifecycle_status TEXT NOT NULL DEFAULT 'REGISTERED_UNVERIFIED',
                        trust_status TEXT NOT NULL DEFAULT 'UNVERIFIED',
                        authority TEXT NOT NULL DEFAULT 'ADVISORY_ONLY',
                        connected INTEGER NOT NULL DEFAULT 0 CHECK (connected IN (0,1)),
                        execution_enabled INTEGER NOT NULL DEFAULT 0 CHECK (execution_enabled IN (0,1)),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(provider, agent_name, version)
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_candidates_status
                    ON agent_candidates(lifecycle_status, created_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 6")
                current = 6
            if current < 7:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS maintenance_runs (
                        id TEXT PRIMARY KEY,
                        trigger_source TEXT NOT NULL CHECK (trigger_source IN ('SCHEDULED','MANUAL')),
                        status TEXT NOT NULL CHECK (status IN ('RUNNING','SUCCEEDED','FAILED','INTERRUPTED')),
                        started_at TEXT NOT NULL,
                        completed_at TEXT,
                        duration_ms INTEGER NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
                        expired_count INTEGER NOT NULL DEFAULT 0 CHECK (expired_count >= 0),
                        result_json TEXT NOT NULL DEFAULT '{}',
                        error_code TEXT,
                        error_message TEXT
                    );
                    CREATE INDEX IF NOT EXISTS idx_maintenance_runs_started
                    ON maintenance_runs(started_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_maintenance_runs_status
                    ON maintenance_runs(status, started_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 7")
                current = 7
            if current < 8:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS device_heartbeats (
                        id TEXT PRIMARY KEY,
                        integration_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        adapter_id TEXT NOT NULL,
                        source_id TEXT NOT NULL,
                        external_event_id TEXT NOT NULL,
                        sequence_no INTEGER NOT NULL CHECK (sequence_no >= 1),
                        connection_state TEXT NOT NULL CHECK (connection_state IN ('ONLINE','DEGRADED','OFFLINE')),
                        observed_at TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        evidence_class TEXT NOT NULL DEFAULT 'EXTERNAL_REPORTED' CHECK (evidence_class = 'EXTERNAL_REPORTED'),
                        payload_fingerprint TEXT NOT NULL,
                        details_json TEXT NOT NULL DEFAULT '{}',
                        FOREIGN KEY(integration_id) REFERENCES robot_integrations(id),
                        FOREIGN KEY(asset_id) REFERENCES assets(id),
                        FOREIGN KEY(adapter_id) REFERENCES robot_adapters(id),
                        UNIQUE(source_id, external_event_id),
                        UNIQUE(integration_id, source_id, sequence_no)
                    );
                    CREATE INDEX IF NOT EXISTS idx_device_heartbeats_asset_received
                    ON device_heartbeats(asset_id, received_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_device_heartbeats_integration_sequence
                    ON device_heartbeats(integration_id, source_id, sequence_no DESC);

                    CREATE TABLE IF NOT EXISTS adapter_conformance_runs (
                        id TEXT PRIMARY KEY,
                        adapter_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('PASS','FAIL')),
                        checks_passed INTEGER NOT NULL CHECK (checks_passed >= 0),
                        checks_total INTEGER NOT NULL CHECK (checks_total >= 1),
                        result_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(adapter_id) REFERENCES robot_adapters(id),
                        FOREIGN KEY(asset_id) REFERENCES assets(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_adapter_conformance_created
                    ON adapter_conformance_runs(created_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 8")
                current = 8
            if current < 9:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS site_control_state (
                        id TEXT PRIMARY KEY CHECK (id = 'global'),
                        dispatch_inhibited INTEGER NOT NULL DEFAULT 0 CHECK (dispatch_inhibited IN (0,1)),
                        reason TEXT NOT NULL DEFAULT '',
                        changed_by TEXT NOT NULL DEFAULT 'system:migration',
                        updated_at TEXT NOT NULL
                    );
                    INSERT OR IGNORE INTO site_control_state
                    (id, dispatch_inhibited, reason, changed_by, updated_at)
                    VALUES ('global', 0, '', 'system:migration', strftime('%Y-%m-%dT%H:%M:%SZ','now'));
                    """
                )
                conn.execute("PRAGMA user_version = 9")
                current = 9
            if current < 10:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS auth_users (
                        id TEXT PRIMARY KEY,
                        username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        display_name TEXT NOT NULL,
                        role TEXT NOT NULL CHECK (role IN ('OPERATOR','SUPERVISOR')),
                        password_salt TEXT NOT NULL,
                        password_hash TEXT NOT NULL,
                        password_iterations INTEGER NOT NULL CHECK (password_iterations >= 100000),
                        is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_login_at TEXT
                    );
                    CREATE INDEX IF NOT EXISTS idx_auth_users_role_active ON auth_users(role,is_active);

                    CREATE TABLE IF NOT EXISTS auth_sessions (
                        token_hash TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        csrf_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        last_seen_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        revoked_at TEXT,
                        FOREIGN KEY(user_id) REFERENCES auth_users(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id,expires_at);

                    CREATE TABLE IF NOT EXISTS auth_bootstrap (
                        id TEXT PRIMARY KEY CHECK (id='global'),
                        token_hash TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        consumed_at TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS auth_login_attempts (
                        bucket TEXT PRIMARY KEY,
                        failures INTEGER NOT NULL CHECK (failures >= 0),
                        window_started_at TEXT NOT NULL,
                        blocked_until TEXT
                    );
                    """
                )
                conn.execute("PRAGMA user_version = 10")
                current = 10
            if current < 11:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS agent_runs (
                        id TEXT PRIMARY KEY,
                        observation_id TEXT NOT NULL UNIQUE,
                        status TEXT NOT NULL CHECK (status IN ('RUNNING','COMPLETED','DEGRADED_BLOCKED','BLOCKED','INTERRUPTED','FAILED')),
                        orchestration_version TEXT NOT NULL,
                        actor_id TEXT NOT NULL,
                        mission_id TEXT,
                        proposal_id TEXT,
                        decision TEXT,
                        summary_json TEXT NOT NULL DEFAULT '{}',
                        started_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        completed_at TEXT,
                        error_code TEXT,
                        error_message TEXT,
                        FOREIGN KEY(observation_id) REFERENCES observations(id),
                        FOREIGN KEY(mission_id) REFERENCES missions(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_runs_started ON agent_runs(started_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_agent_runs_status ON agent_runs(status, started_at DESC);

                    CREATE TABLE IF NOT EXISTS agent_run_steps (
                        id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL,
                        step_key TEXT NOT NULL,
                        agent_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1)),
                        depends_on_json TEXT NOT NULL DEFAULT '[]',
                        status TEXT NOT NULL CHECK (status IN ('PENDING','RUNNING','COMPLETED','SKIPPED','FAILED','INTERRUPTED')),
                        output_json TEXT NOT NULL DEFAULT '{}',
                        error_code TEXT,
                        error_message TEXT,
                        started_at TEXT,
                        completed_at TEXT,
                        duration_ms INTEGER NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
                        sequence_no INTEGER NOT NULL,
                        UNIQUE(run_id, step_key),
                        FOREIGN KEY(run_id) REFERENCES agent_runs(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_run_steps_order ON agent_run_steps(run_id, sequence_no);
                    CREATE INDEX IF NOT EXISTS idx_agent_run_steps_status ON agent_run_steps(run_id, status);

                    CREATE TABLE IF NOT EXISTS agent_run_events (
                        id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL,
                        sequence_no INTEGER NOT NULL,
                        event_type TEXT NOT NULL,
                        actor_id TEXT NOT NULL,
                        payload_json TEXT NOT NULL DEFAULT '{}',
                        occurred_at TEXT NOT NULL,
                        UNIQUE(run_id, sequence_no),
                        FOREIGN KEY(run_id) REFERENCES agent_runs(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_run_events_order ON agent_run_events(run_id, sequence_no);
                    """
                )
                proposal_columns = {row[1] for row in conn.execute("PRAGMA table_info(proposals)").fetchall()}
                if "orchestration_run_id" not in proposal_columns:
                    conn.execute("ALTER TABLE proposals ADD COLUMN orchestration_run_id TEXT")
                conn.execute("PRAGMA user_version = 11")
                current = 11
            if current < 12:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS agent_chat_conversations (
                        id TEXT PRIMARY KEY,
                        owner_key TEXT NOT NULL,
                        agent_key TEXT NOT NULL,
                        title TEXT NOT NULL DEFAULT 'New conversation',
                        status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','ARCHIVED')),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_message_at TEXT
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_chat_owner_updated
                    ON agent_chat_conversations(owner_key, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS agent_chat_messages (
                        id TEXT PRIMARY KEY,
                        conversation_id TEXT NOT NULL,
                        role TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
                        agent_key TEXT,
                        content TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('COMPLETED','PROVIDER_UNAVAILABLE','FAILED')),
                        provider TEXT,
                        model TEXT,
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(conversation_id) REFERENCES agent_chat_conversations(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_chat_messages_conversation
                    ON agent_chat_messages(conversation_id, created_at);

                    CREATE TABLE IF NOT EXISTS agent_chat_attachments (
                        id TEXT PRIMARY KEY,
                        conversation_id TEXT NOT NULL,
                        message_id TEXT,
                        owner_key TEXT NOT NULL,
                        original_name TEXT NOT NULL,
                        stored_name TEXT NOT NULL,
                        mime_type TEXT NOT NULL,
                        media_kind TEXT NOT NULL CHECK (media_kind IN ('IMAGE','AUDIO')),
                        size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
                        sha256 TEXT NOT NULL,
                        transcription_text TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(conversation_id) REFERENCES agent_chat_conversations(id) ON DELETE CASCADE,
                        FOREIGN KEY(message_id) REFERENCES agent_chat_messages(id) ON DELETE SET NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_chat_attachments_message
                    ON agent_chat_attachments(message_id);
                    CREATE INDEX IF NOT EXISTS idx_agent_chat_attachments_owner
                    ON agent_chat_attachments(owner_key, created_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 12")
                current = 12
            if current < 13:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS model_gateway_routes (
                        scope TEXT PRIMARY KEY CHECK (scope IN ('default','chat','agents','transcription')),
                        provider_id TEXT NOT NULL,
                        model_id TEXT NOT NULL,
                        updated_by TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS model_gateway_calls (
                        id TEXT PRIMARY KEY,
                        scope TEXT NOT NULL,
                        operation TEXT NOT NULL,
                        provider_id TEXT NOT NULL,
                        model_id TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('SUCCEEDED','FAILED')),
                        input_tokens INTEGER,
                        output_tokens INTEGER,
                        total_tokens INTEGER,
                        cost_usd REAL,
                        latency_ms INTEGER NOT NULL DEFAULT 0,
                        request_id TEXT,
                        error_code TEXT,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_model_gateway_calls_created
                    ON model_gateway_calls(created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_model_gateway_calls_provider
                    ON model_gateway_calls(provider_id, created_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 13")
                current = 13
            if current < 14:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS agent_memory_records (
                        id TEXT PRIMARY KEY,
                        owner_key TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        tags_json TEXT NOT NULL DEFAULT '[]',
                        source_kind TEXT NOT NULL DEFAULT 'USER_SAVED',
                        source_conversation_id TEXT,
                        source_message_id TEXT,
                        verification_status TEXT NOT NULL DEFAULT 'USER_UNVERIFIED',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(source_conversation_id) REFERENCES agent_chat_conversations(id) ON DELETE SET NULL,
                        FOREIGN KEY(source_message_id) REFERENCES agent_chat_messages(id) ON DELETE SET NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_memory_owner_updated
                    ON agent_memory_records(owner_key, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS agent_collaboration_runs (
                        id TEXT PRIMARY KEY,
                        conversation_id TEXT NOT NULL,
                        owner_key TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('RUNNING','COMPLETED','DEGRADED','FAILED','INTERRUPTED')),
                        request_text TEXT NOT NULL,
                        planner_version TEXT NOT NULL,
                        plan_json TEXT NOT NULL DEFAULT '{}',
                        summary_json TEXT NOT NULL DEFAULT '{}',
                        started_at TEXT NOT NULL,
                        completed_at TEXT,
                        error_code TEXT,
                        error_message TEXT,
                        FOREIGN KEY(conversation_id) REFERENCES agent_chat_conversations(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_collab_owner_started
                    ON agent_collaboration_runs(owner_key, started_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_agent_collab_conversation
                    ON agent_collaboration_runs(conversation_id, started_at DESC);

                    CREATE TABLE IF NOT EXISTS agent_collaboration_steps (
                        id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL,
                        step_key TEXT NOT NULL,
                        role_key TEXT NOT NULL,
                        role_name TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('PENDING','RUNNING','COMPLETED','SKIPPED','FAILED','INTERRUPTED')),
                        tools_json TEXT NOT NULL DEFAULT '[]',
                        result_json TEXT NOT NULL DEFAULT '{}',
                        provider_id TEXT,
                        model_id TEXT,
                        duration_ms INTEGER NOT NULL DEFAULT 0,
                        error_code TEXT,
                        created_at TEXT NOT NULL,
                        completed_at TEXT,
                        UNIQUE(run_id, step_key),
                        FOREIGN KEY(run_id) REFERENCES agent_collaboration_runs(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_collab_steps_order
                    ON agent_collaboration_steps(run_id, created_at);

                    CREATE TABLE IF NOT EXISTS agent_collaboration_events (
                        id TEXT PRIMARY KEY,
                        run_id TEXT NOT NULL,
                        sequence_no INTEGER NOT NULL,
                        event_type TEXT NOT NULL,
                        payload_json TEXT NOT NULL DEFAULT '{}',
                        occurred_at TEXT NOT NULL,
                        UNIQUE(run_id, sequence_no),
                        FOREIGN KEY(run_id) REFERENCES agent_collaboration_runs(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_collab_events
                    ON agent_collaboration_events(run_id, sequence_no);
                    """
                )
                conn.execute("PRAGMA user_version = 14")
                current = 14
            if current < 15:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS agent_model_routes (
                        role_key TEXT PRIMARY KEY,
                        provider_id TEXT NOT NULL,
                        model_id TEXT NOT NULL,
                        updated_by TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_agent_model_routes_provider
                    ON agent_model_routes(provider_id);
                    """
                )
                conn.execute("PRAGMA user_version = 15")
                current = 15
            if current < 16:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS evidence_sources (
                        id TEXT PRIMARY KEY,
                        owner_key TEXT NOT NULL,
                        source_type TEXT NOT NULL,
                        evidence_class TEXT NOT NULL,
                        title TEXT NOT NULL,
                        reference TEXT NOT NULL DEFAULT '',
                        snapshot_json TEXT NOT NULL DEFAULT '{}',
                        sha256 TEXT NOT NULL,
                        review_status TEXT NOT NULL DEFAULT 'UNREVIEWED' CHECK (review_status IN ('UNREVIEWED','HUMAN_REVIEWED','REJECTED')),
                        review_reason TEXT,
                        reviewed_by TEXT,
                        reviewed_at TEXT,
                        created_by TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_evidence_sources_owner_created
                    ON evidence_sources(owner_key, created_at DESC);

                    CREATE TABLE IF NOT EXISTS claims (
                        id TEXT PRIMARY KEY,
                        owner_key TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        subject_key TEXT NOT NULL,
                        predicate TEXT NOT NULL,
                        predicate_key TEXT NOT NULL,
                        value_text TEXT NOT NULL,
                        value_kind TEXT NOT NULL CHECK (value_kind IN ('NUMBER','TEXT')),
                        value_key TEXT NOT NULL,
                        unit TEXT NOT NULL DEFAULT '',
                        unit_key TEXT NOT NULL DEFAULT '',
                        context TEXT NOT NULL DEFAULT '',
                        context_key TEXT NOT NULL DEFAULT '',
                        polarity TEXT NOT NULL DEFAULT 'NEUTRAL' CHECK (polarity IN ('POSITIVE','NEGATIVE','NEUTRAL')),
                        review_status TEXT NOT NULL DEFAULT 'UNREVIEWED' CHECK (review_status IN ('UNREVIEWED','REVIEWED_SUPPORTED','REVIEWED_UNSUPPORTED')),
                        review_reason TEXT,
                        reviewed_by TEXT,
                        reviewed_at TEXT,
                        created_by TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_claims_owner_created
                    ON claims(owner_key, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_claims_comparison
                    ON claims(owner_key, subject_key, predicate_key, context_key, unit_key);

                    CREATE TABLE IF NOT EXISTS claim_sources (
                        owner_key TEXT NOT NULL,
                        claim_id TEXT NOT NULL,
                        source_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY(claim_id, source_id),
                        FOREIGN KEY(claim_id) REFERENCES claims(id) ON DELETE CASCADE,
                        FOREIGN KEY(source_id) REFERENCES evidence_sources(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_claim_sources_owner
                    ON claim_sources(owner_key, claim_id);

                    CREATE TABLE IF NOT EXISTS claim_conflicts (
                        id TEXT PRIMARY KEY,
                        owner_key TEXT NOT NULL,
                        claim_a_id TEXT NOT NULL,
                        claim_b_id TEXT NOT NULL,
                        conflict_type TEXT NOT NULL CHECK (conflict_type IN ('VALUE_DISAGREEMENT','POLARITY_DISAGREEMENT')),
                        status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','WORKING_A','WORKING_B','INCOMPARABLE')) ,
                        chosen_claim_id TEXT,
                        rationale TEXT,
                        reviewed_by TEXT,
                        reviewed_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(owner_key, claim_a_id, claim_b_id),
                        FOREIGN KEY(claim_a_id) REFERENCES claims(id) ON DELETE CASCADE,
                        FOREIGN KEY(claim_b_id) REFERENCES claims(id) ON DELETE CASCADE,
                        FOREIGN KEY(chosen_claim_id) REFERENCES claims(id) ON DELETE SET NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_claim_conflicts_owner_status
                    ON claim_conflicts(owner_key, status, updated_at DESC);
                    """
                )
                conn.execute("PRAGMA user_version = 16")
                current = 16
            if current < 17:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS model_runtime_settings (
                        setting_key TEXT PRIMARY KEY,
                        setting_value TEXT NOT NULL,
                        updated_by TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    """
                )
                conn.execute("PRAGMA user_version = 17")
                current = 17
            if current > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema {current} is newer than supported schema {SCHEMA_VERSION}."
                )
