"""Central configuration. Everything is overridable through environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv_file(path: Path | None = None) -> list[str]:
    """Minimal .env loader (no dependency). Real environment variables win over the file.
    Returns the keys it set, so startup can log what was loaded."""
    path = path or Path(__file__).resolve().parent.parent / ".env"
    loaded: list[str] = []
    if not path.exists():
        return loaded
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if k and k not in os.environ:
            os.environ[k] = v
            loaded.append(k)
    return loaded


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _i(name: str, default: int) -> int:
    return int(os.getenv(name, default))


@dataclass
class Settings:
    # Providers
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    ollama_base_url: str = "http://127.0.0.1:11434"
    gemma_model: str = "gemma3:4b"
    qwen_model: str = "qwen2.5-coder:7b"
    mock_mode: bool = False
    request_timeout_s: float = 90.0        # local (Ollama) calls
    gemini_thinking_headroom: int = 2048
    gemini_timeout_s: float = 40.0         # cloud calls fail fast so one hang cannot eat the whole budget

    # Pricing (USD per 1M tokens). These are CONFIGURABLE ESTIMATES, not live prices.
    gemini_price_in: float = 0.30
    gemini_price_out: float = 2.50

    # Complexity thresholds
    complexity_low_max: int = 30
    complexity_medium_max: int = 65

    # Default per-request budget
    max_tokens: int = 6000
    max_model_calls: int = 6
    max_seconds: float = 180.0
    max_cost_usd: float = 0.05
    max_escalations: int = 2

    # Confidence
    accept_threshold: float = 0.70
    uncertain_threshold: float = 0.50

    # Optimizer
    min_observations: int = 5
    adaptive_enabled: bool = True

    # Search
    search_provider: str = ""  # "tavily" or "" (disabled)
    search_api_key: str | None = None

    # Storage
    database_path: str = "neuroroute.db"
    max_upload_mb: int = 10

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv_file()
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model=os.getenv("GEMINI_MODEL", cls.gemini_model),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", cls.ollama_base_url),
            gemma_model=os.getenv("GEMMA_MODEL", cls.gemma_model),
            qwen_model=os.getenv("QWEN_MODEL", cls.qwen_model),
            mock_mode=os.getenv("MOCK_MODE", "0") == "1",
            request_timeout_s=_f("REQUEST_TIMEOUT_S", cls.request_timeout_s),
            gemini_thinking_headroom=_i("GEMINI_THINKING_HEADROOM", cls.gemini_thinking_headroom),
            gemini_timeout_s=_f("GEMINI_TIMEOUT_S", cls.gemini_timeout_s),
            gemini_price_in=_f("GEMINI_PRICE_IN_PER_M", cls.gemini_price_in),
            gemini_price_out=_f("GEMINI_PRICE_OUT_PER_M", cls.gemini_price_out),
            complexity_low_max=_i("COMPLEXITY_LOW_MAX", cls.complexity_low_max),
            complexity_medium_max=_i("COMPLEXITY_MEDIUM_MAX", cls.complexity_medium_max),
            max_tokens=_i("DEFAULT_MAX_TOKENS", cls.max_tokens),
            max_model_calls=_i("DEFAULT_MAX_MODEL_CALLS", cls.max_model_calls),
            max_seconds=_f("DEFAULT_MAX_SECONDS", cls.max_seconds),
            max_cost_usd=_f("DEFAULT_MAX_COST_USD", cls.max_cost_usd),
            max_escalations=_i("MAX_ESCALATIONS", cls.max_escalations),
            accept_threshold=_f("ACCEPT_THRESHOLD", cls.accept_threshold),
            uncertain_threshold=_f("UNCERTAIN_THRESHOLD", cls.uncertain_threshold),
            min_observations=_i("MIN_OBSERVATIONS", cls.min_observations),
            adaptive_enabled=os.getenv("ADAPTIVE_ENABLED", "1") == "1",
            search_provider=os.getenv("SEARCH_PROVIDER", ""),
            search_api_key=os.getenv("SEARCH_API_KEY") or None,
            database_path=os.getenv("DATABASE_PATH", cls.database_path),
            max_upload_mb=_i("MAX_UPLOAD_MB", cls.max_upload_mb),
        )
