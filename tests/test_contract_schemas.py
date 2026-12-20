import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ROOT / "contracts"


class ContractSchemaTests(unittest.TestCase):
    def load(self, name):
        return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))

    def test_all_contract_files_are_valid_json_schema_objects(self):
        files = sorted(CONTRACTS.glob("*.schema.json"))
        self.assertGreaterEqual(len(files), 16)
        for path in files:
            with self.subTest(contract=path.name):
                schema = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertTrue(schema["$id"].startswith("https://farmweave.local/contracts/"))
                self.assertEqual(schema["type"], "object")
                self.assertIsInstance(schema["properties"], dict)
                self.assertTrue(set(schema["required"]).issubset(schema["properties"]))

    def test_external_agent_response_contract_is_closed_and_advisory_only(self):
        schema = self.load("external-agent-proposal.schema.json")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), {
            "agent_id", "version", "decision", "reason", "requested_skill", "confidence"
        })
        self.assertEqual(schema["properties"]["decision"]["enum"], ["NO_ACTION", "PROPOSE_INSPECTION"])
        self.assertEqual(schema["properties"]["requested_skill"]["enum"], ["inspect_zone", None])

    def test_model_probe_and_site_control_contracts_do_not_expose_secrets_or_physical_stop_claims(self):
        model = self.load("model-provider-probe.schema.json")
        self.assertFalse(model["additionalProperties"])
        self.assertNotIn("api_key", model["properties"])
        self.assertNotIn("token", model["properties"])
        safety = self.load("site-control-state.schema.json")
        self.assertFalse(safety["additionalProperties"])
        self.assertEqual(safety["properties"]["scope"]["const"], "LOCAL_SOFTWARE_DISPATCH_ONLY")
        self.assertIs(safety["properties"]["physical_estop_available"]["const"], False)


if __name__ == "__main__":
    unittest.main()
