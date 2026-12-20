"""Owner-scoped evidence and claims ledger.

This ledger stores provenance and review decisions; it does not prove that a
source or claim is true. No remote URL is fetched and no AI output is auto-trusted.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.farmweave_service import ServiceError
from datetime import datetime, timezone


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

MAX_TITLE = 160
MAX_CONTENT = 12_000
MAX_REFERENCE = 1_024
MAX_SOURCES_PER_CLAIM = 8


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _key(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _numeric_key(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not number.is_finite():
        return None
    sign, raw_digits, exponent = number.as_tuple()
    digits = list(raw_digits)
    while digits and digits[0] == 0:
        digits.pop(0)
    while digits and digits[-1] == 0:
        digits.pop()
        exponent += 1
    if not digits:
        return "0"
    coefficient = "".join(str(digit) for digit in digits)
    return f"{'-' if sign else ''}{coefficient}e{exponent}"


def _clean(value: Any, field: str, maximum: int, required: bool = False) -> str:
    text = str("" if value is None else value).strip()
    if required and not text:
        raise ServiceError(f"{field} is required.", 400, "validation_error")
    if len(text) > maximum:
        raise ServiceError(f"{field} exceeds {maximum} characters.", 400, "validation_error")
    return text


class EvidenceLedgerService:
    SOURCE_TYPES = {
        "OBSERVATION", "ASSET_RECORD", "MISSION_RECORD", "EXECUTION_LOG",
        "AGENT_OUTPUT", "NEXUS_OUTPUT", "EXTERNAL_DOCUMENT", "OPERATOR_NOTE", "OTHER",
    }
    EVIDENCE_CLASSES = {"SIMULATED", "EXTERNAL_REPORTED", "PHYSICAL_REPORTED", "USER_PROVIDED", "AI_GENERATED", "DOCUMENTARY"}

    def __init__(self, db):
        self.db = db

    @staticmethod
    def _audit(conn, owner: str, actor: str, action: str, entity_type: str, entity_id: str, details: dict[str, Any]) -> None:
        conn.execute(
            "INSERT INTO audit_events (id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES (?,?,?,?,?,?,?)",
            ("aud_" + uuid.uuid4().hex, actor or owner, action, entity_type, entity_id, _json(details), utc_now()),
        )

    def list_all(self, owner: str) -> dict[str, list[dict[str, Any]]]:
        with self.db.connection() as conn:
            sources = conn.execute(
                "SELECT * FROM evidence_sources WHERE owner_key=? ORDER BY created_at DESC LIMIT 200", (owner,)
            ).fetchall()
            claims = conn.execute(
                "SELECT * FROM claims WHERE owner_key=? ORDER BY created_at DESC LIMIT 200", (owner,)
            ).fetchall()
            conflicts = conn.execute(
                "SELECT cf.*, ca.subject AS subject, ca.predicate AS predicate, ca.value_text AS value_a, ca.unit AS unit_a, "
                "cb.value_text AS value_b, cb.unit AS unit_b FROM claim_conflicts cf "
                "JOIN claims ca ON ca.id=cf.claim_a_id AND ca.owner_key=cf.owner_key "
                "JOIN claims cb ON cb.id=cf.claim_b_id AND cb.owner_key=cf.owner_key "
                "WHERE cf.owner_key=? ORDER BY cf.updated_at DESC LIMIT 200", (owner,)
            ).fetchall()
            links = conn.execute(
                "SELECT cs.claim_id, es.id AS source_id, es.title, es.source_type, es.evidence_class, es.review_status AS source_review_status, es.sha256 "
                "FROM claim_sources cs JOIN evidence_sources es ON es.id=cs.source_id "
                "WHERE cs.owner_key=? ORDER BY es.created_at DESC", (owner,)
            ).fetchall()
        by_claim: dict[str, list[dict[str, Any]]] = {}
        for link in links:
            by_claim.setdefault(link["claim_id"], []).append(dict(link))
        return {
            "sources": [dict(row) | {"snapshot": json.loads(row["snapshot_json"])} for row in sources],
            "claims": [dict(row) | {"sources": by_claim.get(row["id"], [])} for row in claims],
            "conflicts": [dict(row) for row in conflicts],
        }

    def create_source(self, owner: str, actor: str, payload: dict[str, Any]) -> dict[str, Any]:
        source_type = _clean(payload.get("source_type", "OPERATOR_NOTE"), "Source type", 32, True).upper()
        evidence_class = _clean(payload.get("evidence_class", "USER_PROVIDED"), "Evidence class", 32, True).upper()
        if source_type not in self.SOURCE_TYPES:
            raise ServiceError("Unsupported source type.", 400, "invalid_source_type")
        if evidence_class not in self.EVIDENCE_CLASSES:
            raise ServiceError("Unsupported evidence class.", 400, "invalid_evidence_class")
        title = _clean(payload.get("title"), "Title", MAX_TITLE, True)
        reference = _clean(payload.get("reference"), "Reference", MAX_REFERENCE)
        content = _clean(payload.get("content"), "Content", MAX_CONTENT)
        if not reference and not content:
            raise ServiceError("Provide a reference or a short content snapshot.", 400, "source_content_required")
        snapshot = {"reference": reference, "content": content}
        digest = hashlib.sha256(_json(snapshot).encode("utf-8")).hexdigest()
        source_id = "src_" + uuid.uuid4().hex
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO evidence_sources (id,owner_key,source_type,evidence_class,title,reference,snapshot_json,sha256,review_status,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (source_id, owner, source_type, evidence_class, title, reference, _json(snapshot), digest, "UNREVIEWED", actor, now),
            )
            self._audit(conn, owner, actor, "EVIDENCE_SOURCE_CREATED", "evidence_source", source_id,
                        {"source_type": source_type, "evidence_class": evidence_class, "sha256": digest})
        return {"id": source_id, "source_type": source_type, "evidence_class": evidence_class, "title": title,
                "reference": reference, "sha256": digest, "review_status": "UNREVIEWED", "created_at": now}

    def create_claim(self, owner: str, actor: str, payload: dict[str, Any]) -> dict[str, Any]:
        subject = _clean(payload.get("subject"), "Subject", 180, True)
        predicate = _clean(payload.get("predicate"), "Predicate", 120, True)
        context = _clean(payload.get("context"), "Context", 240)
        unit = _clean(payload.get("unit"), "Unit", 48)
        raw_value = payload.get("value")
        if isinstance(raw_value, bool) or raw_value is None or not isinstance(raw_value, (str, int, float)):
            raise ServiceError("Claim value must be a string or a finite number.", 400, "invalid_claim_value")
        if isinstance(raw_value, float) and not math.isfinite(raw_value):
            raise ServiceError("Numeric claim values must be finite.", 400, "invalid_claim_value")
        value = _clean(raw_value, "Value", 300, True)
        polarity = _clean(payload.get("polarity", "NEUTRAL"), "Polarity", 16, True).upper()
        if polarity not in {"POSITIVE", "NEGATIVE", "NEUTRAL"}:
            raise ServiceError("Polarity must be POSITIVE, NEGATIVE or NEUTRAL.", 400, "invalid_polarity")
        source_ids = payload.get("source_ids")
        if not isinstance(source_ids, list) or not 1 <= len(source_ids) <= MAX_SOURCES_PER_CLAIM:
            raise ServiceError(f"Attach between 1 and {MAX_SOURCES_PER_CLAIM} sources to each claim.", 400, "claim_sources_required")
        source_ids = list(dict.fromkeys(_clean(item, "Source ID", 80, True) for item in source_ids))
        if len(source_ids) != len(payload.get("source_ids")):
            raise ServiceError("Duplicate source IDs are not allowed.", 400, "duplicate_claim_source")
        numeric = _numeric_key(raw_value)
        value_kind = "NUMBER" if numeric is not None else "TEXT"
        value_key = numeric if numeric is not None else _key(value)
        claim_id = "clm_" + uuid.uuid4().hex
        now = utc_now()
        subject_key, predicate_key, unit_key = _key(subject), _key(predicate), _key(unit)
        # An omitted context is not evidence that two records are comparable.
        # Give each context-less claim an isolated comparison key instead.
        context_key = _key(context) if context else "__unspecified__:" + claim_id
        with self.db.transaction(immediate=True) as conn:
            placeholders = ",".join("?" for _ in source_ids)
            sources = conn.execute(
                f"SELECT id FROM evidence_sources WHERE owner_key=? AND id IN ({placeholders})", (owner, *source_ids)
            ).fetchall()
            if len(sources) != len(source_ids):
                raise ServiceError("One or more evidence sources do not exist in this workspace.", 404, "claim_source_not_found")
            conn.execute(
                "INSERT INTO claims (id,owner_key,subject,subject_key,predicate,predicate_key,value_text,value_kind,value_key,unit,unit_key,context,context_key,polarity,review_status,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (claim_id, owner, subject, subject_key, predicate, predicate_key, value, value_kind, value_key,
                 unit, unit_key, context, context_key, polarity, "UNREVIEWED", actor, now),
            )
            conn.executemany(
                "INSERT INTO claim_sources (owner_key,claim_id,source_id,created_at) VALUES (?,?,?,?)",
                [(owner, claim_id, source_id, now) for source_id in source_ids],
            )
            # A conflict is only a comparable disagreement: same subject, predicate,
            # context and unit. Units are never converted implicitly.
            comparable = conn.execute(
                "SELECT id,value_key,polarity FROM claims WHERE owner_key=? AND subject_key=? AND predicate_key=? AND context_key=? AND unit_key=? AND id<>? ORDER BY created_at DESC",
                (owner, subject_key, predicate_key, context_key, unit_key, claim_id),
            ).fetchall()
            for other in comparable:
                conflict_type = None
                if other["polarity"] != polarity and "NEUTRAL" not in {other["polarity"], polarity}:
                    conflict_type = "POLARITY_DISAGREEMENT"
                elif other["value_key"] != value_key:
                    conflict_type = "VALUE_DISAGREEMENT"
                if conflict_type:
                    a, b = sorted((claim_id, other["id"]))
                    conflict_id = "cfl_" + uuid.uuid4().hex
                    conn.execute(
                        "INSERT OR IGNORE INTO claim_conflicts (id,owner_key,claim_a_id,claim_b_id,conflict_type,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                        (conflict_id, owner, a, b, conflict_type, "OPEN", now, now),
                    )
            self._audit(conn, owner, actor, "CLAIM_CREATED", "claim", claim_id,
                        {"source_count": len(source_ids), "value_kind": value_kind})
        result = self.get_claim(owner, claim_id)
        return result

    def get_claim(self, owner: str, claim_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM claims WHERE id=? AND owner_key=?", (claim_id, owner)).fetchone()
            if not row:
                raise ServiceError("Claim was not found.", 404, "claim_not_found")
            sources = conn.execute(
                "SELECT es.id,es.title,es.source_type,es.evidence_class,es.review_status AS source_review_status,es.sha256 "
                "FROM claim_sources cs JOIN evidence_sources es ON es.id=cs.source_id WHERE cs.owner_key=? AND cs.claim_id=?",
                (owner, claim_id),
            ).fetchall()
        return dict(row) | {"sources": [dict(item) for item in sources]}

    @staticmethod
    def _review_reason(value: str, field: str) -> str:
        reason = _clean(value, field, 1_000, True)
        if len(reason) < 8:
            raise ServiceError(f"{field} must contain at least 8 characters.", 400, "review_reason_too_short")
        return reason

    def review_source(self, owner: str, actor: str, source_id: str, status: str, reason: str) -> dict[str, Any]:
        status = _clean(status, "Review status", 24, True).upper()
        reason = self._review_reason(reason, "Review reason")
        if status not in {"HUMAN_REVIEWED", "REJECTED"}:
            raise ServiceError("Invalid source review status.", 400, "invalid_review_status")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT id FROM evidence_sources WHERE id=? AND owner_key=?", (source_id, owner)).fetchone()
            if not row:
                raise ServiceError("Evidence source was not found.", 404, "source_not_found")
            conn.execute("UPDATE evidence_sources SET review_status=?,review_reason=?,reviewed_by=?,reviewed_at=? WHERE id=? AND owner_key=?",
                         (status, reason, actor, now, source_id, owner))
            self._audit(conn, owner, actor, "EVIDENCE_SOURCE_REVIEWED", "evidence_source", source_id, {"status": status})
        return {"id": source_id, "review_status": status, "review_reason": reason, "reviewed_at": now}

    def review_claim(self, owner: str, actor: str, claim_id: str, status: str, reason: str) -> dict[str, Any]:
        status = _clean(status, "Review status", 24, True).upper()
        reason = self._review_reason(reason, "Review reason")
        if status not in {"REVIEWED_SUPPORTED", "REVIEWED_UNSUPPORTED"}:
            raise ServiceError("Invalid claim review status.", 400, "invalid_review_status")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT id FROM claims WHERE id=? AND owner_key=?", (claim_id, owner)).fetchone()
            if not row:
                raise ServiceError("Claim was not found.", 404, "claim_not_found")
            conn.execute("UPDATE claims SET review_status=?,review_reason=?,reviewed_by=?,reviewed_at=? WHERE id=? AND owner_key=?",
                         (status, reason, actor, now, claim_id, owner))
            self._audit(conn, owner, actor, "CLAIM_REVIEWED", "claim", claim_id, {"status": status})
        return {"id": claim_id, "review_status": status, "review_reason": reason, "reviewed_at": now}

    def resolve_conflict(self, owner: str, actor: str, conflict_id: str, action: str, rationale: str) -> dict[str, Any]:
        action = _clean(action, "Conflict action", 24, True).upper()
        rationale = self._review_reason(rationale, "Rationale")
        mapping = {"KEEP_OPEN": "OPEN", "WORKING_A": "WORKING_A", "WORKING_B": "WORKING_B", "INCOMPARABLE": "INCOMPARABLE"}
        if action not in mapping:
            raise ServiceError("Invalid conflict disposition.", 400, "invalid_conflict_action")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT * FROM claim_conflicts WHERE id=? AND owner_key=?", (conflict_id, owner)).fetchone()
            if not row:
                raise ServiceError("Conflict was not found.", 404, "conflict_not_found")
            chosen = row["claim_a_id"] if action == "WORKING_A" else row["claim_b_id"] if action == "WORKING_B" else None
            conn.execute("UPDATE claim_conflicts SET status=?,chosen_claim_id=?,rationale=?,reviewed_by=?,reviewed_at=?,updated_at=? WHERE id=? AND owner_key=?",
                         (mapping[action], chosen, rationale, actor, now, now, conflict_id, owner))
            self._audit(conn, owner, actor, "CLAIM_CONFLICT_DISPOSITION", "claim_conflict", conflict_id,
                        {"status": mapping[action], "chosen_claim_id": chosen})
        with self.db.connection() as conn:
            result = dict(conn.execute("SELECT * FROM claim_conflicts WHERE id=? AND owner_key=?", (conflict_id, owner)).fetchone())
        return result

    def delete_owner_data(self, owner: str) -> int:
        with self.db.transaction(immediate=True) as conn:
            count = conn.execute("SELECT COUNT(*) FROM evidence_sources WHERE owner_key=?", (owner,)).fetchone()[0]
            conn.execute("DELETE FROM claim_conflicts WHERE owner_key=?", (owner,))
            conn.execute("DELETE FROM claims WHERE owner_key=?", (owner,))
            conn.execute("DELETE FROM evidence_sources WHERE owner_key=?", (owner,))
            conn.execute("DELETE FROM audit_events WHERE actor_id=? AND entity_type IN ('evidence_source','claim','claim_conflict')", (owner,))
        return int(count)
