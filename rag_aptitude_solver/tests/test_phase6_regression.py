"""Phase 6 Regression & Edge-Case Verification Tests:
1. Offline / missing API key graceful fallbacks
2. Out-of-scope rejection across Physics, Chemistry, Biology, and History
3. SQLite schema migration preservation on populated databases
4. End-to-end UI page module imports and callable renderers
"""
from __future__ import annotations

import importlib
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import tests.mocks  # noqa: F401
from core.clients import PermanentAPIError, test_groq_connection, test_pinecone_connection
from core.config import get_config_status
from core.db_migrations import CURRENT_SCHEMA_VERSION, _V1_BASE_SCHEMA, migrate_db
from core.exam_engine import create_mock_exam, grade_and_submit_mock_exam
from core.ingest import ingest_file
from core.question_gen import generate_practice_question
from core.readiness import compute_exam_readiness
from core.revision_scheduler import build_revision_drill, submit_revision_drill
from core.solver import prepare, solve
from core.student_db import (
    get_learning_activities,
    get_student,
    get_student_assessments,
    get_student_attempts,
    get_student_mastery_map,
    list_generated_questions,
)
from core.topics import APPROVED_SUBJECTS, check_subject_scope
from tests.mocks import FakeGroqClient, FakePineconeIndex


class _DummyCtx:
    def __init__(self, st_mod: ModuleType | None = None):
        self._st = st_mod

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __getattr__(self, name):
        if self._st is not None and hasattr(self._st, name):
            return getattr(self._st, name)
        return lambda *a, **kw: None


class _FakeSessionState(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __setattr__(self, key, value):
        self[key] = value


class _FakeStreamlit(ModuleType):
    def __getattr__(self, _name: str):
        return lambda *a, **kw: None


def _build_fake_streamlit() -> ModuleType:
    st = _FakeStreamlit("streamlit")
    st.session_state = _FakeSessionState()
    st.cache_resource = lambda *a, **kw: (lambda fn: fn)
    st.cache_data = lambda *a, **kw: (lambda fn: fn)
    st.set_page_config = lambda *a, **kw: None
    st.title = lambda *a, **kw: None
    st.header = lambda *a, **kw: None
    st.subheader = lambda *a, **kw: None
    st.caption = lambda *a, **kw: None
    st.markdown = lambda *a, **kw: None
    st.write = lambda *a, **kw: None
    st.text = lambda *a, **kw: None
    st.code = lambda *a, **kw: None
    st.info = lambda *a, **kw: None
    st.warning = lambda *a, **kw: None
    st.error = lambda *a, **kw: None
    st.success = lambda *a, **kw: None
    st.divider = lambda *a, **kw: None
    st.metric = lambda *a, **kw: None
    st.dataframe = lambda *a, **kw: None
    st.table = lambda *a, **kw: None
    st.progress = lambda *a, **kw: None
    st.plotly_chart = lambda *a, **kw: None
    st.graphviz_chart = lambda *a, **kw: None
    st.bar_chart = lambda *a, **kw: None
    st.line_chart = lambda *a, **kw: None
    st.image = lambda *a, **kw: None
    st.download_button = lambda *a, **kw: False
    st.button = lambda *a, **kw: False
    st.form_submit_button = lambda *a, **kw: False
    st.checkbox = lambda label, value=False, **kw: value
    st.radio = lambda label, options, index=0, **kw: options[index or 0] if options else ""
    st.selectbox = lambda label, options, index=0, **kw: options[index or 0] if options else ""
    st.multiselect = lambda label, options, default=None, **kw: list(default or [])
    st.slider = lambda label, min_value=0, max_value=10, value=None, **kw: value if value is not None else min_value
    st.text_input = lambda label, value="", **kw: value
    st.text_area = lambda label, value="", **kw: value
    st.number_input = lambda label, value=0, **kw: value
    st.chat_input = lambda *a, **kw: None
    st.file_uploader = lambda *a, **kw: None
    st.rerun = lambda: None
    st.stop = lambda: None
    st.sidebar = _DummyCtx(st)
    st.columns = lambda spec, **kw: [_DummyCtx(st) for _ in range(spec if isinstance(spec, int) else len(spec))]
    st.tabs = lambda labels, **kw: [_DummyCtx(st) for _ in labels]
    st.expander = lambda *a, **kw: _DummyCtx(st)
    st.form = lambda *a, **kw: _DummyCtx(st)
    st.spinner = lambda *a, **kw: _DummyCtx(st)
    st.chat_message = lambda *a, **kw: _DummyCtx(st)
    return st


class TestPhase6Regression(unittest.TestCase):
    def test_offline_missing_and_placeholder_api_keys_graceful_fallback(self):
        env_missing = {
            "PINECONE_API_KEY": "",
            "PINECONE_HOST": "",
            "GROQ_API_KEY": "",
            "ADMIN_PASSWORD": "",
        }
        with patch.dict(os.environ, env_missing, clear=False):
            cfg = get_config_status()
            self.assertFalse(cfg["pinecone_configured"])
            self.assertFalse(cfg["groq_configured"])
            self.assertFalse(cfg["admin_configured"])
            self.assertIn("Incomplete", cfg["summary"])

            pc_res = test_pinecone_connection()
            groq_res = test_groq_connection()
            self.assertFalse(pc_res["ok"])
            self.assertFalse(groq_res["ok"])
            self.assertIn("not configured", pc_res["error"].lower())
            self.assertIn("not configured", groq_res["error"].lower())

            # Placeholder strings should also fail cleanly before making network requests
            with patch.dict(
                os.environ,
                {
                    "PINECONE_API_KEY": "your_pinecone_api_key_here",
                    "PINECONE_HOST": "https://your-index-host.pinecone.io",
                    "GROQ_API_KEY": "your_groq_api_key_here",
                },
                clear=False,
            ):
                self.assertFalse(test_pinecone_connection()["ok"])
                self.assertFalse(test_groq_connection()["ok"])

            # Solve fails safely with status="error" when Pinecone is unconfigured
            solve_res = solve("What is 25% of 320?", query_vector=[0.1] * 768)
            self.assertEqual(solve_res.status, "error")
            self.assertTrue(solve_res.message)

            # Offline adaptive practice, mock exam, revision drill, and readiness still work 100% locally
            with tempfile.TemporaryDirectory() as tmp:
                dbp = Path(tmp) / "offline_mode.db"
                bundle = create_mock_exam("offline-stu", question_count=5, duration_minutes=10, db_path=dbp)
                graded = grade_and_submit_mock_exam(
                    bundle["session"]["exam_id"],
                    answers={q["id"]: q["answer"] for q in bundle["questions"]},
                    db_path=dbp,
                )
                self.assertEqual(graded["summary"]["score_pct"], 100.0)
                drill = build_revision_drill("offline-stu", count=5, db_path=dbp)
                self.assertEqual(len(drill), 5)
                submit_revision_drill(
                    "offline-stu",
                    [{"question_item": q, "student_answer": q["answer"], "time_taken_s": 20.0} for q in drill],
                    db_path=dbp,
                )
                ready = compute_exam_readiness("offline-stu", db_path=dbp)
                self.assertTrue(ready["has_evidence"])
                self.assertGreater(ready["readiness_score"], 50.0)

    def test_out_of_scope_rejection_across_physics_chemistry_biology_history(self):
        disallowed_samples = [
            ("Physics", "Apply Newton's second law to calculate gravitational force and kinetic energy."),
            ("Chemistry", "Calculate the molarity and oxidation number in this chemical equation."),
            ("Biology", "Describe DNA replication, mitosis, and enzymes inside mitochondria."),
            ("History", "Summarize the Treaty of Versailles and the Mughal Empire."),
        ]
        idx = FakePineconeIndex()
        groq = FakeGroqClient([])

        for domain, prompt in disallowed_samples:
            scope = check_subject_scope(prompt)
            self.assertFalse(scope.allowed, f"Scope allowed disallowed {domain}: {prompt}")

            prep = prepare(prompt, index=idx, query_vector=[0.1] * 768)
            self.assertEqual(prep.status, "insufficient", f"prepare() failed to reject {domain}")

            sol = solve(prompt, index=idx, groq_client=groq, query_vector=[0.1] * 768)
            self.assertEqual(sol.status, "insufficient", f"solve() failed to reject {domain}")

            qgen = generate_practice_question(topic=domain, subject=domain, index=idx, groq_client=groq)
            self.assertFalse(qgen.ok)
            self.assertEqual(qgen.status, "rejected")
            self.assertEqual(qgen.validation_status, "out_of_scope")

        self.assertEqual(len(groq.calls), 0)

        # Ingest also blocks disallowed subjects before chunking/upserting
        with tempfile.TemporaryDirectory() as tmp:
            phys_file = Path(tmp) / "physics_notes.txt"
            phys_file.write_text("Ohm's law and quantum tunneling notes.", encoding="utf-8")
            with self.assertRaises(ValueError):
                ingest_file(phys_file, topic="Physics", subject="Physics", index=idx)

    def test_populated_v1_database_migration_preserves_all_records_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "aptitudeiq.db"
            conn = sqlite3.connect(str(db_path))
            conn.executescript(_V1_BASE_SCHEMA)

            # Seed 2 students + attempts + mastery + activities + generated_questions + assessments
            conn.executemany(
                "INSERT INTO students(student_id, display_name, created_at, current_goal) VALUES (?, ?, ?, ?)",
                [
                    ("stu-one", "Learner One", "2026-01-10 09:00:00", "Quant"),
                    ("stu-two", "Learner Two", "2026-01-11 09:00:00", "Reasoning"),
                ],
            )
            conn.executemany(
                """
                INSERT INTO attempts(student_id, question_text, topic, difficulty, selected_answer, verified_answer, is_correct, mistake_category, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("stu-one", "25% of 200?", "Percentages", "Easy", "50", "50", 1, "", "2026-01-10 09:05:00"),
                    ("stu-one", "Sum of roots of x^2-5x+6=0?", "Quadratic Equations", "Medium", "-5", "5", 0, "Algebraic error", "2026-01-10 09:10:00"),
                    ("stu-two", "Next in 2, 4, 6, ?", "Number Series", "Easy", "8", "8", 1, "", "2026-01-11 09:05:00"),
                ],
            )
            conn.execute(
                """
                INSERT INTO topic_mastery(student_id, topic, mastery_score, status, current_difficulty, attempts_count, correct_count, recent_streak, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("stu-one", "Percentages", 68.5, "Improving", "Medium", 4, 3, 1, "2026-01-10 09:15:00"),
            )
            conn.execute(
                """
                INSERT INTO learning_activities(student_id, topic, subtopic, activity_type, title, status, completed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("stu-one", "Percentages", "Fractions to %", "subskill_practice", "Fractions to %", "completed", "2026-01-10 09:20:00"),
            )
            conn.execute(
                """
                INSERT INTO generated_questions(id, topic, subtopic, difficulty, question_text, correct_answer, step_by_step_solution, validation_status, approved_by_teacher, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("gen-v1", "Number Series", "AP", "Easy", "Find next: 5, 10, 15, ?", "20", "Add 5", "verified_by_math_engine", 0, "2026-01-10 09:25:00"),
            )
            conn.execute(
                """
                INSERT INTO assessments(id, student_id, assessment_type, pair_id, score_pct, total_questions, correct_count, avg_time_s, weak_topics_json, topic_scores_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("pre-v1", "stu-one", "pretest", "default", 70.0, 10, 7, 32.0, '["Quadratic Equations"]', '{"Percentages": 100.0, "Quadratic Equations": 0.0}', "2026-01-10 09:30:00"),
            )
            conn.commit()
            conn.close()

            rep1 = migrate_db(db_path)
            self.assertEqual(rep1.previous_version, 1)
            self.assertEqual(rep1.current_version, CURRENT_SCHEMA_VERSION)
            self.assertIsNotNone(rep1.backup_path)
            self.assertTrue(rep1.backup_path.exists())

            # Second migration run is idempotent and does not duplicate rows
            rep2 = migrate_db(db_path)
            self.assertEqual(rep2.previous_version, CURRENT_SCHEMA_VERSION)
            self.assertEqual(rep2.applied_migrations, [])

            # Verify every original record is preserved + canonical subjects backfilled
            self.assertIsNotNone(get_student("stu-one", db_path=db_path))
            self.assertIsNotNone(get_student("stu-two", db_path=db_path))
            stu1_atts = get_student_attempts("stu-one", db_path=db_path)
            self.assertEqual(len(stu1_atts), 2)
            self.assertTrue(all(a["subject"] in APPROVED_SUBJECTS for a in stu1_atts))
            self.assertEqual(get_student_mastery_map("stu-one", db_path=db_path)["Percentages"]["subject"], "Quantitative Aptitude")
            self.assertEqual(len(get_learning_activities("stu-one", db_path=db_path)), 1)
            self.assertEqual(len(get_student_assessments("stu-one", db_path=db_path)), 1)
            self.assertEqual(list_generated_questions(approved_only=False, db_path=db_path)[0]["subject"], "Logical Reasoning")

    def test_end_to_end_ui_page_imports_and_renderers(self):
        fake_st = _build_fake_streamlit()
        expected_pages = [
            "pages.admin_teacher",
            "pages.analytics",
            "pages.evaluation",
            "pages.history",
            "pages.home",
            "pages.knowledge_base",
            "pages.learning_dashboard",
            "pages.learning_path",
            "pages.mistake_analysis",
            "pages.mock_exam",
            "pages.practice",
            "pages.settings",
            "pages.solve",
            "pages.topic_explorer",
        ]

        with tempfile.TemporaryDirectory() as tmp:
            dbp = Path(tmp) / "ui_smoke.db"
            stats = {"ok": False, "error": "offline test", "namespace_vectors": 0, "dimension": 768}

            with patch.dict(sys.modules, {"streamlit": fake_st}), patch.dict(
                os.environ, {"APTITUDEIQ_DB_PATH": str(dbp)}, clear=False
            ):
                # Import every page module and verify callable render()
                loaded_mods = {}
                for mod_name in expected_pages:
                    if mod_name in sys.modules:
                        mod = importlib.reload(sys.modules[mod_name])
                    else:
                        mod = importlib.import_module(mod_name)
                    self.assertTrue(callable(getattr(mod, "render", None)), f"{mod_name}.render() missing")
                    loaded_mods[mod_name] = mod

                # Seed state expected by pages
                fake_st.session_state["history"] = []
                fake_st.session_state["scope"] = "all"
                fake_st.session_state["student_id"] = "demo-student"

                # Smoke-run key renderers end-to-end without raising exceptions
                loaded_mods["pages.home"].render(stats, lambda _p: None)
                loaded_mods["pages.solve"].render("demo-student")
                loaded_mods["pages.history"].render()
                loaded_mods["pages.practice"].render("demo-student", lambda _p: None)
                loaded_mods["pages.mock_exam"].render("demo-student", lambda _p: None)
                loaded_mods["pages.learning_dashboard"].render("demo-student", lambda _p: None)
                loaded_mods["pages.mistake_analysis"].render("demo-student")
                loaded_mods["pages.learning_path"].render("demo-student", lambda _p: None)
                loaded_mods["pages.topic_explorer"].render("demo-student")
                loaded_mods["pages.analytics"].render("demo-student")
                loaded_mods["pages.admin_teacher"].render(stats, lambda: None)
                loaded_mods["pages.knowledge_base"].render(stats, lambda: None)
                loaded_mods["pages.evaluation"].render()
                loaded_mods["pages.settings"].render()

                # Smoke-import app.py itself (with warm_up_embedder & get_index_stats patched offline)
                with patch("core.clients.get_embedder", return_value=SimpleNamespace()), patch(
                    "core.clients.verify_index_compatibility", return_value=stats
                ):
                    if "app" in sys.modules:
                        importlib.reload(sys.modules["app"])
                    else:
                        importlib.import_module("app")
                    self.assertIn("Timed Mock Exam", sys.modules["app"].PAGES)
                    self.assertEqual(len(sys.modules["app"].PAGES), 9)


if __name__ == "__main__":
    unittest.main()
