"""Unit tests for Email Authentication, LLM Formalities, and Session Security (`core/auth.py`)."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.auth import (
    CURRENT_TERMS_VERSION,
    get_account_by_session,
    hash_secret_scrypt,
    login_account,
    logout_session,
    register_account,
    reset_password_with_recovery_pin,
    update_account_preferences,
    validate_email_address,
    validate_password_strength,
    verify_secret_scrypt,
)
from core.student_db import get_student


class TestEmailAuthAndFormalities(unittest.TestCase):
    def test_email_and_password_validation_and_salted_scrypt(self):
        self.assertFalse(validate_email_address("not-an-email")[0])
        ok_em, norm_em, _ = validate_email_address("  Student.One@Example.COM ")
        self.assertTrue(ok_em)
        self.assertEqual(norm_em, "student.one@example.com")

        self.assertFalse(validate_password_strength("short1")[0])
        self.assertFalse(validate_password_strength("onlyletters")[0])
        self.assertTrue(validate_password_strength("StrongPass9")[0])

        h1 = hash_secret_scrypt("StrongPass9")
        h2 = hash_secret_scrypt("StrongPass9")
        self.assertNotEqual(h1, h2)  # random 16-byte per-user salt
        self.assertTrue(verify_secret_scrypt("StrongPass9", h1))
        self.assertFalse(verify_secret_scrypt("WrongPass9", h1))

    def test_register_formalities_login_session_reset_and_logout(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "auth_test.db"

            # Mandatory Terms of Service & Privacy Notice checks
            with self.assertRaises(ValueError):
                register_account(
                    email="alex@example.com",
                    full_name="Alex Rao",
                    password="Password123!",
                    confirm_password="Password123!",
                    accepted_terms=False,
                    accepted_privacy=True,
                    db_path=dbp,
                )

            with self.assertRaises(ValueError):
                register_account(
                    email="alex@example.com",
                    full_name="Alex Rao",
                    password="Password123!",
                    confirm_password="Password123!",
                    accepted_terms=True,
                    accepted_privacy=False,
                    db_path=dbp,
                )

            # Successful registration creates linked learner profile + session
            reg = register_account(
                email="Alex@Example.com",
                full_name="Alex Rao",
                password="Password123!",
                confirm_password="Password123!",
                target_exam="GATE Quantitative",
                accepted_terms=True,
                accepted_privacy=True,
                accepted_honor_code=True,
                marketing_opt_in=False,
                recovery_pin="4829",
                remember_me=True,
                db_path=dbp,
            )
            acct = reg["account"]
            self.assertEqual(acct["email"], "alex@example.com")
            self.assertEqual(acct["terms_version"], CURRENT_TERMS_VERSION)
            self.assertTrue(acct["accepted_terms"])
            self.assertTrue(acct["accepted_privacy"])
            self.assertTrue(acct["accepted_honor_code"])
            self.assertTrue(acct["has_recovery_pin"])
            self.assertNotIn("password_hash", acct)

            linked_stu = get_student(acct["student_id"], db_path=dbp)
            self.assertIsNotNone(linked_stu)
            self.assertEqual(linked_stu["display_name"], "Alex Rao")

            # Duplicate email rejected
            with self.assertRaises(ValueError):
                register_account(
                    email="alex@example.com",
                    full_name="Duplicate",
                    password="Password123!",
                    confirm_password="Password123!",
                    accepted_terms=True,
                    accepted_privacy=True,
                    db_path=dbp,
                )

            # Session lookup works
            resolved = get_account_by_session(reg["session_token"], db_path=dbp)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved["account_id"], acct["account_id"])

            # Unregistered email gives clear Sign-up guidance
            with self.assertRaises(ValueError) as missing_ctx:
                login_account(email="unregistered@example.com", password="Password123!", db_path=dbp)
            self.assertIn("Sign up", str(missing_ctx.exception))

            # Wrong password fails on existing account
            with self.assertRaises(ValueError) as badpw_ctx:
                login_account(email="alex@example.com", password="WrongPassword1", db_path=dbp)
            self.assertIn("Incorrect password", str(badpw_ctx.exception))

            # Update preferences
            updated = update_account_preferences(
                acct["account_id"],
                target_exam="CAT Quantitative",
                marketing_opt_in=True,
                db_path=dbp,
            )
            self.assertEqual(updated["target_exam"], "CAT Quantitative")
            self.assertTrue(updated["marketing_opt_in"])

            # Password reset revokes earlier session tokens
            old_tok = reg["session_token"]
            ok_reset = reset_password_with_recovery_pin(
                email="alex@example.com",
                recovery_pin="4829",
                new_password="NewPassword99!",
                confirm_password="NewPassword99!",
                db_path=dbp,
            )
            self.assertTrue(ok_reset)
            self.assertIsNone(get_account_by_session(old_tok, db_path=dbp))

            # Login with new password succeeds, then logout invalidates token
            logged = login_account(email="alex@example.com", password="NewPassword99!", db_path=dbp)
            self.assertIsNotNone(get_account_by_session(logged["session_token"], db_path=dbp))
            self.assertTrue(logout_session(logged["session_token"], db_path=dbp))
            self.assertIsNone(get_account_by_session(logged["session_token"], db_path=dbp))

            # Expired session cleanup
            logged2 = login_account(email="alex@example.com", password="NewPassword99!", db_path=dbp)
            conn = sqlite3.connect(str(dbp))
            conn.execute("UPDATE auth_sessions SET expires_at = '2000-01-01 00:00:00'")
            conn.commit()
            conn.close()
            self.assertIsNone(get_account_by_session(logged2["session_token"], db_path=dbp))


if __name__ == "__main__":
    unittest.main()
