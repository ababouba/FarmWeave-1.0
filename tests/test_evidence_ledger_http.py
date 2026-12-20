from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from app.api.application import FarmWeaveApplication
from app.config import settings


class EvidenceLedgerHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.db_patch = patch.object(settings, "DB_PATH", root / "db.sqlite3")
        self.data_patch = patch.object(settings, "DATA_DIR", root / "data")
        self.db_patch.start(); self.data_patch.start()
        self.app = FarmWeaveApplication(auth_required=False)

    def tearDown(self):
        self.data_patch.stop(); self.db_patch.stop(); self.temp.cleanup()

    def request(self, path, method="GET", body=None):
        parsed = urlsplit(path)
        raw = json.dumps(body or {}).encode() if method in {"POST", "PUT", "PATCH"} else b""
        environ = {
            "REQUEST_METHOD": method, "PATH_INFO": parsed.path, "QUERY_STRING": parsed.query,
            "SERVER_NAME": "127.0.0.1", "SERVER_PORT": "8765", "HTTP_HOST": "127.0.0.1:8765",
            "wsgi.url_scheme": "http", "wsgi.input": io.BytesIO(raw), "CONTENT_LENGTH": str(len(raw)),
        }
        captured = {}
        def start_response(status, headers, exc_info=None):
            captured["status"] = status
        captured["body"] = b"".join(self.app(environ, start_response))
        captured["data"] = json.loads(captured["body"]) if captured["body"] else {}
        return captured

    def test_source_claim_conflict_and_human_disposition_http_flow(self):
        source_a = self.request("/api/evidence-ledger/sources", "POST", {
            "source_type": "OBSERVATION", "evidence_class": "SIMULATED", "title": "Simulated sensor value", "content": "0.20",
        })
        self.assertEqual(source_a["status"], "201 Created")
        source_b = self.request("/api/evidence-ledger/sources", "POST", {
            "source_type": "OPERATOR_NOTE", "evidence_class": "USER_PROVIDED", "title": "Operator recheck", "content": "0.35",
        })
        self.assertEqual(source_b["status"], "201 Created")
        claim_a = self.request("/api/evidence-ledger/claims", "POST", {
            "subject": "Plot A", "predicate": "soil moisture", "value": "0.20", "unit": "fraction", "context": "Plot A / sample 1",
            "source_ids": [source_a["data"]["data"]["id"]],
        })
        self.assertEqual(claim_a["status"], "201 Created")
        self.request("/api/evidence-ledger/claims", "POST", {
            "subject": "Plot A", "predicate": "soil moisture", "value": "0.35", "unit": "fraction", "context": "Plot A / sample 1",
            "source_ids": [source_b["data"]["data"]["id"]],
        })
        listed = self.request("/api/evidence-ledger")
        self.assertEqual(len(listed["data"]["data"]["conflicts"]), 1)
        conflict = listed["data"]["data"]["conflicts"][0]
        changed = self.request(f"/api/evidence-ledger/conflicts/{conflict['id']}/disposition", "POST", {
            "action": "WORKING_A", "rationale": "Use this value only until a calibrated instrument rechecks the plot.",
        })
        self.assertEqual(changed["status"], "200 OK")
        self.assertEqual(changed["data"]["data"]["status"], "WORKING_A")
        final_claim = self.app.evidence_ledger.get_claim("user:local_operator", claim_a["data"]["data"]["id"])
        self.assertEqual(final_claim["review_status"], "UNREVIEWED")

    def test_claim_route_rejects_missing_source(self):
        response = self.request("/api/evidence-ledger/claims", "POST", {
            "subject": "Plot A", "predicate": "soil moisture", "value": 0.2, "source_ids": ["src_missing"],
        })
        self.assertEqual(response["status"], "404 Not Found")
        self.assertEqual(response["data"]["error"]["code"], "claim_source_not_found")


if __name__ == "__main__":
    unittest.main()
