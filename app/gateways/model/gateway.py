"""Multi-provider model gateway with server-side credentials, routing and usage ledger."""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.gateways.model.catalog import PROVIDER_SPECS, get_spec, normalize_provider_base_url, provider_config, public_catalog
from app.gateways.model.probe import discover_provider_models, probe_provider, validate_provider_base_url
from app.security.provider_vault import ProviderCredentialVault, ProviderVaultError
from app.gateways.model.providers import (
    AnthropicProvider,
    GeminiProvider,
    MockProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIResponsesProvider,
    ProviderResult,
    ProviderUnavailable,
)

SCOPES = {"default", "chat", "agents", "transcription"}
AGENT_ROUTE_ROLES = {
    "evidence_analyst": "Evidence & Provenance Analyst",
    "crop_specialist": "Crop & Plant Specialist",
    "irrigation_specialist": "Soil & Irrigation Specialist",
    "robotics_specialist": "Robotics & Capability Specialist",
    "maintenance_specialist": "Maintenance & Reliability Specialist",
    "operations_planner": "Field Operations Planner",
    "data_analyst": "Telemetry & Data Analyst",
    "safety_reviewer": "Safety & Operational Risk Reviewer",
    "independent_critic": "Independent Evidence & Logic Critic",
    "team_coordinator": "Team Coordinator & Synthesizer",
    "planner": "Dynamic Team Planner",
    "dynamic_replanner": "Dynamic Re-planner",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class ModelGateway:
    """Routes tasks to independently configured providers without exposing secrets.

    Route preferences and aggregate request metadata are stored in SQLite. API keys
    and optional endpoint overrides are stored in a separate encrypted local vault
    (Windows DPAPI or AES-GCM on supported non-Windows systems), never in SQLite.
    """

    def __init__(self, db: Any | None = None, credential_vault: ProviderCredentialVault | None = None):
        self.db = db
        self.timeout = settings.MODEL_TIMEOUT_SECONDS
        self.credential_vault = credential_vault or ProviderCredentialVault(settings.DATA_DIR)

    def _credential_override(self, provider_id: str) -> dict[str, str]:
        try:
            return self.credential_vault.get(provider_id)
        except ProviderVaultError as exc:
            raise ProviderUnavailable(str(exc)) from exc

    def _provider_config(self, provider_id: str, model_override: str | None = None) -> dict[str, Any]:
        return provider_config(
            provider_id,
            model_override=model_override,
            credential_override=self._credential_override(provider_id),
        )

    def _invalidate_inference_activation_for_provider(self, provider_id: str) -> None:
        """Invalidate prior proof when the active provider credentials change."""
        if self.db is None:
            return
        record = self._inference_activation_record()
        if not record or str(record.get("provider_id", "")).lower() != str(provider_id).lower():
            return
        with self.db.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM model_runtime_settings WHERE setting_key='chat_inference_activation'")

    def save_provider_credentials(self, provider_id: str, api_key: str = "", base_url: str = "") -> dict[str, Any]:
        provider_id = str(provider_id or "").strip().lower()
        try:
            spec = get_spec(provider_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        if not spec.api_key_attr and provider_id not in {"ollama", "custom"}:
            raise ProviderUnavailable("This provider does not accept credentials through the local vault.")
        api_key = str(api_key or "").strip()
        base_url = normalize_provider_base_url(provider_id, str(base_url or "").strip())
        if len(api_key) > 8192:
            raise ProviderUnavailable("API keys must be 8192 characters or fewer.")
        if api_key and any(ord(char) < 32 for char in api_key):
            raise ProviderUnavailable("API key contains unsupported control characters.")
        if provider_id != "ollama" and not api_key:
            raise ProviderUnavailable("Enter the provider API key before saving.")
        if provider_id == "custom" and not base_url:
            raise ProviderUnavailable("A custom OpenAI-compatible endpoint URL is required.")
        if base_url:
            validate_provider_base_url(base_url, allow_loopback_http=provider_id in {"ollama", "custom"})
            if len(base_url) > 512:
                raise ProviderUnavailable("Provider base URL must be 512 characters or fewer.")
        try:
            result = self.credential_vault.set(provider_id, api_key=api_key, base_url=base_url)
        except ProviderVaultError as exc:
            raise ProviderUnavailable(str(exc)) from exc
        # A newly saved/rotated key or endpoint means the previous live test no
        # longer proves this credential configuration. Require a fresh inference.
        self._invalidate_inference_activation_for_provider(provider_id)
        return result

    def remove_provider_credentials(self, provider_id: str) -> dict[str, Any]:
        try:
            get_spec(provider_id)
            result = self.credential_vault.remove(provider_id)
            self._invalidate_inference_activation_for_provider(provider_id)
            return result
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        except ProviderVaultError as exc:
            raise ProviderUnavailable(str(exc)) from exc

    def route_for(self, scope: str = "default") -> dict[str, str]:
        if scope not in SCOPES:
            raise ProviderUnavailable("Unknown model route scope.")
        row = None
        if self.db is not None:
            try:
                with self.db.connection() as conn:
                    row = conn.execute(
                        "SELECT provider_id,model_id FROM model_gateway_routes WHERE scope=?", (scope,)
                    ).fetchone()
                    if row is None and scope == "transcription":
                        row = conn.execute(
                            "SELECT provider_id,model_id FROM model_gateway_routes WHERE scope='chat'"
                        ).fetchone()
                    if row is None and scope != "default":
                        row = conn.execute(
                            "SELECT provider_id,model_id FROM model_gateway_routes WHERE scope='default'"
                        ).fetchone()
            except Exception:
                # During first migration/startup, env configuration remains the safe fallback.
                row = None
        if row is not None:
            return {"scope": scope, "provider_id": str(row["provider_id"]), "model_id": str(row["model_id"])}
        provider_id = str(settings.MODEL_PROVIDER or "mock").strip().lower()
        try:
            config = self._provider_config(provider_id)
        except ValueError:
            provider_id, config = "mock", self._provider_config("mock")
        return {"scope": scope, "provider_id": provider_id, "model_id": config["model"]}

    def _provider(self, provider_id: str, model_id: str | None = None):
        try:
            config = self._provider_config(provider_id, model_override=model_id)
            spec = get_spec(provider_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        if provider_id == "mock":
            return MockProvider()
        if not config["configured"]:
            raise ProviderUnavailable(f"{spec.display_name} is not configured. Add its credential in Model Gateway or the server environment.")
        base_url = validate_provider_base_url(config["base_url"], allow_loopback_http=provider_id in {"ollama", "custom"})
        if provider_id == "ollama":
            return OllamaProvider(base_url, config["model"], self.timeout)
        if provider_id == "anthropic":
            return AnthropicProvider(
                base_url, config["api_key"], config["model"], self.timeout,
                getattr(settings, "ANTHROPIC_VERSION", "2023-06-01"),
            )
        if provider_id == "gemini":
            return GeminiProvider(base_url, config["api_key"], config["model"], self.timeout)
        transcription_model = ""
        supports_transcription = spec.supports_transcription
        if provider_id == "openai":
            transcription_model = settings.OPENAI_TRANSCRIPTION_MODEL
            if settings.OPENAI_API_MODE == "responses":
                return OpenAIResponsesProvider(
                    base_url, config["api_key"], config["model"], self.timeout, transcription_model,
                    provider_id="openai", display_name="OpenAI Responses API", supports_transcription=True,
                )
        elif provider_id == "qwen":
            if settings.QWEN_API_MODE == "responses":
                return OpenAIResponsesProvider(
                    base_url, config["api_key"], config["model"], self.timeout,
                    provider_id="qwen", display_name="Qwen Responses-compatible API", supports_transcription=False,
                )
        elif provider_id == "groq":
            transcription_model = settings.GROQ_TRANSCRIPTION_MODEL
            if settings.GROQ_API_MODE == "responses":
                return OpenAIResponsesProvider(
                    base_url, config["api_key"], config["model"], self.timeout, transcription_model,
                    provider_id="groq", display_name="Groq Responses API (Beta)", supports_transcription=True,
                )
        elif provider_id == "huggingface":
            transcription_model = settings.HF_INFERENCE_TRANSCRIPTION_MODEL
        return OpenAICompatibleProvider(
            base_url, config["api_key"], config["model"], self.timeout,
            transcription_model=transcription_model,
            provider_id=provider_id,
            display_name=spec.display_name,
            supports_transcription=supports_transcription,
        )

    def _selection(self, scope: str) -> tuple[str, str]:
        route = self.route_for(scope)
        return route["provider_id"], route["model_id"]

    def agent_route_for(self, role_key: str) -> dict[str, Any]:
        role_key = str(role_key or "").strip().lower()
        if role_key not in AGENT_ROUTE_ROLES:
            raise ProviderUnavailable("Unknown agent role for model routing.")
        row = None
        if self.db is not None:
            try:
                with self.db.connection() as conn:
                    row = conn.execute(
                        "SELECT provider_id,model_id,updated_by,updated_at FROM agent_model_routes WHERE role_key=?",
                        (role_key,),
                    ).fetchone()
            except Exception:
                row = None
        if row is not None:
            provider_id, model_id = str(row["provider_id"]), str(row["model_id"])
            inherited = False
        else:
            fallback = self.route_for("agents")
            provider_id, model_id = fallback["provider_id"], fallback["model_id"]
            inherited = True
        try:
            config = self._provider_config(provider_id, model_override=model_id)
        except (ValueError, ProviderUnavailable):
            config = {"configured": False}
        return {
            "role_key": role_key,
            "role_name": AGENT_ROUTE_ROLES[role_key],
            "provider_id": provider_id,
            "model_id": model_id,
            "inherited_from_agents_route": inherited,
            "configured": bool(config.get("configured")),
            "updated_by": str(row["updated_by"]) if row is not None else None,
            "updated_at": str(row["updated_at"]) if row is not None else None,
        }

    def agent_routes(self) -> dict[str, Any]:
        routes = [self.agent_route_for(key) for key in AGENT_ROUTE_ROLES]
        return {
            "routes": routes,
            "fallback_route": self.route_for("agents"),
            "note": "Each role may override the shared Agents route. Unconfigured overrides are rejected; no automatic provider fallback occurs during a run.",
        }

    def select_agent_route(self, role_key: str, provider_id: str, model_id: str, actor_id: str) -> dict[str, Any]:
        if self.db is None:
            raise ProviderUnavailable("Persistent agent model routing requires the application database.")
        role_key = str(role_key or "").strip().lower()
        provider_id = str(provider_id or "").strip().lower()
        model_id = str(model_id or "").strip()
        if role_key not in AGENT_ROUTE_ROLES:
            raise ProviderUnavailable("Unknown agent role for model routing.")
        try:
            spec = get_spec(provider_id)
            config = self._provider_config(provider_id, model_override=model_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        if not config.get("configured"):
            raise ProviderUnavailable(f"{spec.display_name} is not configured. Add its server-side credential first.")
        if not self._valid_model_id(model_id):
            raise ProviderUnavailable("A valid model ID is required for this agent route.")
        if provider_id == "mock" and model_id != "farmweave-deterministic-mock":
            raise ProviderUnavailable("The local Mock provider has one fixed model ID.")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO agent_model_routes(role_key,provider_id,model_id,updated_by,updated_at)
                   VALUES(?,?,?,?,?) ON CONFLICT(role_key) DO UPDATE SET
                   provider_id=excluded.provider_id,model_id=excluded.model_id,
                   updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                (role_key, provider_id, model_id, str(actor_id)[:120], now),
            )
            conn.execute(
                "INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
                ("aud_" + uuid.uuid4().hex, str(actor_id)[:120], "AGENT_MODEL_ROUTE_UPDATED", "agent_model_route", role_key,
                 __import__("json").dumps({"provider": provider_id, "model": model_id}, separators=(",", ":")), now),
            )
        return self.agent_route_for(role_key)

    def clear_agent_route(self, role_key: str, actor_id: str) -> dict[str, Any]:
        if self.db is None:
            raise ProviderUnavailable("Persistent agent model routing requires the application database.")
        role_key = str(role_key or "").strip().lower()
        if role_key not in AGENT_ROUTE_ROLES:
            raise ProviderUnavailable("Unknown agent role for model routing.")
        with self.db.transaction(immediate=True) as conn:
            cur = conn.execute("DELETE FROM agent_model_routes WHERE role_key=?", (role_key,))
            conn.execute(
                "INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
                ("aud_" + uuid.uuid4().hex, str(actor_id)[:120], "AGENT_MODEL_ROUTE_RESET", "agent_model_route", role_key,
                 "{}", utc_now()),
            )
        return self.agent_route_for(role_key)

    @staticmethod
    def _valid_model_id(model_id: str) -> bool:
        return bool(model_id and len(model_id) <= 240 and re.fullmatch(r"[A-Za-z0-9._:/+@-]+", model_id))

    def select_route(self, scope: str, provider_id: str, model_id: str, actor_id: str) -> dict[str, Any]:
        if self.db is None:
            raise ProviderUnavailable("Persistent provider routing requires the application database.")
        if scope not in SCOPES:
            raise ProviderUnavailable("Route scope must be default, chat, agents or transcription.")
        provider_id = str(provider_id or "").strip().lower()
        model_id = str(model_id or "").strip()
        try:
            spec = get_spec(provider_id)
            config = self._provider_config(provider_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        if not config["configured"]:
            raise ProviderUnavailable(f"{spec.display_name} is not configured. Add its server-side API key first.")
        if not self._valid_model_id(model_id):
            raise ProviderUnavailable("Model ID is required and may contain only letters, numbers, dot, underscore, colon, slash, plus, at-sign and hyphen.")
        if provider_id == "mock" and model_id != "farmweave-deterministic-mock":
            raise ProviderUnavailable("The local Mock provider has one fixed model ID.")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT INTO model_gateway_routes(scope,provider_id,model_id,updated_by,updated_at)
                   VALUES(?,?,?,?,?) ON CONFLICT(scope) DO UPDATE SET
                   provider_id=excluded.provider_id,model_id=excluded.model_id,
                   updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                (scope, provider_id, model_id, str(actor_id)[:120], now),
            )
            conn.execute(
                "INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
                ("aud_" + uuid.uuid4().hex, str(actor_id)[:120], "MODEL_ROUTE_UPDATED", "model_route", scope,
                 json.dumps({"provider": provider_id, "model": model_id}, separators=(",", ":")), now),
            )
            if scope in {"default", "chat"}:
                # A manual route edit is a selection, not proof of live inference.
                conn.execute("DELETE FROM model_runtime_settings WHERE setting_key='chat_inference_activation'")
        return self.route_for(scope)

    def catalog_status(self) -> dict[str, Any]:
        routes = {scope: self.route_for(scope) for scope in sorted(SCOPES)}
        try:
            metadata = self.credential_vault.metadata()
            overrides = {spec.provider_id: self.credential_vault.get(spec.provider_id) for spec in PROVIDER_SPECS}
        except ProviderVaultError as exc:
            raise ProviderUnavailable(str(exc)) from exc
        return public_catalog(routes, credential_metadata=metadata, credential_overrides=overrides)

    def discover_models(self, provider_id: str) -> dict[str, Any]:
        try:
            config = self._provider_config(provider_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        return discover_provider_models(provider_id, config, self.timeout)

    def probe(self, scope: str = "default", provider_id: str | None = None) -> dict[str, Any]:
        if provider_id is None:
            provider_id, model_id = self._selection(scope)
        else:
            provider_id = str(provider_id).strip().lower()
            try:
                model_id = self._provider_config(provider_id)["model"]
            except ValueError as exc:
                raise ProviderUnavailable("Unknown model provider.") from exc
        config = self._provider_config(provider_id, model_override=model_id)
        return probe_provider(provider_id, config, self.timeout)

    def test_generation(self, scope: str, provider_id: str, model_id: str) -> dict[str, Any]:
        """Send one synthetic, minimal prompt to verify actual model inference.

        Unlike metadata discovery/probing this can incur upstream charges. No farm,
        user, mission, sensor or attachment data is included in the request.
        """
        if scope not in SCOPES:
            raise ProviderUnavailable("Unknown model route scope.")
        provider_id = str(provider_id or "").strip().lower()
        model_id = str(model_id or "").strip()
        try:
            spec = get_spec(provider_id)
            config = self._provider_config(provider_id)
        except ValueError as exc:
            raise ProviderUnavailable("Unknown model provider.") from exc
        if not config["configured"]:
            raise ProviderUnavailable(f"{spec.display_name} is not configured. Add its credential in Model Gateway or the server environment.")
        if not self._valid_model_id(model_id):
            raise ProviderUnavailable("Enter a valid model ID before running a generation test.")
        provider = self._provider(provider_id, model_id)
        messages = [
            {"role": "system", "content": "You are checking a model API connection. Reply with a short confirmation only. Do not use tools."},
            {"role": "user", "content": "Reply with exactly: FARMW_MODEL_TEST_OK"},
        ]
        started = time.monotonic()
        try:
            result = provider.chat(messages, images=[])
            if not str(getattr(result, "text", "") or "").strip():
                raise ProviderUnavailable("The provider accepted the request but returned no assistant text. The route was not activated.")
        except ProviderUnavailable as exc:
            self._record_call(scope, "generation_test", provider_id, model_id, "FAILED", started, error=exc)
            raise
        except Exception as exc:
            wrapped = ProviderUnavailable(f"{spec.display_name} generation test failed: {type(exc).__name__}.")
            self._record_call(scope, "generation_test", provider_id, model_id, "FAILED", started, error=wrapped)
            raise wrapped from exc
        self._record_call(scope, "generation_test", provider_id, model_id, "SUCCEEDED", started, result=result)
        return {
            "ok": True,
            "provider_id": provider_id,
            "provider_name": spec.display_name,
            "model_id": model_id,
            "text": str(result.text or "")[:600],
            "usage": result.usage if isinstance(result.usage, dict) else {},
            "latency_ms": max(0, int((time.monotonic() - started) * 1000)),
            "note": "One synthetic inference request completed. Provider billing may apply; no farm or mission data was sent.",
        }

    def agent_models_enabled(self) -> bool:
        """Return the persisted operator choice, falling back to the .env default.

        The database override lets a Supervisor explicitly enable/disable model-backed
        multi-agent runs from the UI without editing .env. An unset row preserves the
        conservative environment default.
        """
        if self.db is not None:
            try:
                with self.db.connection() as conn:
                    row = conn.execute(
                        "SELECT setting_value FROM model_runtime_settings WHERE setting_key='agent_models_enabled'"
                    ).fetchone()
                if row is not None:
                    return str(row["setting_value"]).strip().lower() in {"1", "true", "yes", "on"}
            except Exception:
                # A startup/migration race must never accidentally enable model calls.
                return False
        return bool(settings.AGENT_LLM_ENABLED)

    def _inference_activation_record(self) -> dict[str, Any] | None:
        if self.db is None:
            return None
        try:
            with self.db.connection() as conn:
                row = conn.execute(
                    "SELECT setting_value,updated_at FROM model_runtime_settings WHERE setting_key='chat_inference_activation'"
                ).fetchone()
            if row is None:
                return None
            value = json.loads(str(row["setting_value"]))
            if not isinstance(value, dict):
                return None
            value.setdefault("activated_at", row["updated_at"])
            return value
        except Exception:
            return None

    def route_inference_activated(self, scope: str = "chat") -> bool:
        """Whether this exact remote provider/model route passed the activation gate."""
        if scope not in {"default", "chat"}:
            return False
        route = self.route_for(scope)
        if route["provider_id"] == "mock":
            return False
        record = self._inference_activation_record()
        return bool(
            record
            and record.get("provider_id") == route["provider_id"]
            and record.get("model_id") == route["model_id"]
        )

    def runtime_settings(self) -> dict[str, Any]:
        source = "ENVIRONMENT"
        enabled = bool(settings.AGENT_LLM_ENABLED)
        if self.db is not None:
            try:
                with self.db.connection() as conn:
                    row = conn.execute(
                        "SELECT setting_value,updated_by,updated_at FROM model_runtime_settings WHERE setting_key='agent_models_enabled'"
                    ).fetchone()
                if row is not None:
                    source = "DATABASE_OVERRIDE"
                    enabled = str(row["setting_value"]).strip().lower() in {"1", "true", "yes", "on"}
            except Exception:
                source = "DATABASE_UNAVAILABLE"
                enabled = False
        route = self.route_for("agents")
        try:
            config = self._provider_config(route["provider_id"], model_override=route["model_id"])
            route_configured = bool(config.get("configured")) and route["provider_id"] != "mock"
        except (ValueError, ProviderUnavailable):
            route_configured = False
        return {
            "agent_models_enabled": bool(enabled),
            "source": source,
            "environment_default": bool(settings.AGENT_LLM_ENABLED),
            "agent_route": {"provider_id": route["provider_id"], "model_id": route["model_id"], "configured": route_configured},
            "effective_agent_models_enabled": bool(enabled and route_configured),
        }

    def activate_provider(self, provider_id: str, model_id: str, enable_agent_models: bool, actor_id: str) -> dict[str, Any]:
        """Test a model with synthetic data, then atomically activate its routes.

        Default + Chat routes are always updated after the generation check. The
        multi-agent route and global runtime switch are enabled only when the
        Supervisor explicitly checks the corresponding UI option.
        """
        provider_id = str(provider_id or "").strip().lower()
        model_id = str(model_id or "").strip()
        if self.db is None:
            raise ProviderUnavailable("Model activation requires the application database so routes can be saved persistently.")
        if provider_id == "mock":
            raise ProviderUnavailable("Choose a remote or local model provider, not the deterministic Mock provider.")
        if not self._valid_model_id(model_id):
            raise ProviderUnavailable("Enter a valid model ID before activation.")

        # A real, synthetic-only inference call is the acceptance gate. No routes
        # change unless the provider returns non-empty assistant text.
        test_result = self.test_generation("chat", provider_id, model_id)
        now = utc_now()
        actor = str(actor_id or "local_operator")[:120]
        scopes = ["default", "chat"]
        if enable_agent_models:
            scopes.append("agents")
        with self.db.transaction(immediate=True) as conn:
            for scope in scopes:
                conn.execute(
                    """INSERT INTO model_gateway_routes(scope,provider_id,model_id,updated_by,updated_at)
                       VALUES(?,?,?,?,?) ON CONFLICT(scope) DO UPDATE SET
                       provider_id=excluded.provider_id,model_id=excluded.model_id,
                       updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                    (scope, provider_id, model_id, actor, now),
                )
                conn.execute(
                    "INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
                    ("aud_" + uuid.uuid4().hex, actor, "MODEL_ROUTE_ACTIVATED", "model_route", scope,
                     __import__("json").dumps({"provider": provider_id, "model": model_id, "activation_test": "SUCCEEDED"}, separators=(",", ":")), now),
                )
            conn.execute(
                """INSERT INTO model_runtime_settings(setting_key,setting_value,updated_by,updated_at)
                   VALUES('agent_models_enabled',?,?,?)
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value,
                   updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                ("1" if enable_agent_models else "0", actor, now),
            )
            conn.execute(
                """INSERT INTO model_runtime_settings(setting_key,setting_value,updated_by,updated_at)
                   VALUES('chat_inference_activation',?,?,?)
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value,
                   updated_by=excluded.updated_by,updated_at=excluded.updated_at""",
                (json.dumps({"provider_id": provider_id, "model_id": model_id, "activated_at": now,
                             "method": "synthetic_inference"}, separators=(",", ":")), actor, now),
            )
            conn.execute(
                "INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?,?)",
                ("aud_" + uuid.uuid4().hex, actor, "AGENT_MODEL_EXECUTION_TOGGLED", "model_runtime_setting", "agent_models_enabled",
                 json.dumps({"enabled": bool(enable_agent_models), "provider": provider_id, "model": model_id}, separators=(",", ":")), now),
            )
        return {
            "ok": True,
            "test": test_result,
            "routes": {scope: self.route_for(scope) for scope in scopes},
            "runtime": self.runtime_settings(),
            "note": "The route was activated only after a synthetic model inference returned non-empty text.",
        }

    def status(self, scope: str = "default") -> dict[str, Any]:
        route = self.route_for(scope)
        config = self._provider_config(route["provider_id"], model_override=route["model_id"])
        inference_activated = self.route_inference_activated(scope)
        activation_record = self._inference_activation_record() if inference_activated else None
        return {
            "provider": route["provider_id"],
            "provider_id": route["provider_id"],
            "display_name": config["display_name"],
            "model": route["model_id"],
            "configured": bool(config["configured"]),
            "available": True if route["provider_id"] == "mock" else None,
            "secret_present": bool(config["api_key"]),
            "base_url": config["base_url"],
            "scope": scope,
            "inference_activated": inference_activated,
            "inference_activation_at": (activation_record or {}).get("activated_at"),
            "note": "Credentials remain server-side. Metadata reachability and successful inference activation are reported separately.",
        }

    def is_configured(self, scope: str = "default") -> bool:
        provider_id, model_id = self._selection(scope)
        try:
            return bool(self._provider_config(provider_id, model_override=model_id)["configured"] and model_id)
        except (ValueError, ProviderUnavailable):
            return False

    def _record_call(self, scope: str, operation: str, provider: str, model: str, status: str,
                     started: float, result: ProviderResult | None = None, error: Exception | None = None) -> None:
        if self.db is None:
            return
        usage = result.usage if result and isinstance(result.usage, dict) else {}
        latency_ms = max(0, int((time.monotonic() - started) * 1000))
        try:
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    """INSERT INTO model_gateway_calls
                    (id,scope,operation,provider_id,model_id,status,input_tokens,output_tokens,total_tokens,cost_usd,latency_ms,request_id,error_code,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        "mdl_" + uuid.uuid4().hex, scope, operation, provider, model, status,
                        usage.get("input_tokens"), usage.get("output_tokens"), usage.get("total_tokens"),
                        usage.get("cost_usd"), latency_ms, result.request_id if result else None,
                        type(error).__name__ if error else None, utc_now(),
                    ),
                )
        except Exception:
            # Observability must not cause an otherwise successful advisory model call to fail.
            return

    def _invoke_selected(self, scope: str, operation: str, method: str,
                          provider_id: str, model_id: str, *args, **kwargs) -> ProviderResult:
        provider = self._provider(provider_id, model_id)
        started = time.monotonic()
        try:
            result = getattr(provider, method)(*args, **kwargs)
        except ProviderUnavailable as exc:
            self._record_call(scope, operation, provider_id, model_id, "FAILED", started, error=exc)
            raise
        except Exception as exc:
            wrapped = ProviderUnavailable(f"{provider_id} {operation} failed: {type(exc).__name__}.")
            self._record_call(scope, operation, provider_id, model_id, "FAILED", started, error=wrapped)
            raise wrapped from exc
        self._record_call(scope, operation, provider_id, model_id, "SUCCEEDED", started, result=result)
        return result

    def _invoke(self, scope: str, operation: str, method: str, *args, **kwargs) -> ProviderResult:
        provider_id, model_id = self._selection(scope)
        if scope in {"default", "chat"} and provider_id != "mock" and not self.route_inference_activated(scope):
            raise ProviderUnavailable(
                "This provider/model route has not passed a live inference activation test. "
                "Open Model Gateway and use 'Send synthetic test and activate Chat' before using it in Agent Studio."
            )
        return self._invoke_selected(scope, operation, method, provider_id, model_id, *args, **kwargs)

    def usage_summary(self, limit: int = 60) -> dict[str, Any]:
        if self.db is None:
            return {"totals": {}, "by_provider": [], "recent": []}
        limit = max(1, min(int(limit), 200))
        with self.db.connection() as conn:
            totals = conn.execute(
                """SELECT COUNT(*) AS requests,
                   SUM(CASE WHEN status='SUCCEEDED' THEN 1 ELSE 0 END) AS succeeded,
                   SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed,
                   SUM(COALESCE(input_tokens,0)) AS input_tokens,
                   SUM(COALESCE(output_tokens,0)) AS output_tokens,
                   SUM(COALESCE(total_tokens,0)) AS total_tokens,
                   SUM(COALESCE(cost_usd,0)) AS known_cost_usd,
                   AVG(latency_ms) AS avg_latency_ms
                   FROM model_gateway_calls"""
            ).fetchone()
            grouped = conn.execute(
                """SELECT provider_id,model_id,COUNT(*) AS requests,
                   SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed,
                   SUM(COALESCE(total_tokens,0)) AS total_tokens,
                   SUM(COALESCE(cost_usd,0)) AS known_cost_usd,
                   AVG(latency_ms) AS avg_latency_ms
                   FROM model_gateway_calls GROUP BY provider_id,model_id
                   ORDER BY requests DESC LIMIT 40"""
            ).fetchall()
            recent = conn.execute(
                """SELECT scope,operation,provider_id,model_id,status,input_tokens,output_tokens,total_tokens,
                   cost_usd,latency_ms,error_code,created_at FROM model_gateway_calls
                   ORDER BY created_at DESC LIMIT ?""", (limit,)
            ).fetchall()
        return {
            "totals": dict(totals) if totals else {},
            "by_provider": [dict(row) for row in grouped],
            "recent": [dict(row) for row in recent],
            "cost_note": "Known costs only. A null or zero cost means the provider did not return a cost field; it is not a zero-price guarantee.",
        }

    def summarize(self, observation: dict[str, Any]) -> ProviderResult:
        return self._invoke("default", "summarize", "summarize", observation)

    def complete_json(self, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        return self._invoke("agents", "structured_completion", "complete_json", system_prompt, payload, max_tokens=max_tokens)

    def complete_json_for_agent(self, role_key: str, system_prompt: str, payload: dict[str, Any], max_tokens: int = 500) -> ProviderResult:
        route = self.agent_route_for(role_key)
        return self._invoke_selected(
            f"agent:{route['role_key']}", "structured_completion", "complete_json",
            route["provider_id"], route["model_id"], system_prompt, payload, max_tokens=max_tokens,
        )

    def chat_for_scope(self, scope: str, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        """Run a chat completion through an explicitly selected configured route."""
        if scope not in {"chat", "agents"}:
            raise ProviderUnavailable("Chat calls may use only the chat or agents route.")
        return self._invoke(scope, "chat", "chat", messages, images=images or [])

    def chat(self, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        return self.chat_for_scope("chat", messages, images=images)

    def chat_for_agent(self, role_key: str, messages: list[dict[str, Any]], images: list[dict[str, str]] | None = None) -> ProviderResult:
        """Use a per-role override or inherit the shared `agents` route."""
        route = self.agent_route_for(role_key)
        return self._invoke_selected(
            f"agent:{route['role_key']}", "chat", "chat",
            route["provider_id"], route["model_id"], messages, images=images or [],
        )

    def transcribe_audio(self, audio: bytes, filename: str, mime_type: str) -> ProviderResult:
        return self._invoke("transcription", "transcription", "transcribe_audio", audio, filename, mime_type)
