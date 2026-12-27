"""All runtime configuration comes from environment variables (.env supported).

The LLM provider is any OpenAI-compatible endpoint. Defaults point at China Telecom
TeleAI "Xing" (星辰) models; swap LLM_BASE_URL / LLM_MODEL / LLM_API_KEY_ENV to use
OpenAI, DeepSeek, Groq, vLLM, Ollama, etc.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TRACES = ROOT / "traces"
RESULTS = ROOT / "results"
RUNTIME = ROOT / "runtime"


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    llm_base_url: str = os.environ.get("LLM_BASE_URL", "https://api-maas.teleai.com.cn/v1")
    llm_model: str = os.environ.get("LLM_MODEL", "Xing4.1-Preview")
    # Name of the env var that holds the key, so the key itself never lives in code.
    llm_api_key_env: str = os.environ.get("LLM_API_KEY_ENV", "TELEAI_API_KEY")
    llm_max_completion_tokens: int = int(os.environ.get("LLM_MAX_COMPLETION_TOKENS", "8000"))
    llm_temperature: float = float(os.environ.get("LLM_TEMPERATURE", "0.3"))
    llm_timeout_s: float = float(os.environ.get("LLM_TIMEOUT_S", "120"))
    # The "business date" the store runs on, so policy windows are reproducible in evals.
    as_of_date: str = os.environ.get("AS_OF_DATE", "2026-12-28")
    # Verifier thresholds
    contradiction_threshold: float = float(os.environ.get("VERIFIER_CONTRADICTION_THRESHOLD", "0.85"))
    max_repairs: int = int(os.environ.get("VERIFIER_MAX_REPAIRS", "1"))
    project_name: str = os.environ.get("FI_PROJECT_NAME", "kestrel-support-guardian")

    @property
    def llm_api_key(self) -> str:
        # On hosts where auth is injected by a gateway the placeholder "x" is fine.
        return os.environ.get(self.llm_api_key_env, "x")


SETTINGS = Settings()
