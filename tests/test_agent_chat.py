from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.repositories.database import Database, SCHEMA_VERSION
from app.services.agent_chat import AgentChatService, MAX_IMAGE_BYTES
from app.services.farmweave_service import ServiceError
from app.gateways.model.providers import ProviderUnavailable


PNG = b"\x89PNG\r\n\x1a\n" + b"farmweave-test-image"
WEBM = b"\x1a\x45\xdf\xa3" + b"farmweave-test-audio"


class FakeGateway:
    provider_id = "fake-provider"

    def __init__(self, fail=False):
        self.fail = fail
        self.chat_calls = []
        self.transcription_calls = []

    def chat(self, messages, images=None):
        self.chat_calls.append((messages, images or []))
        if self.fail:
            raise ProviderUnavailable("provider not reachable")
        return SimpleNamespace(text="Advisory test response.", provider="fake-provider", model="fake-model")

    def transcribe_audio(self, audio, filename, mime_type):
        self.transcription_calls.append((audio, filename, mime_type))
        return SimpleNamespace(text="The operator says inspect Field B.", provider="fake-provider", model="fake-transcriber")


class AgentChatServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = Database(self.root / "farmweave.sqlite3")
        self.db.migrate()
        self.gateway = FakeGateway()
        self.service = AgentChatService(self.db, self.root / "data", self.gateway)

    def tearDown(self):
        self.temp.cleanup()

    def test_schema_is_version_twelve_and_chat_tables_are_migrated(self):
        with self.db.connection() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            for table in ("agent_chat_conversations", "agent_chat_messages", "agent_chat_attachments"):
                self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())

    def test_profiles_and_persistent_conversation(self):
        profiles = self.service.profiles()
        self.assertIn("sensor_analyst", {item["key"] for item in profiles})
        conversation = self.service.create_conversation("user:17", "sensor_analyst")
        updated = self.service.send_message("user:17", "OPERATOR", conversation["id"], "Review this sensor reading.")
        self.assertEqual(updated["agent_key"], "sensor_analyst")
        self.assertEqual([item["role"] for item in updated["messages"]], ["user", "assistant"])
        self.assertEqual(updated["messages"][-1]["content"], "Advisory test response.")
        reopened = AgentChatService(self.db, self.root / "data", self.gateway).get_conversation("user:17", conversation["id"])
        self.assertEqual(reopened["messages"], updated["messages"])


    def test_openrouter_reasoning_details_are_kept_private_and_reused_for_follow_up(self):
        details = [{"type": "reasoning.text", "text": "opaque continuation payload"}]

        class OpenRouterGateway(FakeGateway):
            def chat(self, messages, images=None):
                self.chat_calls.append((messages, images or []))
                return SimpleNamespace(
                    text=f"OpenRouter response {len(self.chat_calls)}",
                    provider="openrouter",
                    model="nvidia/nemotron-3-ultra-550b-a55b:free",
                    reasoning_details=details,
                )

        gateway = OpenRouterGateway()
        service = AgentChatService(self.db, self.root / "data", gateway)
        conversation = service.create_conversation("user:openrouter")
        first = service.send_message("user:openrouter", "OPERATOR", conversation["id"], "First question")
        first_assistant = first["messages"][-1]
        self.assertNotIn("_provider_reasoning_details", first_assistant["metadata"])
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT metadata_json FROM agent_chat_messages WHERE conversation_id=? AND role='assistant'",
                (conversation["id"],),
            ).fetchone()
        import json
        stored = json.loads(row["metadata_json"])
        self.assertEqual(stored["_provider_reasoning_details"], details)

        second = service.send_message("user:openrouter", "OPERATOR", conversation["id"], "Follow-up question")
        prior_assistant = next(item for item in gateway.chat_calls[-1][0] if item["role"] == "assistant")
        self.assertEqual(prior_assistant["reasoning_details"], details)
        self.assertNotIn("_provider_reasoning_details", second["messages"][-1]["metadata"])

    def test_conversation_and_attachment_records_are_owner_scoped(self):
        conversation = self.service.create_conversation("user:alice")
        with self.assertRaises(ServiceError) as exc:
            self.service.get_conversation("user:bob", conversation["id"])
        self.assertEqual(exc.exception.code, "conversation_not_found")
        attachment = self.service.save_attachment("user:alice", conversation["id"], "../../plot.png", "image/png", PNG)
        self.assertEqual(attachment["original_name"], "plot.png")
        with self.assertRaises(ServiceError) as exc:
            self.service.attachment_content("user:bob", attachment["id"])
        self.assertEqual(exc.exception.code, "attachment_not_found")

    def test_unknown_media_bytes_are_rejected_even_with_image_mime(self):
        conversation = self.service.create_conversation("user:1")
        with self.assertRaises(ServiceError) as exc:
            self.service.save_attachment("user:1", conversation["id"], "fake.png", "image/png", b"not actually a png")
        self.assertEqual(exc.exception.code, "unsupported_attachment_type")

    def test_image_is_only_forwarded_when_message_is_sent_and_integrity_is_checked(self):
        conversation = self.service.create_conversation("user:1", "crop_advisor")
        attachment = self.service.save_attachment("user:1", conversation["id"], "crop.png", "image/png", PNG)
        self.assertEqual(self.gateway.chat_calls, [])
        content, mime, filename = self.service.attachment_content("user:1", attachment["id"])
        self.assertEqual((content, mime, filename), (PNG, "image/png", "crop.png"))
        result = self.service.send_message("user:1", "OPERATOR", conversation["id"], "Please inspect the visible crop symptoms.", [attachment["id"]])
        self.assertEqual(len(self.gateway.chat_calls), 1)
        image_payload = self.gateway.chat_calls[0][1]
        self.assertEqual(len(image_payload), 1)
        self.assertEqual(base64.b64decode(image_payload[0]["data"]), PNG)
        self.assertEqual(result["messages"][0]["attachments"][0]["media_kind"], "IMAGE")

    def test_modified_attachment_fails_integrity_check(self):
        conversation = self.service.create_conversation("user:1")
        attachment = self.service.save_attachment("user:1", conversation["id"], "field.png", "image/png", PNG)
        stored = next((self.service.attachment_dir).glob(attachment["id"] + "*"))
        stored.write_bytes(PNG + b"modified")
        with self.assertRaises(ServiceError) as exc:
            self.service.attachment_content("user:1", attachment["id"])
        self.assertEqual(exc.exception.code, "attachment_integrity_failed")

    def test_total_image_payload_limit_is_enforced_before_provider_call(self):
        conversation = self.service.create_conversation("user:1")
        large = b"\x89PNG\r\n\x1a\n" + b"x" * (MAX_IMAGE_BYTES - 8)
        first = self.service.save_attachment("user:1", conversation["id"], "one.png", "image/png", large)
        second = self.service.save_attachment("user:1", conversation["id"], "two.png", "image/png", large)
        with self.assertRaises(ServiceError) as exc:
            self.service.send_message("user:1", "OPERATOR", conversation["id"], "Compare these pictures.", [first["id"], second["id"]])
        self.assertEqual(exc.exception.code, "image_payload_too_large")
        self.assertEqual(self.gateway.chat_calls, [])
        self.assertEqual(self.service.get_conversation("user:1", conversation["id"])["messages"], [])

    def test_explicit_audio_transcription_is_saved_and_added_to_next_message(self):
        conversation = self.service.create_conversation("user:1", "field_coordinator")
        attachment = self.service.save_attachment("user:1", conversation["id"], "voice.webm", "audio/webm", WEBM)
        transcript = self.service.transcribe_attachment("user:1", attachment["id"])
        self.assertFalse(transcript["cached"])
        self.assertEqual(transcript["text"], "The operator says inspect Field B.")
        cached = self.service.transcribe_attachment("user:1", attachment["id"])
        self.assertTrue(cached["cached"])
        result = self.service.send_message("user:1", "OPERATOR", conversation["id"], "Please consider my voice note.", [attachment["id"]])
        self.assertIn("The operator says inspect Field B.", result["messages"][0]["content"])
        self.assertEqual(len(self.gateway.transcription_calls), 1)
        self.assertTrue(result["messages"][0]["attachments"][0]["transcribed"])

    def test_untranscribed_audio_is_never_assumed_to_contain_known_speech(self):
        conversation = self.service.create_conversation("user:1")
        attachment = self.service.save_attachment("user:1", conversation["id"], "voice.webm", "audio/webm", WEBM)
        result = self.service.send_message("user:1", "OPERATOR", conversation["id"], "", [attachment["id"]])
        self.assertIn("not transcribed", result["messages"][0]["content"])
        self.assertIn("Do not infer their speech content", result["messages"][0]["content"])

    def test_demo_chat_never_calls_configured_external_gateway(self):
        conversation = self.service.create_conversation("demo:unique-session")
        result = self.service.send_message("demo:unique-session", "DEMO", conversation["id"], "What should I verify on the sensor?")
        self.assertEqual(self.gateway.chat_calls, [])
        self.assertEqual(result["messages"][-1]["provider"], "mock")

    def test_demo_audio_transcription_is_blocked(self):
        conversation = self.service.create_conversation("demo:unique-session")
        attachment = self.service.save_attachment("demo:unique-session", conversation["id"], "voice.webm", "audio/webm", WEBM)
        with self.assertRaises(ServiceError) as exc:
            self.service.transcribe_attachment("demo:unique-session", attachment["id"], allow_external=False)
        self.assertEqual(exc.exception.code, "demo_external_transcription_blocked")
        self.assertEqual(self.gateway.transcription_calls, [])

    def test_provider_failure_is_recorded_without_claiming_execution(self):
        self.service.model_gateway = FakeGateway(fail=True)
        conversation = self.service.create_conversation("user:1")
        result = self.service.send_message("user:1", "OPERATOR", conversation["id"], "Explain this issue.")
        assistant = result["messages"][-1]
        self.assertEqual(assistant["status"], "PROVIDER_UNAVAILABLE")
        self.assertIn("No mission was approved", assistant["content"])

    def test_expired_unsent_uploads_are_purged_from_database_and_disk(self):
        conversation = self.service.create_conversation("user:1")
        attachment = self.service.save_attachment("user:1", conversation["id"], "old.png", "image/png", PNG)
        stored = next(self.service.attachment_dir.glob(attachment["id"] + "*"))
        with self.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE agent_chat_attachments SET created_at='2020-01-01T00:00:00Z' WHERE id=?", (attachment["id"],))
        self.assertEqual(self.service.purge_expired_pending(hours=24), 1)
        self.assertFalse(stored.exists())
        with self.assertRaises(ServiceError):
            self.service.attachment_content("user:1", attachment["id"])

    def test_delete_owner_data_removes_conversations_and_uploaded_bytes(self):
        conversation = self.service.create_conversation("demo:one-off")
        attachment = self.service.save_attachment("demo:one-off", conversation["id"], "image.png", "image/png", PNG)
        stored = next(self.service.attachment_dir.glob(attachment["id"] + "*"))
        self.assertEqual(self.service.delete_owner_data("demo:one-off"), 1)
        self.assertFalse(stored.exists())
        self.assertEqual(self.service.list_conversations("demo:one-off"), [])
        with self.assertRaises(ServiceError):
            self.service.get_conversation("demo:one-off", conversation["id"])

    def test_delete_conversation_cleans_its_attachment_bytes_and_leaves_other_users_data(self):
        first = self.service.create_conversation("user:first")
        second = self.service.create_conversation("user:second")
        attachment = self.service.save_attachment("user:first", first["id"], "field.png", "image/png", PNG)
        stored = next(self.service.attachment_dir.glob(attachment["id"] + "*"))
        result = self.service.delete_conversation("user:first", first["id"])
        self.assertTrue(result["deleted"])
        self.assertFalse(stored.exists())
        self.assertEqual(len(self.service.list_conversations("user:second")), 1)
        with self.assertRaises(ServiceError):
            self.service.get_conversation("user:first", first["id"])

    def test_sent_attachment_cannot_be_discarded_as_pending(self):
        conversation = self.service.create_conversation("user:1")
        attachment = self.service.save_attachment("user:1", conversation["id"], "field.png", "image/png", PNG)
        self.service.send_message("user:1", "OPERATOR", conversation["id"], "Review this.", [attachment["id"]])
        with self.assertRaises(ServiceError) as exc:
            self.service.discard_attachment("user:1", attachment["id"])
        self.assertEqual(exc.exception.code, "attachment_already_sent")


if __name__ == "__main__":
    unittest.main()
