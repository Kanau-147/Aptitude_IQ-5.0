"""Central configuration loader for AptitudeIQ.

Loads environment variables from `.env` using python-dotenv (with a safe parser fallback
if python-dotenv is not installed) and exposes typed settings, multi-LLM provider registries,
and non-secret configuration checks.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT: Path = Path(__file__).resolve().parent.parent
ENV_FILE: Path = ROOT / ".env"

SUPPORTED_LLM_PROVIDERS: tuple[str, ...] = ("groq", "gemini", "openrouter", "mistral")

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "groq": {
        "id": "groq",
        "label": "Groq",
        "env_key": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "default_model": "openai/gpt-oss-120b",
        "models": [
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3-32b",
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        ],
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "signup_url": "https://console.groq.com/keys",
        "free_tier_note": "Free developer tier with fast LPU inference and daily token limits.",
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini",
        "env_key": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-2.5-flash",
        "models": [
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.5-pro",
        ],
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "signup_url": "https://aistudio.google.com/apikey",
        "free_tier_note": "Free AI Studio API tier with strong reasoning and tool support.",
    },
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter (Free)",
        "env_key": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "models": [
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-32b:free",
            "google/gemma-3-27b-it:free",
            "deepseek/deepseek-r1-0528:free",
        ],
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "signup_url": "https://openrouter.ai/keys",
        "free_tier_note": "Free :free community endpoints aggregating Llama, Qwen, Gemma, and DeepSeek.",
    },
    "mistral": {
        "id": "mistral",
        "label": "Mistral",
        "env_key": "MISTRAL_API_KEY",
        "model_env": "MISTRAL_MODEL",
        "default_model": "mistral-small-latest",
        "models": [
            "mistral-small-latest",
            "open-mistral-nemo",
        ],
        "base_url": "https://api.mistral.ai/v1/chat/completions",
        "signup_url": "https://console.mistral.ai",
        "free_tier_note": "Free Experiment tier for Mistral Small and Open Mistral Nemo.",
    },
}


def _load_env_file(path: Path) -> None:
    """Load .env via python-dotenv if available, otherwise parse simple KEY=VALUE lines."""
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(dotenv_path=path, override=False)
        return
    except ImportError:
        pass

    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_env_file(ENV_FILE)


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def _env_float(name: str, default: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
        return max(minimum, min(maximum, val))
    except ValueError:
        return default


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return list(default)
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or list(default)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def normalize_provider_name(name: str | None) -> str:
    raw = (name or "").strip().lower()
    aliases = {
        "google": "gemini",
        "google gemini": "gemini",
        "google_gemini": "gemini",
        "open router": "openrouter",
        "open_router": "openrouter",
    }
    norm = aliases.get(raw, raw)
    return norm if norm in SUPPORTED_LLM_PROVIDERS else "groq"


def _is_placeholder(val: str) -> bool:
    lowered = val.lower()
    return (
        not val
        or "your_" in lowered
        or "your-" in lowered
        or "_here" in lowered
        or val == "MY_KEY"
    )


def sync_streamlit_secrets(secrets_obj: Any, *, override: bool = False) -> int:
    """Copy Streamlit Cloud st.secrets into os.environ (overwriting blank/placeholder values, or all keys when override=True)."""
    if secrets_obj is None:
        return 0
    synced = 0

    def _apply(k: str, v: Any) -> None:
        nonlocal synced
        key = str(k or "").strip()
        if not key or not isinstance(v, (str, int, float, bool)):
            return
        val = str(v).replace("\r", "").replace("\n", "").strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1].strip()
        if not val or _is_placeholder(val):
            return
        curr = os.environ.get(key, "").strip()
        if not curr or _is_placeholder(curr) or (override and curr != val):
            os.environ[key] = val
            synced += 1

    try:
        keys = list(secrets_obj.keys())
    except Exception:
        return 0

    for key in keys:
        try:
            val = secrets_obj[key]
        except Exception:
            continue
        if isinstance(val, (str, int, float, bool)):
            _apply(str(key), val)
        elif hasattr(val, "keys") and hasattr(val, "__getitem__"):
            try:
                for sub_k in list(val.keys()):
                    _apply(str(sub_k), val[sub_k])
            except Exception:
                pass
    return synced


def _resolve_default_llm_provider() -> str:
    explicit = os.getenv("LLM_PROVIDER", "").strip()
    if explicit:
        return normalize_provider_name(explicit)
    for pid in SUPPORTED_LLM_PROVIDERS:
        env_key = str(PROVIDER_CATALOG[pid]["env_key"])
        val = os.getenv(env_key, "").strip()
        if not _is_placeholder(val):
            return pid
    return "groq"


@dataclass(frozen=True)
class Settings:
    """Immutable application settings resolved from environment variables."""

    root_dir: Path = ROOT
    kb_dir: Path = ROOT / "knowledge_base"
    eval_dir: Path = ROOT / "evaluation"
    eval_results_dir: Path = ROOT / "evaluation" / "results"
    history_file: Path = ROOT / "data" / "history" / "history.jsonl"
    catalog_file: Path = ROOT / "data" / "catalog.json"
    verification_file: Path = ROOT / "data" / "kb_verification.json"
    db_path: Path = field(default_factory=lambda: Path(os.getenv("APTITUDEIQ_DB_PATH", str(ROOT / "data" / "aptitudeiq.db"))))
    practice_bank_file: Path = ROOT / "data" / "practice_bank.json"
    log_file: Path = ROOT / "logs" / "app.log"

    # Pinecone
    pinecone_api_key: str = field(default_factory=lambda: os.getenv("PINECONE_API_KEY", "").strip())
    pinecone_host: str = field(default_factory=lambda: os.getenv("PINECONE_HOST", "").strip())
    pinecone_index: str = field(default_factory=lambda: os.getenv("PINECONE_INDEX", "aptitude-rag").strip() or "aptitude-rag")
    pinecone_namespace: str = field(default_factory=lambda: os.getenv("PINECONE_NAMESPACE", "__default__").strip() or "__default__")

    # Multi-LLM Routing
    llm_provider: str = field(default_factory=_resolve_default_llm_provider)
    llm_failover_order: list[str] = field(
        default_factory=lambda: [
            normalize_provider_name(p)
            for p in _env_list("LLM_FAILOVER_ORDER", list(SUPPORTED_LLM_PROVIDERS))
        ]
    )
    auto_llm_failover: bool = field(default_factory=lambda: _env_bool("AUTO_LLM_FAILOVER", True))

    # Groq LLM
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip() or "openai/gpt-oss-120b")
    groq_fallback_models: list[str] = field(
        default_factory=lambda: _env_list(
            "GROQ_FALLBACK_MODELS",
            ["openai/gpt-oss-20b", "qwen/qwen3-32b", "llama-3.3-70b-versatile"],
        )
    )
    judge_model: str = field(default_factory=lambda: os.getenv("JUDGE_MODEL", "qwen/qwen3-32b").strip() or "qwen/qwen3-32b")
    llm_timeout_s: int = field(default_factory=lambda: _env_int("LLM_TIMEOUT_S", 45, minimum=5))
    llm_max_retries: int = field(default_factory=lambda: _env_int("LLM_MAX_RETRIES", 2, minimum=0))

    # Free Alternative LLM Providers
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash")

    openrouter_api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", "").strip())
    openrouter_model: str = field(
        default_factory=lambda: os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free").strip()
        or "meta-llama/llama-3.3-70b-instruct:free"
    )

    mistral_api_key: str = field(default_factory=lambda: os.getenv("MISTRAL_API_KEY", "").strip())
    mistral_model: str = field(default_factory=lambda: os.getenv("MISTRAL_MODEL", "mistral-small-latest").strip() or "mistral-small-latest")

    # Embeddings
    embed_model: str = field(
        default_factory=lambda: os.getenv("EMBED_MODEL", "sentence-transformers/all-mpnet-base-v2").strip()
        or "sentence-transformers/all-mpnet-base-v2"
    )
    embed_dim: int = field(default_factory=lambda: _env_int("EMBED_DIM", 768, minimum=1))

    # Retrieval & Chunking
    top_k: int = field(default_factory=lambda: _env_int("TOP_K", 6, minimum=1))
    min_score: float = field(default_factory=lambda: _env_float("MIN_SCORE", 0.45, 0.0, 1.0))
    high_confidence: float = field(default_factory=lambda: _env_float("HIGH_CONFIDENCE", 0.55, 0.0, 1.0))
    chunk_size: int = field(default_factory=lambda: _env_int("CHUNK_SIZE", 900, minimum=100))
    chunk_overlap: int = field(default_factory=lambda: _env_int("CHUNK_OVERLAP", 150, minimum=0))
    search_scope: str = field(default_factory=lambda: os.getenv("SEARCH_SCOPE", "all").strip().lower() or "all")

    # Security & Uploads
    admin_password: str = field(default_factory=lambda: os.getenv("ADMIN_PASSWORD", "").strip())
    max_upload_mb: int = field(default_factory=lambda: _env_int("MAX_UPLOAD_MB", 20, minimum=1))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def provider_api_key(self, provider: str) -> str:
        p = normalize_provider_name(provider)
        return {
            "groq": self.groq_api_key,
            "gemini": self.gemini_api_key,
            "openrouter": self.openrouter_api_key,
            "mistral": self.mistral_api_key,
        }.get(p, "")

    def is_pinecone_configured(self) -> bool:
        return not _is_placeholder(self.pinecone_api_key) and not _is_placeholder(self.pinecone_host)

    def is_provider_configured(self, provider: str) -> bool:
        return not _is_placeholder(self.provider_api_key(provider))

    def provider_default_model(self, provider: str) -> str:
        p = normalize_provider_name(provider)
        return {
            "groq": self.groq_model,
            "gemini": self.gemini_model,
            "openrouter": self.openrouter_model,
            "mistral": self.mistral_model,
        }.get(p, self.groq_model)

    def provider_models(self, provider: str, preferred_model: str | None = None) -> list[str]:
        p = normalize_provider_name(provider)
        active = self.provider_default_model(p)
        catalog_models = list(PROVIDER_CATALOG[p]["models"])
        if p == "groq":
            raw = ([preferred_model] if preferred_model else []) + [active] + list(self.groq_fallback_models) + catalog_models
        else:
            raw = ([preferred_model] if preferred_model else []) + [active] + catalog_models
        seen: set[str] = set()
        ordered: list[str] = []
        for m in raw:
            if m and m not in seen:
                seen.add(m)
                ordered.append(m)
        return ordered

    def all_candidate_models(self, preferred: str | None = None) -> list[str]:
        """Return ordered unique list of primary + fallback Groq models."""
        raw = ([preferred] if preferred else []) + [self.groq_model] + list(self.groq_fallback_models)
        seen: set[str] = set()
        ordered: list[str] = []
        for m in raw:
            if m and m not in seen:
                seen.add(m)
                ordered.append(m)
        return ordered

    def candidate_providers(
        self,
        preferred_provider: str | None = None,
        *,
        include_unconfigured: bool = False,
        allow_failover: bool | None = None,
    ) -> list[str]:
        """Return ordered list of LLM providers honoring preferred_provider and failover setting."""
        use_failover = self.auto_llm_failover if allow_failover is None else bool(allow_failover)
        primary = normalize_provider_name(preferred_provider or self.llm_provider)
        if not use_failover:
            raw = [primary]
        else:
            raw = [primary] + list(self.llm_failover_order) + list(SUPPORTED_LLM_PROVIDERS)
        seen: set[str] = set()
        ordered: list[str] = []
        for p in raw:
            if p not in seen:
                if include_unconfigured or self.is_provider_configured(p):
                    seen.add(p)
                    ordered.append(p)
        return ordered

    def configured_providers(self) -> list[str]:
        return [p for p in SUPPORTED_LLM_PROVIDERS if self.is_provider_configured(p)]


def load_settings() -> Settings:
    """Reload `.env` if present and return a fresh Settings instance."""
    _load_env_file(ENV_FILE)
    return Settings()


settings = load_settings()

# Convenience module-level constants for clean imports
KB_DIR = settings.kb_dir
EVAL_DIR = settings.eval_dir
EVAL_RESULTS_DIR = settings.eval_results_dir
HISTORY_FILE = settings.history_file
CATALOG_FILE = settings.catalog_file
VERIFICATION_FILE = settings.verification_file
DB_PATH = settings.db_path
PRACTICE_BANK_FILE = settings.practice_bank_file
EMBED_MODEL = settings.embed_model
EMBED_DIM = settings.embed_dim
PINECONE_INDEX = settings.pinecone_index
PINECONE_NAMESPACE = settings.pinecone_namespace
GROQ_MODEL = settings.groq_model
JUDGE_MODEL = settings.judge_model
TOP_K = settings.top_k
MIN_SCORE = settings.min_score
HIGH_CONFIDENCE = settings.high_confidence
CHUNK_SIZE = settings.chunk_size
CHUNK_OVERLAP = settings.chunk_overlap
SEARCH_SCOPE = settings.search_scope
ADMIN_PASSWORD = settings.admin_password


def get_config_status() -> dict[str, object]:
    """Return non-secret configuration readiness summary (never includes actual secret values)."""
    s = load_settings()
    pinecone_ok = not _is_placeholder(s.pinecone_api_key) and not _is_placeholder(s.pinecone_host)
    groq_ok = s.is_provider_configured("groq")
    configured_llms = s.configured_providers()
    any_llm_ok = len(configured_llms) > 0
    admin_ok = bool(s.admin_password)

    missing = []
    if not pinecone_ok:
        missing.append("PINECONE_API_KEY / PINECONE_HOST")
    if not any_llm_ok:
        missing.append("GROQ_API_KEY (or another free LLM key: GEMINI_API_KEY, OPENROUTER_API_KEY, MISTRAL_API_KEY)")
    if not admin_ok:
        missing.append("ADMIN_PASSWORD (admin mutations disabled until set)")

    summary = "Ready" if (pinecone_ok and any_llm_ok) else f"Incomplete ({', '.join(missing)})"
    return {
        "pinecone_configured": pinecone_ok,
        "local_kb_ready": s.kb_dir.exists(),
        "groq_configured": groq_ok,
        "any_llm_configured": any_llm_ok,
        "configured_llm_providers": configured_llms,
        "active_llm_provider": s.llm_provider,
        "active_llm_model": s.provider_default_model(s.llm_provider),
        "auto_llm_failover": s.auto_llm_failover,
        "admin_configured": admin_ok,
        "embed_model": s.embed_model,
        "embed_dim": s.embed_dim,
        "groq_model": s.groq_model,
        "top_k": s.top_k,
        "min_score": s.min_score,
        "missing": missing,
        "summary": summary,
    }
