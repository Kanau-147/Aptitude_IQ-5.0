"""Security, input validation, upload sanitization, and admin authentication."""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from pathlib import Path

from core.config import settings
from core.logging_utils import redact_secrets

MIN_QUESTION_CHARS = 8
MAX_QUESTION_CHARS = 3000

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WORD_RE = re.compile(r"[A-Za-z]{2,}|[0-9]+")

_DANGEROUS_PATTERNS = [
    re.compile(r"__import__\s*\(", re.IGNORECASE),
    re.compile(r"\b(?:os\.system|os\.popen|subprocess\.|eval\s*\(|exec\s*\()", re.IGNORECASE),
    re.compile(r"\b(?:DROP\s+TABLE|DELETE\s+FROM|UNION\s+ALL\s+SELECT|;\s*SHUTDOWN)\b", re.IGNORECASE),
    re.compile(r"<\s*script\b", re.IGNORECASE),
    re.compile(r"\$\([^)]+\)|`[^`]+`"),
]

_MAGIC_HEADERS: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
}


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    cleaned: str = ""
    error: str = ""


def validate_question(raw_question: str | None) -> ValidationResult:
    """Validate and normalize a student's question before retrieval or LLM calls."""
    if raw_question is None:
        return ValidationResult(False, error="Please enter a question before submitting.")

    if not isinstance(raw_question, str):
        return ValidationResult(False, error="Question must be plain text.")

    if "\x00" in raw_question or _CONTROL_CHAR_RE.search(raw_question):
        return ValidationResult(
            False,
            error="Input contains unsupported control characters. Please paste plain text only.",
        )

    cleaned = " ".join(raw_question.strip().split())
    if not cleaned:
        return ValidationResult(False, error="Your question is empty. Please type or paste a complete question.")

    if len(cleaned) < MIN_QUESTION_CHARS:
        return ValidationResult(
            False,
            error=f"Question is too short ({len(cleaned)} characters). Please provide at least {MIN_QUESTION_CHARS} characters.",
        )

    if len(cleaned) > MAX_QUESTION_CHARS:
        return ValidationResult(
            False,
            error=f"Question is too long ({len(cleaned)} characters). Maximum allowed length is {MAX_QUESTION_CHARS} characters.",
        )

    if not _WORD_RE.search(cleaned) or not any(ch.isalpha() for ch in cleaned):
        return ValidationResult(
            False,
            error="Please enter a readable mathematical or aptitude question containing words.",
        )

    for pat in _DANGEROUS_PATTERNS:
        if pat.search(cleaned):
            return ValidationResult(
                False,
                error="Input was rejected because it contains disallowed code or command syntax.",
            )

    return ValidationResult(True, cleaned=cleaned)


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters from an uploaded filename."""
    base = Path(filename.replace("\\", "/")).name
    safe = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" .")
    return safe or "uploaded_file"


def validate_uploaded_file(
    filename: str,
    data: bytes,
    allowed_extensions: set[str] | frozenset[str],
    max_bytes: int | None = None,
) -> tuple[bool, str, str]:
    """Validate an uploaded file's name, size, extension, and magic signature.

    Returns (ok, sanitized_name, error_message).
    """
    if not filename:
        return False, "", "Missing file name."
    if ".." in Path(filename.replace("\\", "/")).parts:
        return False, "", "Invalid file path."

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed = {e.lower() for e in allowed_extensions}
    if ext not in allowed:
        return False, safe_name, f"Unsupported file type '{ext or 'unknown'}'. Allowed: {', '.join(sorted(allowed))}."

    if not data:
        return False, safe_name, f"'{safe_name}' is empty (0 bytes)."

    limit = max_bytes if max_bytes is not None else settings.max_upload_bytes
    if len(data) > limit:
        mb = limit / (1024 * 1024)
        return False, safe_name, f"'{safe_name}' exceeds the {mb:.0f} MB upload size limit."

    expected_magic = _MAGIC_HEADERS.get(ext)
    if expected_magic:
        head = data[:16]
        if not any(head.startswith(sig) for sig in expected_magic):
            return False, safe_name, f"'{safe_name}' appears corrupted or does not match a valid {ext} file header."
    else:
        # Text / Markdown sanity check: reject binary payloads with NUL bytes
        if b"\x00" in data[:4096]:
            return False, safe_name, f"'{safe_name}' contains binary data and cannot be parsed as text."
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                data.decode("latin-1")
            except UnicodeDecodeError:
                return False, safe_name, f"'{safe_name}' has an unsupported character encoding."

    return True, safe_name, ""


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Create a salted scrypt hash formatted as `scrypt:<salt_hex>:<hash_hex>`."""
    salt_bytes = salt or hashlib.sha256(password.encode("utf-8")).digest()[:16]
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)
    return f"scrypt:{salt_bytes.hex()}:{digest.hex()}"


def verify_admin_password(candidate: str, configured: str | None = None) -> tuple[bool, str]:
    """Verify an admin password in constant time.

    CRITICAL SECURITY POLICY:
    If ADMIN_PASSWORD is not configured (empty), administrative mutations are
    DISABLED rather than silently allowing unrestricted access.
    """
    expected = (configured if configured is not None else settings.admin_password).strip()
    if not expected:
        return (
            False,
            "Administrative actions are disabled because ADMIN_PASSWORD is not configured in .env.",
        )

    if not candidate:
        return False, "Please enter the administrator password."

    if expected.startswith("scrypt:"):
        try:
            _, salt_hex, hash_hex = expected.split(":", 2)
            salt_bytes = bytes.fromhex(salt_hex)
            expected_digest = bytes.fromhex(hash_hex)
            actual_digest = hashlib.scrypt(
                candidate.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=len(expected_digest)
            )
            if hmac.compare_digest(actual_digest, expected_digest):
                return True, ""
            return False, "Incorrect administrator password."
        except Exception:
            return False, "Invalid stored administrator password hash format."

    if hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8")):
        return True, ""
    return False, "Incorrect administrator password."


def safe_user_error(exc: Exception, prefix: str = "Operation failed") -> str:
    """Convert an internal exception into a safe, concise user-facing message without stack traces."""
    raw = redact_secrets(str(exc)).strip()
    first_line = raw.splitlines()[0] if raw else exc.__class__.__name__
    if len(first_line) > 220:
        first_line = first_line[:217] + "..."
    return f"{prefix}: {first_line}"
