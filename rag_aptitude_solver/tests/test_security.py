"""Unit tests for core/security.py (admin auth, upload checks, secret redaction)."""
from __future__ import annotations

import unittest

import tests.mocks  # noqa: F401
from core.logging_utils import redact_secrets
from core.security import (
    hash_password,
    safe_user_error,
    validate_uploaded_file,
    verify_admin_password,
)


class TestSecurity(unittest.TestCase):
    def test_admin_auth_fails_closed_when_unset(self):
        ok, msg = verify_admin_password("anything", configured="")
        self.assertFalse(ok)
        self.assertIn("disabled", msg.lower())

    def test_admin_auth_plain_and_scrypt_hash(self):
        ok_good, _ = verify_admin_password("secret-pass-123", configured="secret-pass-123")
        ok_bad, _ = verify_admin_password("wrong", configured="secret-pass-123")
        self.assertTrue(ok_good)
        self.assertFalse(ok_bad)

        hashed = hash_password("teacher-admin-99")
        self.assertTrue(hashed.startswith("scrypt:"))
        self.assertTrue(verify_admin_password("teacher-admin-99", configured=hashed)[0])
        self.assertFalse(verify_admin_password("wrong", configured=hashed)[0])

    def test_upload_validation(self):
        # Unsupported extension
        ok, _, err = validate_uploaded_file("malware.py", b"print(1)", {".pdf", ".md"})
        self.assertFalse(ok)
        self.assertIn("Unsupported", err)

        # Path traversal blocked
        ok_trav, _, _ = validate_uploaded_file("../../etc/passwd.txt", b"hello", {".txt"})
        self.assertFalse(ok_trav)

        # Oversized upload
        ok_big, _, err_big = validate_uploaded_file("notes.txt", b"a" * 200, {".txt"}, max_bytes=100)
        self.assertFalse(ok_big)
        self.assertIn("exceeds", err_big)

        # Corrupted PDF magic header
        ok_pdf, _, err_pdf = validate_uploaded_file("fake.pdf", b"NOT_A_PDF", {".pdf"})
        self.assertFalse(ok_pdf)
        self.assertIn("corrupted", err_pdf.lower())

        # Valid PNG header
        ok_png, safe_name, _ = validate_uploaded_file("my question.png", b"\x89PNG\r\n\x1a\nxxxx", {".png"})
        self.assertTrue(ok_png)
        self.assertEqual(safe_name, "my question.png")

    def test_secret_redaction_and_safe_error(self):
        raw = "Connection error with key pcsk_AbCdEf123456 and gsk_ZyXwVu987654"
        masked = redact_secrets(raw)
        self.assertNotIn("pcsk_AbCdEf123456", masked)
        self.assertNotIn("gsk_ZyXwVu987654", masked)
        self.assertIn("[REDACTED]", masked)

        msg = safe_user_error(RuntimeError("Bearer secret_token_xyz\nTraceback line 2"), "API failed")
        self.assertNotIn("secret_token_xyz", msg)
        self.assertNotIn("Traceback line 2", msg)


if __name__ == "__main__":
    unittest.main()
