"""Email + password authentication, salted scrypt hashing, sessions, and LLM account formalities."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from core.config import load_settings
from core.student_db import create_or_get_student, init_db

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
CURRENT_TERMS_VERSION = "2026-01"


def _resolve_db_path(db_path: Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else load_settings().db_path


@contextmanager
def _connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    init_db(db_path)
    target = _resolve_db_path(db_path)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def normalize_email(raw_email: str) -> str:
    return (raw_email or "").strip().lower()


def validate_email_address(raw_email: str) -> tuple[bool, str, str]:
    email = normalize_email(raw_email)
    if not email:
        return False, "", "Please enter your email address."
    if len(email) > 120 or not _EMAIL_RE.match(email):
        return False, "", "Please enter a valid email address (e.g. learner@example.com)."
    return True, email, ""


def validate_password_strength(password: str) -> tuple[bool, str]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password cannot exceed 128 characters."
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() or not ch.isalnum() for ch in password):
        return False, "Password must include at least one letter and one number or symbol."
    return True, ""


def hash_secret_scrypt(secret_text: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(secret_text.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt:{salt.hex()}:{digest.hex()}"


def verify_secret_scrypt(candidate: str, stored_hash: str) -> bool:
    if not candidate or not stored_hash or not stored_hash.startswith("scrypt:"):
        return False
    try:
        _, salt_hex, hash_hex = stored_hash.split(":", 2)
        salt_bytes = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(
            candidate.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _hash_session_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def _safe_account_dict(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    return {
        "account_id": str(d.get("account_id") or ""),
        "email": str(d.get("email") or ""),
        "full_name": str(d.get("full_name") or ""),
        "student_id": str(d.get("student_id") or ""),
        "target_exam": str(d.get("target_exam") or "Placement Aptitude"),
        "role": str(d.get("role") or "student"),
        "accepted_terms": bool(d.get("accepted_terms")),
        "accepted_privacy": bool(d.get("accepted_privacy")),
        "accepted_honor_code": bool(d.get("accepted_honor_code")),
        "marketing_opt_in": bool(d.get("marketing_opt_in")),
        "terms_version": str(d.get("terms_version") or CURRENT_TERMS_VERSION),
        "email_verified": bool(d.get("email_verified")),
        "has_recovery_pin": bool(d.get("recovery_pin_hash")),
        "created_at": str(d.get("created_at") or ""),
        "last_login_at": str(d.get("last_login_at") or ""),
    }


def _issue_session(conn: sqlite3.Connection, account_id: str, *, remember_me: bool = True) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    now_dt = datetime.now()
    ttl = timedelta(days=30) if remember_me else timedelta(hours=24)
    expires_at = (now_dt + ttl).strftime("%Y-%m-%d %H:%M:%S")
    created_at = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO auth_sessions(token_hash, account_id, remember_me, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (token_hash, account_id, 1 if remember_me else 0, expires_at, created_at),
    )
    return raw_token, expires_at


def register_account(
    *,
    email: str,
    full_name: str,
    password: str,
    confirm_password: str | None = None,
    target_exam: str = "Placement Aptitude",
    accepted_terms: bool = False,
    accepted_privacy: bool = False,
    accepted_honor_code: bool = False,
    marketing_opt_in: bool = False,
    recovery_pin: str = "",
    remember_me: bool = True,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Create a new email-authenticated learner account enforcing standard LLM formalities."""
    ok_email, clean_email, err_email = validate_email_address(email)
    if not ok_email:
        raise ValueError(err_email)

    clean_name = " ".join((full_name or "").strip().split())
    if len(clean_name) < 2:
        raise ValueError("Please enter your full name (at least 2 characters).")
    clean_name = clean_name[:80]

    ok_pw, err_pw = validate_password_strength(password)
    if not ok_pw:
        raise ValueError(err_pw)

    if confirm_password is not None and password != confirm_password:
        raise ValueError("Passwords do not match.")

    if not accepted_terms:
        raise ValueError("You must accept the Terms of Service to create an account.")
    if not accepted_privacy:
        raise ValueError("You must acknowledge the Privacy & AI Data Notice to create an account.")

    clean_pin = (recovery_pin or "").strip()
    if clean_pin and len(clean_pin) < 4:
        raise ValueError("Optional recovery code must be at least 4 characters.")

    account_id = f"acct-{uuid.uuid4().hex[:12]}"
    email_slug = re.sub(r"[^a-z0-9]+", "-", clean_email.split("@", 1)[0]).strip("-")[:20] or "learner"
    student_id = f"{email_slug}-{uuid.uuid4().hex[:6]}"
    clean_goal = (target_exam or "Placement Aptitude").strip()[:120]

    # Provision the linked student profile first
    create_or_get_student(student_id, display_name=clean_name, current_goal=clean_goal, db_path=db_path)

    pw_hash = hash_secret_scrypt(password)
    pin_hash = hash_secret_scrypt(clean_pin) if clean_pin else ""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with _connect(db_path) as conn:
        existing = conn.execute("SELECT account_id FROM user_accounts WHERE email = ?", (clean_email,)).fetchone()
        if existing is not None:
            raise ValueError("An account with this email already exists. Please sign in instead.")

        conn.execute("UPDATE students SET email = ? WHERE student_id = ?", (clean_email, student_id))
        conn.execute(
            """
            INSERT INTO user_accounts(
                account_id, email, full_name, student_id, password_hash, recovery_pin_hash,
                target_exam, role, accepted_terms, accepted_privacy, accepted_honor_code,
                marketing_opt_in, terms_version, email_verified, created_at, last_login_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'student', ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                account_id,
                clean_email,
                clean_name,
                student_id,
                pw_hash,
                pin_hash,
                clean_goal,
                1 if accepted_terms else 0,
                1 if accepted_privacy else 0,
                1 if accepted_honor_code else 0,
                1 if marketing_opt_in else 0,
                CURRENT_TERMS_VERSION,
                now,
                now,
            ),
        )
        token, expires_at = _issue_session(conn, account_id, remember_me=remember_me)
        row = conn.execute("SELECT * FROM user_accounts WHERE account_id = ?", (account_id,)).fetchone()

    return {
        "account": _safe_account_dict(row),
        "session_token": token,
        "expires_at": expires_at,
    }


def login_account(
    *,
    email: str,
    password: str,
    remember_me: bool = True,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Authenticate an account by email and password and issue a session token."""
    ok_email, clean_email, err_email = validate_email_address(email)
    if not ok_email:
        raise ValueError(err_email)
    if not password:
        raise ValueError("Please enter your password.")

    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM user_accounts WHERE email = ?", (clean_email,)).fetchone()
        if row is None:
            raise ValueError(
                f"No account found for {clean_email} on this device yet. Click 'Sign up' to create your account first."
            )
        if not verify_secret_scrypt(password, str(row["password_hash"])):
            raise ValueError("Incorrect password for this account. Try again or use 'Forgot password?'.")

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE user_accounts SET last_login_at = ? WHERE account_id = ?", (now, row["account_id"]))
        create_or_get_student(
            str(row["student_id"]),
            display_name=str(row["full_name"]),
            current_goal=str(row["target_exam"]),
            db_path=db_path,
        )
        token, expires_at = _issue_session(conn, str(row["account_id"]), remember_me=remember_me)
        updated = conn.execute("SELECT * FROM user_accounts WHERE account_id = ?", (row["account_id"],)).fetchone()

    return {
        "account": _safe_account_dict(updated),
        "session_token": token,
        "expires_at": expires_at,
    }


def get_account_by_session(session_token: str, *, db_path: Path | None = None) -> dict[str, Any] | None:
    """Resolve an active, unexpired session token to a sanitized account dictionary."""
    tok = (session_token or "").strip()
    if not tok:
        return None
    tok_hash = _hash_session_token(tok)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM auth_sessions s
            JOIN user_accounts u ON u.account_id = s.account_id
            WHERE s.token_hash = ?
            """,
            (tok_hash,),
        ).fetchone()
        if row is None:
            return None
        if str(row["expires_at"]) < now:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (tok_hash,))
            return None
        return _safe_account_dict(row)


def logout_session(session_token: str, *, db_path: Path | None = None) -> bool:
    tok = (session_token or "").strip()
    if not tok:
        return False
    tok_hash = _hash_session_token(tok)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (tok_hash,))
        return cur.rowcount > 0


def reset_password_with_recovery_pin(
    *,
    email: str,
    recovery_pin: str,
    new_password: str,
    confirm_password: str | None = None,
    db_path: Path | None = None,
) -> bool:
    """Reset password locally using the account's recovery PIN and revoke older sessions."""
    ok_email, clean_email, err_email = validate_email_address(email)
    if not ok_email:
        raise ValueError(err_email)
    if not (recovery_pin or "").strip():
        raise ValueError("Please enter your account recovery code.")
    ok_pw, err_pw = validate_password_strength(new_password)
    if not ok_pw:
        raise ValueError(err_pw)
    if confirm_password is not None and new_password != confirm_password:
        raise ValueError("New passwords do not match.")

    with _connect(db_path) as conn:
        row = conn.execute("SELECT account_id, recovery_pin_hash FROM user_accounts WHERE email = ?", (clean_email,)).fetchone()
        if row is None:
            raise ValueError("No account found for that email address.")
        pin_hash = str(row["recovery_pin_hash"] or "")
        if not pin_hash:
            raise ValueError("No recovery code was configured for this local account.")
        if not verify_secret_scrypt(recovery_pin.strip(), pin_hash):
            raise ValueError("Incorrect recovery code.")

        new_hash = hash_secret_scrypt(new_password)
        conn.execute(
            "UPDATE user_accounts SET password_hash = ? WHERE account_id = ?",
            (new_hash, row["account_id"]),
        )
        conn.execute("DELETE FROM auth_sessions WHERE account_id = ?", (row["account_id"],))
        return True


def update_account_preferences(
    account_id: str,
    *,
    full_name: str | None = None,
    target_exam: str | None = None,
    marketing_opt_in: bool | None = None,
    accepted_honor_code: bool | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM user_accounts WHERE account_id = ?", (account_id,)).fetchone()
        if row is None:
            raise ValueError("Account not found.")
        new_name = (" ".join(full_name.strip().split())[:80] if full_name and full_name.strip() else str(row["full_name"]))
        new_exam = (target_exam.strip()[:120] if target_exam and target_exam.strip() else str(row["target_exam"]))
        new_mkt = int(row["marketing_opt_in"]) if marketing_opt_in is None else (1 if marketing_opt_in else 0)
        new_honor = int(row["accepted_honor_code"]) if accepted_honor_code is None else (1 if accepted_honor_code else 0)

        conn.execute(
            """
            UPDATE user_accounts
            SET full_name = ?, target_exam = ?, marketing_opt_in = ?, accepted_honor_code = ?
            WHERE account_id = ?
            """,
            (new_name, new_exam, new_mkt, new_honor, account_id),
        )
        conn.execute(
            "UPDATE students SET display_name = ?, current_goal = ? WHERE student_id = ?",
            (new_name, new_exam, row["student_id"]),
        )
        updated = conn.execute("SELECT * FROM user_accounts WHERE account_id = ?", (account_id,)).fetchone()
        return _safe_account_dict(updated)
