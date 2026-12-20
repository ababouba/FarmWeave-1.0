from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.repositories.database import Database, SCHEMA_VERSION
from app.services.evidence_ledger import EvidenceLedgerService
from app.services.farmweave_service import ServiceError


class EvidenceLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "farmweave.sqlite3")
        self.db.migrate()
        self.service = EvidenceLedgerService(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def source(self, owner="user:alice", title="Soil moisture reading", content="0.22", evidence_class="USER_PROVIDED"):
        return self.service.create_source(owner, owner, {
            "source_type": "OPERATOR_NOTE", "evidence_class": evidence_class,
            "title": title, "content": content,
        })

    def claim(self, owner, source_id, value, unit="fraction", context="Field A / 2026-12-18"):
        return self.service.create_claim(owner, owner, {
            "subject": "Field A", "predicate": "soil moisture", "value": value,
            "unit": unit, "context": context, "source_ids": [source_id],
        })

    def test_schema_migrates_to_current_version_with_ledger_tables(self):
        with self.db.connection() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("evidence_sources", "claims", "claim_sources", "claim_conflicts"):
            self.assertIn(table, names)

    def test_source_hash_and_user_scope_are_persisted(self):
        item = self.source()
        self.assertEqual(len(item["sha256"]), 64)
        listing = self.service.list_all("user:alice")
        self.assertEqual(len(listing["sources"]), 1)
        self.assertEqual(self.service.list_all("user:bob")["sources"], [])

    def test_claim_must_reference_sources_from_same_owner(self):
        source = self.source("user:alice")
        with self.assertRaises(ServiceError) as error:
            self.claim("user:bob", source["id"], 0.22)
        self.assertEqual(error.exception.code, "claim_source_not_found")

    def test_numeric_normalization_avoids_false_conflict(self):
        source_a = self.source(title="first", content="0.22")
        source_b = self.source(title="second", content="0.2200")
        self.claim("user:alice", source_a["id"], 0.22)
        self.claim("user:alice", source_b["id"], "0.2200")
        self.assertEqual(self.service.list_all("user:alice")["conflicts"], [])

    def test_numeric_normalization_preserves_precision_beyond_default_decimal_context(self):
        source_a = self.source(title="high precision A", content="reading A")
        source_b = self.source(title="high precision B", content="reading B")
        self.claim("user:alice", source_a["id"], "0.123456789012345678901234567890123456")
        self.claim("user:alice", source_b["id"], "0.123456789012345678901234567890123457")
        self.assertEqual(len(self.service.list_all("user:alice")["conflicts"]), 1)

    def test_non_finite_float_claims_are_rejected(self):
        source = self.source(title="invalid numeric", content="not finite")
        with self.assertRaises(ServiceError) as error:
            self.claim("user:alice", source["id"], float("inf"))
        self.assertEqual(error.exception.code, "invalid_claim_value")

    def test_same_context_different_value_creates_conflict(self):
        first = self.source(title="first", content="0.22")
        second = self.source(title="second", content="0.31")
        self.claim("user:alice", first["id"], 0.22)
        self.claim("user:alice", second["id"], 0.31)
        conflicts = self.service.list_all("user:alice")["conflicts"]
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["status"], "OPEN")
        self.assertEqual(conflicts[0]["conflict_type"], "VALUE_DISAGREEMENT")

    def test_units_and_contexts_are_not_implicitly_compared(self):
        a = self.source(title="first", content="22")
        b = self.source(title="second", content="0.22")
        self.claim("user:alice", a["id"], 22, unit="percent")
        self.claim("user:alice", b["id"], 0.22, unit="fraction")
        self.assertEqual(self.service.list_all("user:alice")["conflicts"], [])

    def test_working_conflict_disposition_does_not_verify_claim(self):
        a = self.source(title="first", content="0.22")
        b = self.source(title="second", content="0.31")
        claim_a = self.claim("user:alice", a["id"], 0.22)
        self.claim("user:alice", b["id"], 0.31)
        conflict = self.service.list_all("user:alice")["conflicts"][0]
        updated = self.service.resolve_conflict("user:alice", "user:alice", conflict["id"], "WORKING_A", "Use pending remeasurement.")
        self.assertEqual(updated["status"], "WORKING_A")
        refreshed = self.service.get_claim("user:alice", claim_a["id"])
        self.assertEqual(refreshed["review_status"], "UNREVIEWED")

    def test_source_review_is_not_claim_review(self):
        source = self.source()
        claim = self.claim("user:alice", source["id"], 0.22)
        self.service.review_source("user:alice", "user:alice", source["id"], "HUMAN_REVIEWED", "Reviewed the supplied record, not its physical truth.")
        refreshed = self.service.get_claim("user:alice", claim["id"])
        self.assertEqual(refreshed["review_status"], "UNREVIEWED")
        self.assertEqual(refreshed["sources"][0]["source_review_status"], "HUMAN_REVIEWED")

    def test_claim_needs_between_one_and_eight_sources(self):
        with self.assertRaises(ServiceError) as error:
            self.service.create_claim("user:alice", "user:alice", {
                "subject": "Field A", "predicate": "soil moisture", "value": 0.2, "source_ids": [],
            })
        self.assertEqual(error.exception.code, "claim_sources_required")

    def test_owner_cleanup_deletes_sources_claims_conflicts_and_ledger_audit(self):
        base_a = self.source("user:alice", "persistent source 1", "0.15")
        base_b = self.source("user:alice", "persistent source 2", "0.18")
        self.claim("user:alice", base_a["id"], 0.15)
        self.claim("user:alice", base_b["id"], 0.18)
        # Build a separate owner dataset.
        d1 = self.source("demo:session-1", "demo source 1", "0.1")
        d2 = self.source("demo:session-1", "demo source 2", "0.2")
        self.claim("demo:session-1", d1["id"], 0.1)
        self.claim("demo:session-1", d2["id"], 0.2)
        self.assertEqual(len(self.service.list_all("demo:session-1")["conflicts"]), 1)
        self.service.delete_owner_data("demo:session-1")
        remaining = self.service.list_all("demo:session-1")
        self.assertEqual(remaining, {"sources": [], "claims": [], "conflicts": []})
        self.assertEqual(len(self.service.list_all("user:alice")["sources"]), 2)
        with self.db.connection() as conn:
            demo_ledger_audit = conn.execute("SELECT COUNT(*) FROM audit_events WHERE actor_id='demo:session-1' AND entity_type IN ('evidence_source','claim','claim_conflict')").fetchone()[0]
        self.assertEqual(demo_ledger_audit, 0)

    def test_zero_is_a_valid_numeric_claim_value(self):
        source = self.source(title="zero reading", content="0")
        claim = self.claim("user:alice", source["id"], 0)
        self.assertEqual(claim["value_text"], "0")
        self.assertEqual(claim["value_kind"], "NUMBER")

    def test_claims_without_context_are_not_assumed_comparable(self):
        first = self.source(title="first no context", content="0.2")
        second = self.source(title="second no context", content="0.3")
        self.claim("user:alice", first["id"], 0.2, context="")
        self.claim("user:alice", second["id"], 0.3, context="")
        self.assertEqual(self.service.list_all("user:alice")["conflicts"], [])

    def test_human_review_reasons_must_have_substance(self):
        source = self.source()
        claim = self.claim("user:alice", source["id"], 0.22)
        with self.assertRaises(ServiceError) as source_error:
            self.service.review_source("user:alice", "user:alice", source["id"], "HUMAN_REVIEWED", "ok")
        self.assertEqual(source_error.exception.code, "review_reason_too_short")
        with self.assertRaises(ServiceError) as claim_error:
            self.service.review_claim("user:alice", "user:alice", claim["id"], "REVIEWED_SUPPORTED", "yes")
        self.assertEqual(claim_error.exception.code, "review_reason_too_short")

    def test_conflict_rationale_must_have_substance(self):
        first = self.source(title="first conflict", content="0.2")
        second = self.source(title="second conflict", content="0.3")
        self.claim("user:alice", first["id"], 0.2)
        self.claim("user:alice", second["id"], 0.3)
        conflict = self.service.list_all("user:alice")["conflicts"][0]
        with self.assertRaises(ServiceError) as error:
            self.service.resolve_conflict("user:alice", "user:alice", conflict["id"], "KEEP_OPEN", "no")
        self.assertEqual(error.exception.code, "review_reason_too_short")


if __name__ == "__main__":
    unittest.main()
