"""Bounded, metadata-only model provider discovery and connectivity probes."""
from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from app.gateways.model.providers import ProviderUnavailable
from app.gateways.model.catalog import get_spec, normalize_provider_base_url

MAX_RESPONSE_BYTES = 2_000_000
MAX_MODELS = 250


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_provider_base_url(value: str, allow_loopback_http: bool = True) -> str:
    parsed = urlsplit(str(value or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ProviderUnavailable("Provider URL must be an absolute HTTP or HTTPS URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ProviderUnavailable("Provider URL must not contain credentials, query parameters or fragments.")
    host = parsed.hostname.lower()
    loopback = host == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    if parsed.scheme != "https" and not (allow_loopback_http and loopback):
        raise ProviderUnavailable("Remote model providers must use HTTPS. HTTP is allowed only for loopback services.")
    return str(value).strip().rstrip("/")


def _get_json(url: str, headers: dict[str, str], timeout: float) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=max(1.0, min(float(timeout), 30.0))) as response:
            if response.status < 200 or response.status >= 300:
                raise ProviderUnavailable(f"Provider metadata endpoint returned HTTP {response.status}.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ProviderUnavailable("Provider metadata response exceeded the size limit.")
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ProviderUnavailable("Provider metadata response must be a JSON object.")
        return response.status, payload
    except urllib.error.HTTPError as exc:
        # Never echo upstream error bodies: some vendors include request/key metadata.
        raise ProviderUnavailable(f"Provider metadata endpoint returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise ProviderUnavailable("Provider metadata request timed out.") from exc
        raise ProviderUnavailable("Provider metadata endpoint could not be reached.") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ProviderUnavailable("Provider metadata request timed out.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderUnavailable("Provider metadata endpoint returned invalid JSON.") from exc


def _normalise_models(provider_id: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    records = payload.get("data")
    if provider_id == "gemini":
        records = payload.get("models")
    elif provider_id == "ollama":
        records = payload.get("models")
    if not isinstance(records, list):
        raise ProviderUnavailable("Provider metadata did not contain a recognised model list.")
    output: list[dict[str, Any]] = []
    for item in records[:MAX_MODELS]:
        if not isinstance(item, dict):
            continue
        if provider_id == "ollama":
            model_id = str(item.get("name") or "").strip()
            display = model_id
        elif provider_id == "gemini":
            model_id = str(item.get("name") or "").removeprefix("models/").strip()
            display = str(item.get("displayName") or model_id)
        else:
            model_id = str(item.get("id") or "").strip()
            display = str(item.get("display_name") or item.get("name") or model_id)
        if not model_id or len(model_id) > 240:
            continue
        row: dict[str, Any] = {"id": model_id, "name": display[:200]}
        context = item.get("context_length", item.get("context_window"))
        if isinstance(context, (int, float)) and 0 < context < 100_000_000:
            row["context_length"] = int(context)
        architecture = item.get("architecture") if isinstance(item.get("architecture"), dict) else {}
        input_modalities = architecture.get("input_modalities", item.get("input_modalities"))
        output_modalities = architecture.get("output_modalities", item.get("output_modalities"))
        if isinstance(input_modalities, list):
            row["input_modalities"] = [str(value)[:30] for value in input_modalities[:12]]
        if isinstance(output_modalities, list):
            row["output_modalities"] = [str(value)[:30] for value in output_modalities[:12]]
        methods = item.get("supportedGenerationMethods")
        if isinstance(methods, list):
            row["supported_methods"] = [str(value)[:60] for value in methods[:12]]
        if isinstance(item.get("capabilities"), dict):
            row["capabilities"] = {str(k)[:40]: bool(v) for k, v in list(item["capabilities"].items())[:16] if isinstance(v, bool)}
        pricing = item.get("pricing")
        if isinstance(pricing, dict):
            # Keep pricing as strings because OpenRouter commonly expresses USD/token.
            row["pricing"] = {str(k)[:32]: str(v)[:40] for k, v in list(pricing.items())[:8] if isinstance(v, (str, int, float))}
        output.append(row)
    return output


def discover_provider_models(provider_id: str, config: dict[str, Any], timeout: float = 25.0) -> dict[str, Any]:
    if provider_id == "mock":
        return {"provider": provider_id, "reachable": True, "models": [{"id": "farmweave-deterministic-mock", "name": "FarmWeave Local Mock"}], "note": "Local metadata only; no network request."}
    raw_base_url = normalize_provider_base_url(provider_id, str(config.get("base_url") or ""))
    base_url = validate_provider_base_url(raw_base_url, allow_loopback_http=True)
    api_key = str(config.get("api_key") or "")
    if provider_id != "ollama" and not api_key:
        raise ProviderUnavailable("This provider's API key is not configured on the server.")
    spec = get_spec(provider_id)
    if not spec.supports_model_listing:
        raise ProviderUnavailable(
            "This provider adapter does not expose model enumeration at its configured chat API surface. "
            "Enter a model ID documented for your account; this does not mean chat generation is unsupported."
        )
    if provider_id == "mistral":
        # Mistral documents its model catalogue on the native /v1 API, while
        # OpenAI-compatible chat uses /openai/v1. Keep those surfaces distinct.
        url = "https://api.mistral.ai/v1/models"
        headers = {"Authorization": f"Bearer {api_key}"}
    elif provider_id == "ollama":
        url = f"{base_url}/api/tags"
        headers: dict[str, str] = {}
    elif provider_id == "anthropic":
        url = f"{base_url}/v1/models?limit=100"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    elif provider_id == "gemini":
        url = f"{base_url}/models?pageSize=100"
        headers = {"x-goog-api-key": api_key}
    else:
        url = f"{base_url}/models"
        headers = {"Authorization": f"Bearer {api_key}"}
    _, payload = _get_json(url, headers, timeout)
    models = _normalise_models(provider_id, payload)
    if not models:
        raise ProviderUnavailable("Provider is reachable but returned no selectable chat models.")
    return {
        "provider": provider_id,
        "reachable": True,
        "models": models,
        "models_listed": len(models),
        "note": "Model metadata was queried only. No model prompt or billable generation request was sent.",
    }


def probe_provider(provider_id: str, config: dict[str, Any], timeout: float = 25.0) -> dict[str, Any]:
    model = str(config.get("model") or "").strip()
    if provider_id == "mock":
        return {
            "provider": provider_id, "reachable": True, "configured": True,
            "model_configured": True, "model_available": True,
            "status": "READY", "error_code": None,
            "note": "Deterministic local provider; no network or API key is used.",
        }
    try:
        result = discover_provider_models(provider_id, config, timeout)
        model_ids = {item["id"] for item in result["models"]}
        available = (model in model_ids or (provider_id == "ollama" and any(item.startswith(model + ":") for item in model_ids))) if model else None
        status = "REACHABLE_MODEL_AVAILABLE" if available is True else "REACHABLE_MODEL_NOT_LISTED" if available is False else "REACHABLE_MODEL_NOT_SELECTED"
        return {
            "provider": provider_id, "reachable": True, "configured": True,
            "model_configured": bool(model), "model_available": available,
            "status": status, "models_listed": len(model_ids), "error_code": None,
            "note": result["note"],
        }
    except ProviderUnavailable as exc:
        text = str(exc)
        missing_key = "API key is not configured" in text
        listing_unsupported = "does not expose model enumeration" in text
        if listing_unsupported:
            return {
                "provider": provider_id, "reachable": None, "configured": True,
                "model_configured": bool(model), "model_available": None,
                "status": "MODEL_LISTING_UNSUPPORTED", "error_code": "model_listing_unsupported",
                "note": text,
            }
        return {
            "provider": provider_id, "reachable": False, "configured": not missing_key,
            "model_configured": bool(model), "model_available": False if model else None,
            "status": "NOT_CONFIGURED" if missing_key else "UNAVAILABLE",
            "error_code": "api_key_missing" if missing_key else "provider_unavailable",
            "note": text,
        }


# Backwards-compatible helpers used by earlier releases/tests.
def _legacy_probe_result(result: dict[str, Any]) -> dict[str, Any]:
    """Preserve the result contract used by pre-0.13 integrations."""
    output = dict(result)
    if result.get("error_code") == "api_key_missing":
        output["status"] = "NOT_CONFIGURED"
    elif result.get("reachable") and result.get("model_available") is True:
        output["status"] = "REACHABLE"
    elif result.get("reachable") and result.get("model_available") is False:
        output["status"] = "MODEL_NOT_LISTED"
    return output


def probe_openai_compatible(base_url: str, api_key: str, model: str, timeout: float) -> dict[str, Any]:
    return _legacy_probe_result(probe_provider("openai", {"base_url": base_url, "api_key": api_key, "model": model}, timeout))


def probe_ollama(base_url: str, model: str, timeout: float) -> dict[str, Any]:
    return _legacy_probe_result(probe_provider("ollama", {"base_url": base_url, "api_key": "", "model": model}, timeout))
