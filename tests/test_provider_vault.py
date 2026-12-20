import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.gateways.model.catalog import provider_config
from app.gateways.model.gateway import ModelGateway
from app.security.provider_vault import ProviderCredentialVault, ProviderVaultError


class ProviderCredentialVaultTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.data_dir = root / "data"
        self.key_path = root / "user-config" / "provider.key"
        self.vault = ProviderCredentialVault(self.data_dir, master_key_path=self.key_path)

    def tearDown(self):
        self.temp.cleanup()

    def test_secret_round_trip_is_encrypted_and_metadata_is_redacted(self):
        secret = "sk-live-DO-NOT-LEAK-1234567890"
        self.vault.set("openai", api_key=secret)
        raw = self.vault.path.read_bytes()
        self.assertNotIn(secret.encode(), raw)
        self.assertEqual(self.vault.get("openai")["api_key"], secret)
        metadata = self.vault.metadata()["openai"]
        self.assertTrue(metadata["has_local_api_key"])
        self.assertNotIn(secret, json.dumps(metadata))

    def test_provider_config_uses_vault_override_without_returning_it_in_public_catalog(self):
        secret = "sk-secret-provider-key-should-not-be-public"
        self.vault.set("openai", api_key=secret, base_url="https://api.openai.com/v1")
        override = self.vault.get("openai")
        config = provider_config("openai", credential_override=override)
        self.assertEqual(config["api_key"], secret)
        self.assertTrue(config["configured"])
        self.assertEqual(config["credential_source"], "LOCAL_VAULT")

    def test_key_rotation_preserves_existing_endpoint_override(self):
        self.vault.set("custom", api_key="first-secret", base_url="https://models.example.test/v1")
        self.vault.set("custom", api_key="second-secret")
        record = self.vault.get("custom")
        self.assertEqual(record["api_key"], "second-secret")
        self.assertEqual(record["base_url"], "https://models.example.test/v1")

    def test_remove_deletes_local_override(self):
        self.vault.set("deepseek", api_key="secret")
        result = self.vault.remove("deepseek")
        self.assertTrue(result["removed"])
        self.assertEqual(self.vault.get("deepseek"), {})

    def test_tampered_vault_is_rejected(self):
        self.vault.set("openai", api_key="secret")
        raw = bytearray(self.vault.path.read_bytes())
        raw[-1] ^= 0x01
        self.vault.path.write_bytes(raw)
        with self.assertRaises(ProviderVaultError):
            self.vault.get("openai")

    def test_gateway_discovery_uses_credentials_saved_in_vault_without_restart(self):
        from unittest.mock import patch
        gateway = ModelGateway(credential_vault=self.vault)
        self.vault.set("openai", api_key="vault-token", base_url="https://api.openai.com/v1")
        with patch("app.gateways.model.gateway.discover_provider_models", return_value={"provider": "openai", "models": [{"id": "gpt-test"}]}) as discover:
            result = gateway.discover_models("openai")
        self.assertEqual(result["models"][0]["id"], "gpt-test")
        passed_config = discover.call_args.args[1]
        self.assertEqual(passed_config["api_key"], "vault-token")
        self.assertTrue(passed_config["configured"])
        # A new gateway instance simulates a server restart and unlocks the same vault.
        restarted = ModelGateway(credential_vault=ProviderCredentialVault(self.data_dir, master_key_path=self.key_path))
        self.assertEqual(restarted._provider_config("openai")["api_key"], "vault-token")

    def test_gateway_credential_save_rejects_unsafe_urls_and_unknown_provider(self):
        gateway = ModelGateway(credential_vault=self.vault)
        with self.assertRaises(Exception):
            gateway.save_provider_credentials("openai", "secret", "http://remote.example.test/v1")
        with self.assertRaises(Exception):
            gateway.save_provider_credentials("not-a-provider", "secret", "")

    def test_gateway_save_normalizes_full_openrouter_chat_endpoint_before_persisting(self):
        gateway = ModelGateway(credential_vault=self.vault)
        gateway.save_provider_credentials(
            "openrouter", "or-test-key", "https://openrouter.ai/api/v1/chat/completions"
        )
        record = self.vault.get("openrouter")
        self.assertEqual(record["base_url"], "https://openrouter.ai/api/v1")
        with patch("app.gateways.model.gateway.discover_provider_models", return_value={
            "provider": "openrouter", "models": [{"id": "nvidia/test-free"}]
        }) as discover:
            gateway.discover_models("openrouter")
        self.assertEqual(discover.call_args.args[1]["base_url"], "https://openrouter.ai/api/v1")

    def test_gateway_save_requires_key_except_for_local_ollama(self):
        gateway = ModelGateway(credential_vault=self.vault)
        with self.assertRaises(Exception):
            gateway.save_provider_credentials("deepseek", "", "")
        result = gateway.save_provider_credentials("ollama", "", "http://127.0.0.1:11434")
        self.assertEqual(result["provider_id"], "ollama")
        self.assertTrue(self.vault.get("ollama")["base_url"].startswith("http://127.0.0.1"))


if __name__ == "__main__":
    unittest.main()
