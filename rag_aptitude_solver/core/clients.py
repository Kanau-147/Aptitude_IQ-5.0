"""Singleton clients, multi-LLM free provider routing, and reliability wrappers."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from core.config import (
    PROVIDER_CATALOG,
    SUPPORTED_LLM_PROVIDERS,
    _is_placeholder,
    load_settings,
    normalize_provider_name,
)
from core.logging_utils import get_logger, redact_secrets

logger = get_logger(__name__)

_EMBEDDER_LOCK = threading.Lock()
_EMBEDDER_INSTANCE: Any = None
_EMBEDDER_MODEL_NAME: str = ""

_PINECONE_LOCK = threading.Lock()
_INDEX_INSTANCE: Any = None
_INDEX_KEY: tuple[str, str, str] = ("", "", "")

_GROQ_LOCK = threading.Lock()
_GROQ_INSTANCE: Any = None
_GROQ_KEY: str = ""

_STATE_LOCK = threading.Lock()
_PROVIDER_RUNTIME_STATE: dict[str, dict[str, Any]] = {}


class PermanentAPIError(RuntimeError):
    """Raised on authentication/permission failures that must NOT be retried."""


class TransientAPIError(RuntimeError):
    """Raised on network/rate-limit/model unavailability errors."""


class RateLimitExceededError(TransientAPIError):
    """Raised when an LLM provider/model hits a rate limit or daily quota."""

    def __init__(self, message: str, *, provider: str = "groq", model: str = ""):
        super().__init__(message)
        self.provider = provider
        self.model = model


class _OpenAICompatHTTPError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class LLMResponse:
    message: Any
    model_used: str
    attempts: int
    fallback_triggered: bool
    provider_used: str = "groq"
    provider_switched: bool = False
    failover_chain: list[str] = field(default_factory=list)
    rate_limited_providers: list[str] = field(default_factory=list)
    failover_notice: str = ""


def _record_provider_status(
    provider: str,
    status: str,
    *,
    error: str = "",
    cooldown_s: float = 0.0,
) -> None:
    p = normalize_provider_name(provider)
    with _STATE_LOCK:
        _PROVIDER_RUNTIME_STATE[p] = {
            "status": status,
            "last_error": redact_secrets(error)[:240] if error else "",
            "cooldown_until": (time.time() + cooldown_s) if cooldown_s > 0 else 0.0,
            "updated_at": time.time(),
        }


def clear_provider_cooldown(provider: str | None = None) -> None:
    with _STATE_LOCK:
        if provider:
            _PROVIDER_RUNTIME_STATE.pop(normalize_provider_name(provider), None)
        else:
            _PROVIDER_RUNTIME_STATE.clear()


def _is_provider_in_cooldown(provider: str) -> float:
    p = normalize_provider_name(provider)
    with _STATE_LOCK:
        st = _PROVIDER_RUNTIME_STATE.get(p)
        if not st:
            return 0.0
        rem = float(st.get("cooldown_until", 0.0)) - time.time()
        return max(0.0, rem)


def get_llm_providers_status() -> list[dict[str, Any]]:
    """Return non-secret status metadata for every supported free LLM provider."""
    s = load_settings()
    now = time.time()
    out: list[dict[str, Any]] = []
    with _STATE_LOCK:
        snapshot = {k: dict(v) for k, v in _PROVIDER_RUNTIME_STATE.items()}

    for pid in SUPPORTED_LLM_PROVIDERS:
        meta = PROVIDER_CATALOG[pid]
        configured = s.is_provider_configured(pid)
        rt = snapshot.get(pid, {})
        cooldown_until = float(rt.get("cooldown_until", 0.0) or 0.0)
        rem = max(0, int(round(cooldown_until - now))) if cooldown_until > now else 0
        if not configured:
            status = "not_configured"
        elif rem > 0:
            status = "rate_limited"
        elif rt.get("status") == "rate_limited" and rem == 0:
            status = "ready"
        else:
            status = str(rt.get("status") or "ready")

        out.append(
            {
                "id": pid,
                "label": meta["label"],
                "env_key": meta["env_key"],
                "model_env": meta["model_env"],
                "configured": configured,
                "is_active": s.llm_provider == pid,
                "active_model": s.provider_default_model(pid),
                "models": s.provider_models(pid),
                "status": status,
                "cooldown_remaining_s": rem,
                "last_error": str(rt.get("last_error") or ""),
                "signup_url": meta["signup_url"],
                "free_tier_note": meta["free_tier_note"],
            }
        )
    return out


def set_active_llm_provider(
    provider: str,
    *,
    model: str | None = None,
    api_key: str | None = None,
    auto_failover: bool | None = None,
) -> dict[str, Any]:
    """Update active LLM provider/model (and optional session API key) in process env."""
    import os

    pid = normalize_provider_name(provider)
    meta = PROVIDER_CATALOG[pid]
    os.environ["LLM_PROVIDER"] = pid
    if model and model.strip():
        os.environ[meta["model_env"]] = model.strip()
    if api_key is not None and api_key.strip():
        os.environ[meta["env_key"]] = api_key.strip()
        clear_provider_cooldown(pid)
    else:
        clear_provider_cooldown(pid)
    if auto_failover is not None:
        os.environ["AUTO_LLM_FAILOVER"] = "true" if auto_failover else "false"

    s = load_settings()
    return {
        "provider": pid,
        "label": meta["label"],
        "model": s.provider_default_model(pid),
        "configured": s.is_provider_configured(pid),
        "auto_failover": s.auto_llm_failover,
    }


def get_embedder():
    """Load Sentence-BERT once and reuse the singleton instance across the process."""
    global _EMBEDDER_INSTANCE, _EMBEDDER_MODEL_NAME
    s = load_settings()
    with _EMBEDDER_LOCK:
        if _EMBEDDER_INSTANCE is not None and _EMBEDDER_MODEL_NAME == s.embed_model:
            return _EMBEDDER_INSTANCE

        from sentence_transformers import SentenceTransformer  # type: ignore

        logger.info("Loading embedding model '%s' on CPU...", s.embed_model)
        model = SentenceTransformer(s.embed_model, device="cpu")
        dim = model.get_sentence_embedding_dimension()
        if dim != s.embed_dim:
            raise ValueError(
                f"Embedding dimension mismatch: '{s.embed_model}' produces {dim}-d vectors, "
                f"but EMBED_DIM is configured as {s.embed_dim}."
            )
        _EMBEDDER_INSTANCE = model
        _EMBEDDER_MODEL_NAME = s.embed_model
        return _EMBEDDER_INSTANCE


def embed(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    """Generate L2-normalized 768-d embeddings in batches and verify dimensions."""
    if not texts:
        return []
    s = load_settings()
    model = get_embedder()
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    out = [vec.tolist() if hasattr(vec, "tolist") else list(vec) for vec in vectors]
    for vec in out:
        if len(vec) != s.embed_dim:
            raise ValueError(
                f"Expected {s.embed_dim}-d embedding vector, got {len(vec)}-d. "
                "Do not change EMBED_MODEL without migrating the Pinecone index."
            )
    return out


def get_index():
    """Return a cached Pinecone Index client and verify dimension compatibility."""
    global _INDEX_INSTANCE, _INDEX_KEY
    s = load_settings()
    if _is_placeholder(s.pinecone_api_key) or _is_placeholder(s.pinecone_host):
        raise PermanentAPIError("Pinecone credentials (PINECONE_API_KEY, PINECONE_HOST) are not configured in .env.")

    key_tuple = (s.pinecone_api_key, s.pinecone_host, s.pinecone_index)
    with _PINECONE_LOCK:
        if _INDEX_INSTANCE is not None and _INDEX_KEY == key_tuple:
            return _INDEX_INSTANCE

        from pinecone import Pinecone  # type: ignore

        pc = Pinecone(api_key=s.pinecone_api_key)
        idx = pc.Index(host=s.pinecone_host)
        _INDEX_INSTANCE = idx
        _INDEX_KEY = key_tuple
        return _INDEX_INSTANCE


def verify_index_compatibility(index: Any | None = None) -> dict[str, Any]:
    """Check Pinecone index connectivity and verify both dimension (768) and similarity metric (cosine)."""
    s = load_settings()
    idx = index or get_index()
    stats = with_retry(lambda: idx.describe_index_stats(), operation="pinecone.describe_index_stats")
    dim = getattr(stats, "dimension", None)
    expected_dim = s.embed_dim or 768
    if dim is not None and (int(dim) != expected_dim or int(dim) != 768):
        raise ValueError(
            f"Pinecone index dimension ({dim}) does not match required 768-d embedding dimension (configured {expected_dim}). "
            "Use migrate_pinecone.py or restore the matching 768-d embedding model."
        )

    metric = getattr(stats, "metric", None) or getattr(idx, "metric", None)
    if metric is None and index is None and s.pinecone_api_key and s.pinecone_index:
        try:
            from pinecone import Pinecone  # type: ignore

            pc = Pinecone(api_key=s.pinecone_api_key)
            desc = pc.describe_index(s.pinecone_index)
            metric = getattr(desc, "metric", None)
        except Exception as exc:
            logger.debug("Optional Pinecone metric lookup via describe_index skipped: %s", redact_secrets(str(exc)))

    metric_verified = metric is not None
    if metric is not None and str(metric).strip().lower() != "cosine":
        raise ValueError(
            f"Pinecone index metric ({metric}) is incompatible with AptitudeIQ; expected 'cosine'."
        )

    namespaces = getattr(stats, "namespaces", None) or {}
    ns_info = namespaces.get(s.pinecone_namespace)
    ns_count = getattr(ns_info, "vector_count", None)
    total_count = getattr(stats, "total_vector_count", 0) or 0
    return {
        "ok": True,
        "index": s.pinecone_index,
        "namespace": s.pinecone_namespace,
        "dimension": int(dim) if dim is not None else s.embed_dim,
        "metric": str(metric).lower() if metric is not None else "cosine",
        "metric_verified": metric_verified,
        "total_vectors": int(total_count),
        "namespace_vectors": int(ns_count if ns_count is not None else total_count),
    }


def get_groq_client():
    """Return a cached Groq client configured with timeout."""
    global _GROQ_INSTANCE, _GROQ_KEY
    s = load_settings()
    if _is_placeholder(s.groq_api_key):
        raise PermanentAPIError("GROQ_API_KEY is not configured in .env.")
    with _GROQ_LOCK:
        if _GROQ_INSTANCE is not None and _GROQ_KEY == s.groq_api_key:
            return _GROQ_INSTANCE

        from groq import Groq  # type: ignore

        _GROQ_INSTANCE = Groq(api_key=s.groq_api_key, timeout=float(s.llm_timeout_s))
        _GROQ_KEY = s.groq_api_key
        return _GROQ_INSTANCE


def _is_permanent_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    name = exc.__class__.__name__.lower()
    status = getattr(exc, "status_code", None)
    if status in (401, 403):
        return True
    if "authentication" in name or "permission" in name:
        return True
    return any(
        tok in msg
        for tok in ("invalid api key", "api key not valid", "unauthorized", "forbidden", "401", "403", "api_key")
    )


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None)
    if status == 429:
        return True
    return any(
        tok in msg
        for tok in (
            "rate limit",
            "rate_limit",
            "quota",
            "tokens per day",
            "requests per",
            "too many requests",
            "resource_exhausted",
            "429",
        )
    )


def _is_model_or_rate_error(exc: Exception) -> bool:
    if _is_rate_limit_error(exc):
        return True
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None)
    if status == 404:
        return True
    return any(
        tok in msg
        for tok in (
            "model_not_found",
            "decommissioned",
            "not found",
            "unavailable",
            "overloaded",
        )
    )


def with_retry(fn, *, operation: str = "api_call", max_retries: int | None = None, base_delay: float = 0.8):
    """Execute an external call with exponential backoff, never retrying permanent auth errors."""
    s = load_settings()
    retries = s.llm_max_retries if max_retries is None else max_retries
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if _is_permanent_auth_error(exc):
                logger.error("%s failed with authentication/permission error: %s", operation, redact_secrets(str(exc)))
                raise PermanentAPIError(
                    "Authentication failed. Please check your API key in .env."
                ) from exc
            if attempt >= retries:
                break
            delay = min(8.0, base_delay * (2**attempt))
            logger.warning("%s transient failure (attempt %d/%d): %s", operation, attempt + 1, retries + 1, redact_secrets(str(exc)))
            time.sleep(delay)
    assert last_exc is not None
    raise TransientAPIError(redact_secrets(str(last_exc))) from last_exc


def _wrap_openai_message(msg_dict: dict[str, Any]) -> SimpleNamespace:
    raw_tcs = msg_dict.get("tool_calls") or []
    tcs = []
    for tc in raw_tcs:
        fn = tc.get("function") or {}
        args = fn.get("arguments", "{}")
        if not isinstance(args, str):
            args = json.dumps(args)
        tcs.append(
            SimpleNamespace(
                id=str(tc.get("id") or f"call_{len(tcs) + 1}"),
                function=SimpleNamespace(name=str(fn.get("name") or ""), arguments=args),
            )
        )
    content = msg_dict.get("content")
    if isinstance(content, list):
        content = "".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return SimpleNamespace(content=content or "", tool_calls=tcs)


def _call_openai_compat_provider(
    provider: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None,
    temperature: float,
    max_tokens: int,
    api_key: str,
    timeout_s: int,
) -> SimpleNamespace:
    """Invoke Gemini, OpenRouter, or Mistral via OpenAI-compatible HTTP chat completions."""
    meta = PROVIDER_CATALOG[provider]
    url = meta["base_url"]
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "AptitudeIQ/2.0",
    }
    if provider == "openrouter":
        headers["HTTP-Referer"] = "http://127.0.0.1:8000"
        headers["X-Title"] = "AptitudeIQ"

    def _post(include_tools: bool) -> SimpleNamespace:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if include_tools and tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=float(timeout_s)) as resp:
                raw_json = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            raise _OpenAICompatHTTPError(
                redact_secrets(f"HTTP {exc.code}: {err_body or exc.reason}"),
                status_code=int(exc.code),
            ) from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"Connection failed for {meta['label']}: {exc.reason}") from exc

        choices = raw_json.get("choices") or []
        if not choices:
            raise RuntimeError(f"{meta['label']} returned an empty completion choices list.")
        msg_dict = choices[0].get("message") or {}
        return _wrap_openai_message(msg_dict)

    try:
        return _post(include_tools=bool(tools))
    except _OpenAICompatHTTPError as exc:
        # Some free community models reject tool definitions with HTTP 400/422; retry once without tools.
        if tools and exc.status_code in (400, 422) and any(
            tok in str(exc).lower() for tok in ("tool", "function", "schema", "unsupported")
        ):
            logger.info("%s/%s rejected tool schema; retrying completion without tool calling.", provider, model)
            return _post(include_tools=False)
        raise


def _invoke_provider_model(
    provider: str,
    model_name: str,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None,
    temperature: float,
    max_tokens: int,
    groq_client: Any | None,
    settings_obj: Any,
) -> Any:
    if provider == "groq":
        client = groq_client or get_groq_client()
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        resp = client.chat.completions.create(**kwargs)
        return resp.choices[0].message

    api_key = settings_obj.provider_api_key(provider)
    if _is_placeholder(api_key):
        meta = PROVIDER_CATALOG[provider]
        raise PermanentAPIError(f"{meta['label']} API key ({meta['env_key']}) is not configured.")
    return _call_openai_compat_provider(
        provider,
        model_name,
        messages,
        tools=tools,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=api_key,
        timeout_s=settings_obj.llm_timeout_s,
    )


def chat_completion_with_fallback(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    preferred_model: str | None = None,
    preferred_provider: str | None = None,
    allow_provider_failover: bool | None = None,
    temperature: float = 0.1,
    max_tokens: int = 1600,
    client: Any | None = None,
) -> LLMResponse:
    """Call LLM chat completions with model fallback and automatic cross-provider free failover."""
    s = load_settings()
    attempts = 0
    errors: list[str] = []
    failover_chain: list[str] = []
    saw_rate_limit = False
    last_rate_provider = ""
    last_rate_model = ""

    # Explicit client injection (used in offline unit tests with FakeGroqClient)
    if client is not None:
        candidates = s.all_candidate_models(preferred=preferred_model)
        for idx, model_name in enumerate(candidates):
            for retry in range(s.llm_max_retries + 1):
                attempts += 1
                try:
                    msg = _invoke_provider_model(
                        "groq",
                        model_name,
                        messages,
                        tools=tools,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        groq_client=client,
                        settings_obj=s,
                    )
                    notice = ""
                    if idx > 0:
                        if saw_rate_limit:
                            notice = f"{candidates[0]} reached its limit — automatically switched to {model_name}."
                        else:
                            notice = f"{candidates[0]} was unavailable — automatically switched to {model_name}."
                    return LLMResponse(
                        message=msg,
                        model_used=model_name,
                        attempts=attempts,
                        fallback_triggered=idx > 0,
                        provider_used="groq",
                        provider_switched=False,
                        failover_chain=[f"groq:{model_name}"],
                        rate_limited_providers=["Groq"] if (idx > 0 and saw_rate_limit) else [],
                        failover_notice=notice,
                    )
                except Exception as exc:
                    if _is_permanent_auth_error(exc):
                        raise PermanentAPIError(
                            "Groq API authentication failed. Verify GROQ_API_KEY in .env."
                        ) from exc
                    if _is_rate_limit_error(exc):
                        saw_rate_limit = True
                        last_rate_provider = "groq"
                        last_rate_model = model_name
                    err_summary = f"groq/{model_name}: {redact_secrets(str(exc))}"
                    errors.append(err_summary)
                    logger.warning("Groq call failed (%s)", err_summary)
                    if _is_model_or_rate_error(exc):
                        break
                    if retry < s.llm_max_retries:
                        time.sleep(min(6.0, 0.8 * (2**retry)))
        if saw_rate_limit:
            raise RateLimitExceededError(
                "All Groq fallback models hit rate limits. Switch to another free LLM provider (Gemini, OpenRouter, or Mistral) to continue.",
                provider=last_rate_provider,
                model=last_rate_model,
            )
        raise TransientAPIError(
            "All configured Groq models are currently unavailable or rate-limited. "
            f"Details: {'; '.join(errors[-3:])}"
        )

    use_failover = s.auto_llm_failover if allow_provider_failover is None else bool(allow_provider_failover)
    providers_to_try = s.candidate_providers(
        preferred_provider=preferred_provider,
        include_unconfigured=False,
        allow_failover=use_failover,
    )

    if not providers_to_try:
        target = normalize_provider_name(preferred_provider or s.llm_provider)
        meta = PROVIDER_CATALOG[target]
        if preferred_provider and not use_failover:
            raise PermanentAPIError(
                f"{meta['label']} API key ({meta['env_key']}) is not configured. Add it in Secrets or .env."
            )
        raise PermanentAPIError(
            "No LLM API keys are configured. Add GROQ_API_KEY (or GEMINI_API_KEY, OPENROUTER_API_KEY, or MISTRAL_API_KEY) in Secrets or .env."
        )

    rate_limited_labels: list[str] = []
    # During automatic failover, prefer providers not currently in active cooldown
    intended_primary = normalize_provider_name(preferred_provider or s.llm_provider)
    if use_failover and len(providers_to_try) > 1:
        ready_first = [p for p in providers_to_try if _is_provider_in_cooldown(p) <= 0.0]
        cooled = [p for p in providers_to_try if _is_provider_in_cooldown(p) > 0.0]
        if preferred_provider:
            explicit = normalize_provider_name(preferred_provider)
            if explicit in cooled:
                # Honor user's explicit pick first even if previously cooled down
                cooled = [p for p in cooled if p != explicit]
                ready_first = [explicit] + [p for p in ready_first if p != explicit]
        elif intended_primary in cooled:
            rate_limited_labels.append(str(PROVIDER_CATALOG[intended_primary]["label"]))
        providers_to_try = ready_first + cooled

    auth_errors: list[str] = []
    for prov_idx, provider in enumerate(providers_to_try):
        model_pref = preferred_model if prov_idx == 0 else None
        candidates = s.provider_models(provider, preferred_model=model_pref)
        provider_label = PROVIDER_CATALOG[provider]["label"]
        provider_rate_limited = False

        for mod_idx, model_name in enumerate(candidates):
            for retry in range(s.llm_max_retries + 1):
                attempts += 1
                failover_chain.append(f"{provider}:{model_name}")
                try:
                    msg = _invoke_provider_model(
                        provider,
                        model_name,
                        messages,
                        tools=tools,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        groq_client=None,
                        settings_obj=s,
                    )
                    _record_provider_status(provider, "ready")
                    switched_provider = prov_idx > 0 or provider != intended_primary
                    notice = ""
                    if rate_limited_labels and (switched_provider or mod_idx > 0):
                        notice = (
                            f"{', '.join(rate_limited_labels)} reached its limit — "
                            f"automatically switched to {provider_label} ({model_name})."
                        )
                    elif switched_provider:
                        from_lbl = PROVIDER_CATALOG.get(intended_primary, {}).get("label", intended_primary)
                        notice = f"{from_lbl} was unavailable — automatically switched to {provider_label} ({model_name})."
                    elif mod_idx > 0:
                        notice = (
                            f"{candidates[0]} reached its limit or was unavailable — "
                            f"automatically switched to {model_name}."
                        )
                    return LLMResponse(
                        message=msg,
                        model_used=model_name,
                        attempts=attempts,
                        fallback_triggered=(prov_idx > 0 or mod_idx > 0 or provider != intended_primary),
                        provider_used=provider,
                        provider_switched=switched_provider,
                        failover_chain=failover_chain,
                        rate_limited_providers=list(rate_limited_labels),
                        failover_notice=notice,
                    )
                except Exception as exc:
                    if _is_permanent_auth_error(exc):
                        err_msg = f"{provider_label} API authentication failed. Verify {PROVIDER_CATALOG[provider]['env_key']}."
                        _record_provider_status(provider, "auth_error", error=err_msg)
                        auth_errors.append(err_msg)
                        logger.error("%s auth failed: %s", provider, redact_secrets(str(exc)))
                        break

                    if _is_rate_limit_error(exc):
                        saw_rate_limit = True
                        provider_rate_limited = True
                        last_rate_provider = provider
                        last_rate_model = model_name
                        if provider_label not in rate_limited_labels:
                            rate_limited_labels.append(str(provider_label))

                    err_summary = f"{provider}/{model_name}: {redact_secrets(str(exc))}"
                    errors.append(err_summary)
                    logger.warning("LLM call failed (%s)", err_summary)

                    if _is_model_or_rate_error(exc):
                        break
                    if retry < s.llm_max_retries:
                        time.sleep(min(6.0, 0.8 * (2**retry)))
            if auth_errors and auth_errors[-1].startswith(provider_label):
                break

        if provider_rate_limited:
            _record_provider_status(
                provider,
                "rate_limited",
                error=f"{provider_label} hit rate/quota limit.",
                cooldown_s=180.0,
            )

    if auth_errors and not errors and not saw_rate_limit:
        raise PermanentAPIError("; ".join(auth_errors))

    if saw_rate_limit:
        failed_label = PROVIDER_CATALOG.get(last_rate_provider, {}).get("label", last_rate_provider or "LLM")
        raise RateLimitExceededError(
            f"{failed_label} reached its rate or token limit. Trying or switch to another free LLM provider (Gemini, OpenRouter, or Mistral).",
            provider=last_rate_provider or "groq",
            model=last_rate_model,
        )

    raise TransientAPIError(
        "All configured LLM providers are currently unavailable. "
        f"Details: {'; '.join((errors or auth_errors)[-3:])}"
    )


def get_llm_model() -> str:
    """Return the active primary LLM model name configured."""
    s = load_settings()
    return s.provider_default_model(s.llm_provider)


def test_pinecone_connection() -> dict[str, Any]:
    """Run a live health check on Pinecone without leaking credentials."""
    try:
        info = verify_index_compatibility()
        return {"ok": True, "details": info}
    except Exception as exc:
        return {"ok": False, "error": redact_secrets(str(exc))}


def test_llm_provider_connection(provider: str, model: str | None = None) -> dict[str, Any]:
    """Verify connectivity for a specific LLM provider without failing over to other providers."""
    pid = normalize_provider_name(provider)
    try:
        resp = chat_completion_with_fallback(
            messages=[{"role": "user", "content": "Reply with OK"}],
            preferred_provider=pid,
            preferred_model=model,
            allow_provider_failover=False,
            max_tokens=8,
            temperature=0.0,
        )
        return {
            "ok": True,
            "provider": resp.provider_used,
            "model": resp.model_used,
            "fallback": resp.fallback_triggered,
        }
    except Exception as exc:
        return {
            "ok": False,
            "provider": pid,
            "error": redact_secrets(str(exc)),
            "rate_limited": isinstance(exc, RateLimitExceededError),
        }


def test_groq_connection() -> dict[str, Any]:
    """Verify Groq API connectivity with a minimal request."""
    return test_llm_provider_connection("groq")
