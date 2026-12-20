"""Environment-based settings for the local FarmWeave application."""
from __future__ import annotations

import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_local_env_file(path: Path) -> None:
    """Load simple KEY=VALUE settings without overriding process environment."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        item = line.strip()
        if not item or item.startswith("#") or "=" not in item:
            continue
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key.replace("_", "").isalnum():
            os.environ.setdefault(key, value)


_load_local_env_file(ROOT_DIR / ".env")
WEB_DIR = ROOT_DIR / "web"
DATA_DIR = Path(os.getenv("FARMW_DATA_DIR", str(ROOT_DIR / "data"))).expanduser().resolve()
DB_PATH = Path(os.getenv("FARMW_DB_PATH", str(DATA_DIR / "farmweave.sqlite3"))).expanduser().resolve()
APP_VERSION = "0.17.2a1"
APP_NAME = "FarmWeave"
DEFAULT_HOST = os.getenv("FARMW_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.getenv("FARMW_PORT", "8765"))
AUTH_REQUIRED = os.getenv("FARMW_AUTH_REQUIRED", "1").strip().lower() not in {"0", "false", "no", "off"}
DEMO_MODE_ENABLED = os.getenv("FARMW_DEMO_MODE", "1").strip().lower() not in {"0", "false", "no", "off"}

MODEL_PROVIDER = os.getenv("FARMW_MODEL_PROVIDER", "mock").strip().lower()
MODEL_TIMEOUT_SECONDS = max(3.0, min(90.0, float(os.getenv("FARMW_MODEL_TIMEOUT_SECONDS", "35"))))

# Provider credentials are loaded only by the server. The database stores route
# selections (provider/model IDs), never API keys or secret-bearing URLs.
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip()
OPENAI_API_MODE = os.getenv("OPENAI_API_MODE", "responses").strip().lower()
if OPENAI_API_MODE not in {"responses", "chat_completions"}:
    OPENAI_API_MODE = "responses"
OPENAI_TRANSCRIPTION_MODEL = os.getenv("OPENAI_TRANSCRIPTION_MODEL", "whisper-1").strip() or "whisper-1"

ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "")
ANTHROPIC_VERSION = os.getenv("ANTHROPIC_VERSION", "2023-06-01")

GEMINI_BASE_URL = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip()

DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "").strip()

QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1").rstrip("/")
QWEN_API_KEY = os.getenv("QWEN_API_KEY", "")
QWEN_MODEL = os.getenv("QWEN_MODEL", "").strip()
QWEN_API_MODE = os.getenv("QWEN_API_MODE", "chat_completions").strip().lower()
if QWEN_API_MODE not in {"responses", "chat_completions"}:
    QWEN_API_MODE = "chat_completions"

GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "")
GROQ_TRANSCRIPTION_MODEL = os.getenv("GROQ_TRANSCRIPTION_MODEL", "whisper-large-v3-turbo")
GROQ_API_MODE = os.getenv("GROQ_API_MODE", "chat_completions").strip().lower()
if GROQ_API_MODE not in {"responses", "chat_completions"}:
    GROQ_API_MODE = "chat_completions"

OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free").strip() or "nvidia/nemotron-3-ultra-550b-a55b:free"

MISTRAL_BASE_URL = os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/openai/v1").rstrip("/")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "").strip()

TOGETHER_BASE_URL = os.getenv("TOGETHER_BASE_URL", "https://api.together.xyz/v1").rstrip("/")
TOGETHER_API_KEY = os.getenv("TOGETHER_API_KEY", "")
TOGETHER_MODEL = os.getenv("TOGETHER_MODEL", "")

FIREWORKS_BASE_URL = os.getenv("FIREWORKS_BASE_URL", "https://api.fireworks.ai/inference/v1").rstrip("/")
FIREWORKS_API_KEY = os.getenv("FIREWORKS_API_KEY", "")
FIREWORKS_MODEL = os.getenv("FIREWORKS_MODEL", "")

CEREBRAS_BASE_URL = os.getenv("CEREBRAS_BASE_URL", "https://api.cerebras.ai/v1").rstrip("/")
CEREBRAS_API_KEY = os.getenv("CEREBRAS_API_KEY", "")
CEREBRAS_MODEL = os.getenv("CEREBRAS_MODEL", "")

XAI_BASE_URL = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1").rstrip("/")
XAI_API_KEY = os.getenv("XAI_API_KEY", "")
XAI_MODEL = os.getenv("XAI_MODEL", "")

SAMBANOVA_BASE_URL = os.getenv("SAMBANOVA_BASE_URL", "https://api.sambanova.ai/v1").rstrip("/")
SAMBANOVA_API_KEY = os.getenv("SAMBANOVA_API_KEY", "")
SAMBANOVA_MODEL = os.getenv("SAMBANOVA_MODEL", "")

NVIDIA_NIM_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
NVIDIA_NIM_API_KEY = os.getenv("NVIDIA_NIM_API_KEY", "")
NVIDIA_NIM_MODEL = os.getenv("NVIDIA_NIM_MODEL", "")

PERPLEXITY_BASE_URL = os.getenv("PERPLEXITY_BASE_URL", "https://api.perplexity.ai").rstrip("/")
PERPLEXITY_API_KEY = os.getenv("PERPLEXITY_API_KEY", "")
PERPLEXITY_MODEL = os.getenv("PERPLEXITY_MODEL", "")

NOVITA_BASE_URL = os.getenv("NOVITA_BASE_URL", "https://api.novita.ai/openai/v1").rstrip("/")
NOVITA_API_KEY = os.getenv("NOVITA_API_KEY", "")
NOVITA_MODEL = os.getenv("NOVITA_MODEL", "")

DEEPINFRA_BASE_URL = os.getenv("DEEPINFRA_BASE_URL", "https://api.deepinfra.com/v1/openai").rstrip("/")
DEEPINFRA_API_KEY = os.getenv("DEEPINFRA_API_KEY", "")
DEEPINFRA_MODEL = os.getenv("DEEPINFRA_MODEL", "").strip()

HF_INFERENCE_BASE_URL = os.getenv("HF_INFERENCE_BASE_URL", "https://router.huggingface.co/v1").rstrip("/")
HF_INFERENCE_API_KEY = os.getenv("HF_INFERENCE_API_KEY", os.getenv("HF_TOKEN", ""))
HF_INFERENCE_MODEL = os.getenv("HF_INFERENCE_MODEL", "").strip()
HF_INFERENCE_TRANSCRIPTION_MODEL = os.getenv("HF_INFERENCE_TRANSCRIPTION_MODEL", "openai/whisper-large-v3").strip()

NEBIUS_BASE_URL = os.getenv("NEBIUS_BASE_URL", "https://api.studio.nebius.com/v1").rstrip("/")
NEBIUS_API_KEY = os.getenv("NEBIUS_API_KEY", "")
NEBIUS_MODEL = os.getenv("NEBIUS_MODEL", "").strip()

CUSTOM_OPENAI_BASE_URL = os.getenv("FARMW_CUSTOM_OPENAI_BASE_URL", "").rstrip("/")
CUSTOM_OPENAI_API_KEY = os.getenv("FARMW_CUSTOM_OPENAI_API_KEY", "")
CUSTOM_OPENAI_MODEL = os.getenv("FARMW_CUSTOM_OPENAI_MODEL", "")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
AGENT_LLM_ENABLED = os.getenv("FARMW_AGENT_LLM_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"}
AGENT_MAX_PARALLELISM = max(1, min(8, int(os.getenv("FARMW_AGENT_MAX_PARALLELISM", "4"))))
# Dynamic planning is advisory-only and uses the configured `agents` route.
# One initial plan + one bounded re-plan + specialists + critic + coordinator
# are constrained by a per-run model-call ceiling.
AGENT_DYNAMIC_PLANNING_ENABLED = os.getenv("FARMW_AGENT_DYNAMIC_PLANNING_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}
AGENT_MAX_MODEL_CALLS = max(4, min(12, int(os.getenv("FARMW_AGENT_MAX_MODEL_CALLS", "10"))))
AGENT_MAX_FOLLOWUP_SPECIALISTS = max(0, min(2, int(os.getenv("FARMW_AGENT_MAX_FOLLOWUP_SPECIALISTS", "2"))))
TEST_AGENT_BASE_URL = os.getenv("FARMW_TEST_AGENT_URL", "").strip().rstrip("/")
TEST_AGENT_TOKEN = os.getenv("FARMW_TEST_AGENT_TOKEN", "")
TEST_AGENT_ALLOWED_HOSTS = {item.strip().lower() for item in os.getenv("FARMW_AGENT_ALLOWED_HOSTS", "").split(",") if item.strip()}
TEST_AGENT_TIMEOUT_SECONDS = float(os.getenv("FARMW_TEST_AGENT_TIMEOUT_SECONDS", "8"))
# Optional bridge to a separately operated external advisory-agent service.
# Historical FARMW_NEXUS_* environment names are retained for compatibility.
# Credentials are server-side only; remote URLs require HTTPS and an explicit host allowlist.
NEXUS_ENABLED = os.getenv("FARMW_NEXUS_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"}
NEXUS_BASE_URL = os.getenv("FARMW_NEXUS_BASE_URL", "http://127.0.0.1:3000").strip().rstrip("/")
NEXUS_AUTH_USER = os.getenv("FARMW_NEXUS_AUTH_USER", "")
NEXUS_AUTH_PASSWORD = os.getenv("FARMW_NEXUS_AUTH_PASSWORD", "")
NEXUS_ALLOWED_HOSTS = {item.strip().lower() for item in os.getenv("FARMW_NEXUS_ALLOWED_HOSTS", "").split(",") if item.strip()}
NEXUS_MODE = os.getenv("FARMW_NEXUS_MODE", "debate").strip().lower()
if NEXUS_MODE not in {"react", "plan_execute", "tot", "debate", "auto"}:
    NEXUS_MODE = "debate"
NEXUS_TIMEOUT_SECONDS = max(5.0, min(55.0, float(os.getenv("FARMW_NEXUS_TIMEOUT_SECONDS", "35"))))
NEXUS_POLL_INTERVAL_SECONDS = max(0.2, min(2.0, float(os.getenv("FARMW_NEXUS_POLL_INTERVAL_SECONDS", "0.5"))))
MAINTENANCE_SWEEP_INTERVAL_SECONDS = float(os.getenv("FARMW_MAINTENANCE_SWEEP_INTERVAL_SECONDS", "15"))

# The initial release is intentionally local-only. Remote deployment needs a
# separately implemented authentication, TLS, and operational-security layer.

# Heartbeat freshness is a display classification only, not a device watchdog.
DEVICE_HEARTBEAT_STALE_AFTER_SECONDS = float(os.getenv("FARMW_DEVICE_HEARTBEAT_STALE_AFTER_SECONDS", "60"))
