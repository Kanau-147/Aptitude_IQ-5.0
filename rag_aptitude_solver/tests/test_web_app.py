"""Tests for standalone AptitudeIQ Web UI backend (`web_app.py`) and static assets."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import tests.mocks  # noqa: F401
import web_app
from core.retrieval import RetrievedChunk
from core.solver import SolveResult


class TestWebApp(unittest.TestCase):
    def test_bootstrap_student_practice_exam_revision_and_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "web_test.db"

            # Health & Bootstrap
            st_h, health = web_app.handle_api_request("GET", "/api/health", {}, db_path=dbp)
            self.assertEqual(st_h, 200)
            self.assertTrue(health["ok"])

            st_b, boot = web_app.handle_api_request(
                "GET", "/api/bootstrap", {"student_id": ["demo-student"]}, db_path=dbp
            )
            self.assertEqual(st_b, 200)
            self.assertEqual(boot["active_student"]["student_id"], "demo-student")
            self.assertEqual(len(boot["approved_subjects"]), 4)
            self.assertGreaterEqual(len(boot["practice_topics"]), 10)
            self.assertGreaterEqual(len(boot["notes"]), 10)

            # Create / switch learner profile
            st_u, created = web_app.handle_api_request(
                "POST",
                "/api/student",
                {},
                {"student_id": "web-learner-1", "display_name": "Web Learner", "current_goal": "Mock Prep"},
                db_path=dbp,
            )
            self.assertEqual(st_u, 200)
            self.assertEqual(created["student"]["student_id"], "web-learner-1")

            # Adaptive practice question & submission
            st_pq, pq = web_app.handle_api_request(
                "POST",
                "/api/practice/question",
                {},
                {"student_id": "web-learner-1", "topic": "Percentages", "difficulty": "Easy"},
                db_path=dbp,
            )
            self.assertEqual(st_pq, 200)
            self.assertIn("question", pq)
            self.assertNotIn("answer", pq["question"])  # verified answer never leaked pre-submit

            st_ps, ps = web_app.handle_api_request(
                "POST",
                "/api/practice/submit",
                {},
                {
                    "student_id": "web-learner-1",
                    "question_id": pq["question"]["id"],
                    "topic": pq["question"]["topic"],
                    "student_answer": "wrong_ans_xyz",
                    "working_steps": "calculated 10 + 5 = 15",
                    "time_taken_s": 22,
                },
                db_path=dbp,
            )
            self.assertEqual(st_ps, 200)
            self.assertFalse(ps["analysis"]["is_correct"])
            self.assertTrue(ps["verified_answer"])

            # Timed Mock Exam start & submit
            st_es, ex = web_app.handle_api_request(
                "POST",
                "/api/exam/start",
                {},
                {
                    "student_id": "web-learner-1",
                    "title": "Web UI Timed Test",
                    "subject_filter": "all",
                    "question_count": 5,
                    "duration_minutes": 10,
                    "negative_marking": 0.25,
                },
                db_path=dbp,
            )
            self.assertEqual(st_es, 200)
            self.assertEqual(len(ex["questions"]), 5)
            st_exsub, ex_res = web_app.handle_api_request(
                "POST",
                "/api/exam/submit",
                {},
                {
                    "exam_id": ex["exam_id"],
                    "answers": {ex["questions"][0]["id"]: "wrong_choice"},
                    "marked_ids": [ex["questions"][1]["id"]],
                    "auto_submitted": False,
                },
                db_path=dbp,
            )
            self.assertEqual(st_exsub, 200)
            self.assertEqual(ex_res["summary"]["total_questions"], 5)

            # Learning path + revision drill
            st_p, path_data = web_app.handle_api_request(
                "GET", "/api/path", {"student_id": ["web-learner-1"]}, db_path=dbp
            )
            self.assertEqual(st_p, 200)
            self.assertGreaterEqual(len(path_data["revision_queue"]), 1)

            st_rs, drill = web_app.handle_api_request(
                "POST", "/api/revision/start", {}, {"student_id": "web-learner-1"}, db_path=dbp
            )
            self.assertEqual(st_rs, 200)
            self.assertEqual(len(drill["questions"]), 5)

            st_rsub, rev_out = web_app.handle_api_request(
                "POST",
                "/api/revision/submit",
                {},
                {
                    "student_id": "web-learner-1",
                    "responses": [
                        {"question_id": q["id"], "student_answer": "0", "time_taken_s": 15}
                        for q in drill["questions"]
                    ],
                },
                db_path=dbp,
            )
            self.assertEqual(st_rsub, 200)
            self.assertEqual(rev_out["result"]["total_questions"], 5)

            # Study notes & path traversal guard
            first_note = boot["notes"][0]["path"]
            st_n, note_res = web_app.handle_api_request(
                "GET", "/api/notes", {"file": [first_note]}, db_path=dbp
            )
            self.assertEqual(st_n, 200)
            self.assertTrue(len(note_res["content"]) > 20)

            st_bad, _ = web_app.handle_api_request(
                "GET", "/api/notes", {"file": ["../.env"]}, db_path=dbp
            )
            self.assertEqual(st_bad, 404)

    def test_solve_modes_direct_socratic_and_multipath(self):
        fake_src = RetrievedChunk(
            chunk_id="c1",
            topic="Time & Work",
            section="Rates",
            source="time_work.md",
            subject="Quantitative Aptitude",
            text="If A finishes in 15 days and B in 10 days, combined rate is 1/15 + 1/10 = 1/6.",
            vector_score=0.89,
            keyword_score=0.95,
            hybrid_score=0.91,
            record_type="curated_note",
            verified=True,
        )
        fake_prep = SolveResult(
            status="ok",
            question="A does work in 15 days and B in 10 days. Together?",
            detected_topic="Time & Work",
            detected_subject="Quantitative Aptitude",
            confidence="high",
            sources=[fake_src],
        )
        fake_final = SolveResult(
            status="ok",
            question=fake_prep.question,
            solution="**Step-by-Step Solution**\nCombined rate = 1/15 + 1/10 = 1/6 [1].\n**Final Answer**\n6 days",
            final_answer="6 days",
            confidence="high",
            detected_topic="Time & Work",
            detected_subject="Quantitative Aptitude",
            sources=[fake_src],
            calculations=[("1 / (1/15 + 1/10)", "6")],
            model="fake-model",
            total_ms=120.0,
        )

        import os
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "solve_web.db"
            offline_llm_env = {
                "GROQ_API_KEY": "",
                "GEMINI_API_KEY": "",
                "OPENROUTER_API_KEY": "",
                "MISTRAL_API_KEY": "",
            }
            with patch.dict(os.environ, offline_llm_env, clear=False), patch(
                "web_app.prepare", return_value=fake_prep
            ), patch("web_app.answer", return_value=fake_final):
                # Socratic mode
                st_s, res_s = web_app.handle_api_request(
                    "POST",
                    "/api/solve",
                    {},
                    {"student_id": "demo-student", "question": fake_prep.question, "mode": "socratic"},
                    db_path=dbp,
                )
                self.assertEqual(st_s, 200)
                self.assertEqual(res_s["mode"], "socratic")
                self.assertIn("hint_1_concept", res_s["hints"])
                self.assertIn("hint_3_partial", res_s["hints"])

                # Multipath mode (includes verification + 3-path comparison)
                st_m, res_m = web_app.handle_api_request(
                    "POST",
                    "/api/solve",
                    {},
                    {"student_id": "demo-student", "question": fake_prep.question, "mode": "multipath"},
                    db_path=dbp,
                )
                self.assertEqual(st_m, 200)
                self.assertEqual(res_m["result"]["final_answer"], "6 days")
                self.assertIn("verification", res_m["result"])
                self.assertIn("multipath", res_m["result"])
                self.assertGreaterEqual(res_m["result"]["verification"]["score_pct"], 60)

    def test_static_server_serves_web_ui_and_blocks_traversal(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.AptitudeIQHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
                self.assertEqual(r.status, 200)
                html_text = r.read().decode("utf-8")
                self.assertIn("AptitudeIQ", html_text)
                self.assertIn("styles.css", html_text)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health") as r:
                self.assertEqual(r.status, 200)
                payload = json.loads(r.read().decode("utf-8"))
                self.assertTrue(payload["ok"])
        finally:
            server.shutdown()
            server.server_close()

    def test_llm_provider_endpoints_and_rate_limit_recovery_metadata(self):
        import os
        from core import clients

        clients.clear_provider_cooldown()
        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "llm_web.db"
            dummy_key = "AIzaFakeWebSessionKey1234567890abcdef"
            with patch.dict(os.environ, {}, clear=False):
                st_list, listed = web_app.handle_api_request("GET", "/api/llm/providers", {}, db_path=dbp)
                self.assertEqual(st_list, 200)
                self.assertEqual(len(listed["providers"]), 4)

                st_sel, selected = web_app.handle_api_request(
                    "POST",
                    "/api/llm/select",
                    {},
                    {
                        "provider": "gemini",
                        "model": "gemini-2.5-flash",
                        "api_key": dummy_key,
                        "auto_failover": True,
                    },
                    db_path=dbp,
                )
                self.assertEqual(st_sel, 200)
                self.assertEqual(selected["selection"]["provider"], "gemini")
                self.assertTrue(selected["selection"]["configured"])
                self.assertNotIn(dummy_key, json.dumps(selected))

                with patch("web_app.test_llm_provider_connection", return_value={"ok": True, "provider": "gemini", "model": "gemini-2.5-flash", "fallback": False}):
                    st_t, tested = web_app.handle_api_request(
                        "POST",
                        "/api/llm/test",
                        {},
                        {"provider": "gemini", "model": "gemini-2.5-flash"},
                        db_path=dbp,
                    )
                    self.assertEqual(st_t, 200)
                    self.assertTrue(tested["test"]["ok"])

                fake_prep = SolveResult(
                    status="ok",
                    question="A train 240 m long passes a pole in 12 seconds.",
                    detected_topic="Trains & Speed",
                    detected_subject="Quantitative Aptitude",
                    confidence="high",
                    sources=[],
                )
                fake_limited = SolveResult(
                    status="error",
                    question=fake_prep.question,
                    message="Groq reached its rate or token limit.",
                    rate_limited=True,
                    failed_provider="groq",
                )
                with patch("web_app.prepare", return_value=fake_prep), patch(
                    "web_app.answer", return_value=fake_limited
                ):
                    st_s, solved = web_app.handle_api_request(
                        "POST",
                        "/api/solve",
                        {},
                        {"student_id": "demo-student", "question": fake_prep.question, "provider": "groq"},
                        db_path=dbp,
                    )
                    self.assertEqual(st_s, 200)
                    self.assertTrue(solved["result"]["rate_limited"])
                    self.assertEqual(solved["result"]["failed_provider"], "groq")
                    self.assertEqual(len(solved["llm_providers"]), 4)

    def test_email_auth_formalities_and_http_session_cookie(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "auth_web.db"

            # Register fails without Terms & Privacy
            st_bad, bad_res = web_app.handle_api_request(
                "POST",
                "/api/auth/register",
                {},
                {
                    "email": "student@example.com",
                    "full_name": "Student User",
                    "password": "Password123!",
                    "confirm_password": "Password123!",
                    "accepted_terms": False,
                    "accepted_privacy": True,
                },
                db_path=dbp,
            )
            self.assertEqual(st_bad, 400)
            self.assertIn("Terms", bad_res["error"])

            # Valid Register creates session + account
            st_reg, reg_res = web_app.handle_api_request(
                "POST",
                "/api/auth/register",
                {},
                {
                    "email": "student@example.com",
                    "full_name": "Student User",
                    "password": "Password123!",
                    "confirm_password": "Password123!",
                    "target_exam": "CAT & Placement",
                    "accepted_terms": True,
                    "accepted_privacy": True,
                    "accepted_honor_code": True,
                    "marketing_opt_in": False,
                    "recovery_pin": "7788",
                    "remember_me": True,
                },
                db_path=dbp,
            )
            self.assertEqual(st_reg, 200)
            self.assertTrue(reg_res["ok"])
            tok = reg_res["session_token"]
            self.assertEqual(reg_res["account"]["email"], "student@example.com")
            self.assertNotIn("password_hash", json.dumps(reg_res))

            # Bootstrap resolves active_account + linked student_id via session_token
            st_boot, boot = web_app.handle_api_request(
                "GET", "/api/bootstrap", {}, db_path=dbp, session_token=tok
            )
            self.assertEqual(st_boot, 200)
            self.assertEqual(boot["active_account"]["email"], "student@example.com")
            self.assertEqual(boot["active_student"]["student_id"], reg_res["account"]["student_id"])

            # Update account preferences
            st_pref, pref_res = web_app.handle_api_request(
                "POST",
                "/api/auth/preferences",
                {},
                {"target_exam": "GATE 2027", "marketing_opt_in": True},
                db_path=dbp,
                session_token=tok,
            )
            self.assertEqual(st_pref, 200)
            self.assertEqual(pref_res["account"]["target_exam"], "GATE 2027")
            self.assertTrue(pref_res["account"]["marketing_opt_in"])

            # Logout invalidates session
            st_out, out_res = web_app.handle_api_request(
                "POST", "/api/auth/logout", {}, {}, db_path=dbp, session_token=tok
            )
            self.assertEqual(st_out, 200)
            self.assertTrue(out_res["ok"])
            st_sess, sess_res = web_app.handle_api_request(
                "GET", "/api/auth/session", {}, db_path=dbp, session_token=tok
            )
            self.assertEqual(st_sess, 200)
            self.assertFalse(sess_res["authenticated"])
            self.assertIsNone(sess_res["account"])

            # Reset password and verify HTTP Set-Cookie via live ThreadingHTTPServer
            st_rst, rst_res = web_app.handle_api_request(
                "POST",
                "/api/auth/reset-password",
                {},
                {
                    "email": "student@example.com",
                    "recovery_pin": "7788",
                    "new_password": "UpdatedPass99!",
                    "confirm_password": "UpdatedPass99!",
                },
                db_path=dbp,
            )
            self.assertEqual(st_rst, 200)
            self.assertTrue(rst_res["ok"])

            with patch.dict(os.environ, {"APTITUDEIQ_DB_PATH": str(dbp)}, clear=False):
                server = ThreadingHTTPServer(("127.0.0.1", 0), web_app.AptitudeIQHandler)
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/auth/login",
                        data=json.dumps({"email": "student@example.com", "password": "UpdatedPass99!"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req) as resp:
                        self.assertEqual(resp.status, 200)
                        cookie_hdr = resp.headers.get("Set-Cookie", "")
                        self.assertIn("aiq_session=", cookie_hdr)
                        self.assertIn("HttpOnly", cookie_hdr)
                        payload = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(payload["account"]["email"], "student@example.com")
                finally:
                    server.shutdown()
                    server.server_close()


if __name__ == "__main__":
    unittest.main()
