"""Structured application logging with automatic secret redaction."""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from core.config import load_settings, settings

_SECRET_PATTERNS = [
    re.compile(r"(pcsk_[A-Za-z0-9_\-]+)"),
    re.compile(r"(gsk_[A-Za-z0-9_\-]+)"),
    re.compile(r"(AIza[0-9A-Za-z_\-]{10,})"),
    re.compile(r"(sk-[A-Za-z0-9_\-]+)"),
    re.compile(r"(csk-[A-Za-z0-9_\-]+)"),
    re.compile(r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE),
    re.compile(
        r"((?:PINECONE_API_KEY|GROQ_API_KEY|GEMINI_API_KEY|OPENROUTER_API_KEY|MISTRAL_API_KEY|ADMIN_PASSWORD)\s*=\s*)([^\s,;]+)",
        re.IGNORECASE,
    ),
]


def redact_secrets(text: str) -> str:
    """Scrub known API token formats and configured secrets from log/error text."""
    if not text:
        return ""
    cleaned = str(text)
    s = load_settings()
    for secret in (
        s.pinecone_api_key,
        s.groq_api_key,
        s.gemini_api_key,
        s.openrouter_api_key,
        s.mistral_api_key,
        s.admin_password,
    ):
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    for pat in _SECRET_PATTERNS:
        if pat.groups == 2:
            cleaned = pat.sub(r"\1[REDACTED]", cleaned)
        else:
            cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


class _RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = tuple(
                redact_secrets(a) if isinstance(a, str) else a
                for a in record.args
            )
        return True


def get_logger(name: str = "rag_aptitude_solver") -> logging.Logger:
    """Return a configured logger writing structured entries with secret redaction."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    level = getattr(logging, settings.log_level, logging.INFO)
    logger.setLevel(level)
    logger.propagate = False

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    redactor = _RedactingFilter()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    stream_handler.addFilter(redactor)
    logger.addHandler(stream_handler)

    try:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            settings.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        file_handler.addFilter(redactor)
        logger.addHandler(file_handler)
    except OSError:
        # Read-only filesystem fallback: console handler remains active.
        pass

    return logger
