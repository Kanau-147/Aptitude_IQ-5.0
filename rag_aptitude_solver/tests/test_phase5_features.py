"""Unit & integration tests for all 6 Phase 5 Advanced Features."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import tests.mocks  # noqa: F401
from core.assessment import submit_practice_attempt
from core.exam_engine import (
    build_exam_palette,
    check_and_autosubmit_mock_exam,
    create_mock_exam,
    grade_and_submit_mock_exam,
    save_mock_exam_progress,
)
from core.readiness import compute_exam_readiness
from core.retrieval import RetrievedChunk
from core.revision_scheduler import (
    build_revision_drill,
    compute_retention_and_urgency,
    submit_revision_drill,
    sync_revision_schedule,
)
from core.solver import SolveResult
from core.solver_modes import (
    build_explainable_verification,
    compare_solution_paths,
    generate_socratic_hints,
)
from core.student_db import (
    get_exam_session_record,
    get_learning_activities,
    get_revision_schedule,
    init_db,
    list_exam_sessions,
    record_socratic_hint_event,
)
from tests.mocks import FakeGroqClient, make_groq_message


def _sample_solve_result(status: str = "ok") -> SolveResult:
    src = RetrievedChunk(
        chunk_id="tw-1",
        topic="Time and Work",
        section="Formulas",
        source="time_and_work.md",
        subject="Quantitative Aptitude",
        text="Topic: Time and Work\nCombined rate is 1/A + 1/B = (A+B)/(A*B).",
        vector_score=0.91,
        keyword_score=0.80,
        hybrid_score=0.89,
        record_type="curated_note",
        verified=True,
    )
    return SolveResult(
        question="A can do a piece of work in 15 days and B in 10 days. How long will they take together?",
        status=status,
        solution=(
            "### Concept / Formula\nAdd daily work rates [1].\n\n"
            "### Step-by-Step Solution\nRate = 1/15 + 1/10 = 1/6, so total days = 6 [1].\n\n"
            "### Final Answer\n6 days"
        ),
        final_answer="6 days",
        sources=[src],
        calculations=[("1 / (1/15 + 1/10)", "6")],
        confidence="high",
        detected_topic="Time and Work",
        detected_subject="Quantitative Aptitude",
        model="fake-groq",
    )


class TestPhase5Features(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "aptitudeiq_test.db"
        init_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    # Feature 1: Socratic AI Mode + SQLite Hint Usage Persistence
    def test_feature1_socratic_hints_and_sqlite_logging(self):
        prep = _sample_solve_result()
        fake_llm = FakeGroqClient(
            [
                make_groq_message(
                    '{"hint_1_concept": "Use daily work rates 1/A + 1/B [1].", '
                    '"hint_2_setup": "Write 1/15 + 1/10.", '
                    '"hint_3_partial": "1/15 + 1/10 = 5/30 = 1/6; take reciprocal."}'
                )
            ]
        )
        hints = generate_socratic_hints(prep, groq_client=fake_llm)
        self.assertIn("1/A + 1/B", hints.hint_1_concept)
        self.assertIn("1/15 + 1/10", hints.hint_2_setup)
        self.assertTrue(hints.grounded_in_notes)

        # Fallback offline mode also returns 3 grounded hints
        offline_hints = generate_socratic_hints(prep, groq_client=FakeGroqClient([RuntimeError("offline")]))
        self.assertEqual(offline_hints.model_used, "deterministic_grounded")
        self.assertTrue(offline_hints.hint_1_concept and offline_hints.hint_2_setup and offline_hints.hint_3_partial)

        # Persist hint progression in SQLite
        record_socratic_hint_event(
            "learner-soc",
            question=prep.question,
            topic=prep.detected_topic,
            subject=prep.detected_subject,
            hints_revealed=3,
            revealed_full=True,
            db_path=self.db_path,
        )
        acts = get_learning_activities("learner-soc", db_path=self.db_path)
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts[0]["activity_type"], "socratic_hint")
        self.assertEqual(acts[0]["status"], "completed")

    # Feature 2: Multiple Solution Path Comparison
    def test_feature2_multi_path_comparison(self):
        res = _sample_solve_result()
        fake_llm = FakeGroqClient(
            [
                make_groq_message(
                    '{"standard_steps": "1/15 + 1/10 = 1/6 -> 6 days", '
                    '"shortcut_steps": "LCM(15,10)=30 units; 2+3=5/day -> 30/5=6 days", '
                    '"verification_steps": "6 < 10 (fastest worker)", '
                    '"standard_s": 50, "shortcut_s": 15, "verification_s": 10}'
                )
            ]
        )
        comp = compare_solution_paths(res, groq_client=fake_llm)
        self.assertEqual(comp.standard_method.estimated_time_s, 50)
        self.assertEqual(comp.shortcut_method.estimated_time_s, 15)
        self.assertEqual(comp.time_saved_pct, 70)
        self.assertIn("LCM", comp.shortcut_method.steps)

        # Deterministic offline fallback
        fallback = compare_solution_paths(res, groq_client=FakeGroqClient([RuntimeError("offline")]))
        self.assertGreater(fallback.time_saved_pct, 0)
        self.assertTrue(fallback.verification_method.steps)

    # Feature 3: Realistic Timed Mock Exam + Palette + Auto-Submit + Section Analytics
    def test_feature3_timed_mock_exam_lifecycle_and_autosubmit(self):
        bundle = create_mock_exam(
            "learner-exam",
            title="Full Placement Mock",
            subject_filter="all",
            question_count=6,
            duration_minutes=10,
            negative_marking=0.25,
            db_path=self.db_path,
        )
        exam_id = bundle["session"]["exam_id"]
        questions = bundle["questions"]
        self.assertEqual(len(questions), 6)

        # Save answers & mark 2nd question for review
        answers = {questions[0]["id"]: questions[0]["answer"], questions[1]["id"]: "wrong-9999"}
        marked = [questions[1]["id"], questions[2]["id"]]
        save_mock_exam_progress(exam_id, answers=answers, marked_ids=marked, db_path=self.db_path)

        palette = build_exam_palette(questions, answers, marked)
        self.assertEqual(palette[0]["state"], "answered")
        self.assertEqual(palette[1]["state"], "answered_and_marked")
        self.assertEqual(palette[2]["state"], "marked_review")
        self.assertEqual(palette[3]["state"], "unanswered")

        # Simulate timer expiration -> triggers automatic submission & negative marking
        future = datetime.now() + timedelta(minutes=12)
        auto_res = check_and_autosubmit_mock_exam(exam_id, now_dt=future, db_path=self.db_path)
        self.assertTrue(auto_res["auto_submitted"])
        summary = auto_res["summary"]
        self.assertEqual(summary["correct_count"], 1)
        self.assertEqual(summary["incorrect_count"], 1)
        self.assertEqual(summary["skipped_count"], 4)
        self.assertEqual(summary["raw_marks"], 0.75)  # +1.0 - 0.25
        self.assertEqual(summary["negative_deductions"], 0.25)
        self.assertTrue(summary["section_by_subject"])
        self.assertTrue(summary["section_by_topic"])

        stored = get_exam_session_record(exam_id, db_path=self.db_path)
        self.assertIsNotNone(stored)
        self.assertEqual(stored["status"], "auto_submitted")
        self.assertEqual(len(list_exam_sessions("learner-exam", db_path=self.db_path)), 1)

        # Manual submit idempotency returns same graded summary
        manual = grade_and_submit_mock_exam(exam_id, db_path=self.db_path)
        self.assertTrue(manual["already_submitted"])

    # Feature 4: Intelligent Revision Scheduler + 5-Question Drill
    def test_feature4_revision_scheduler_and_drill_progression(self):
        # Create two wrong attempts in Percentages so it has high mistake urgency
        q_pct = {
            "id": "pct-e1",
            "subject": "Quantitative Aptitude",
            "topic": "Percentages",
            "subtopic": "Basic Percentage Value",
            "difficulty": "Easy",
            "question": "What is 25% of 320?",
            "answer": "80",
        }
        submit_practice_attempt("learner-rev", q_pct, student_answer="40", time_taken_s=30, db_path=self.db_path)
        submit_practice_attempt("learner-rev", q_pct, student_answer="45", time_taken_s=35, db_path=self.db_path)

        curve = compute_retention_and_urgency(mastery_score=20.0, mistake_count=2, interval_days=1)
        self.assertGreater(curve["urgency_score"], 50.0)

        queue = sync_revision_schedule("learner-rev", db_path=self.db_path)
        self.assertTrue(any(item["topic"] == "Percentages" and item["revision_status"] == "due" for item in queue))

        drill = build_revision_drill("learner-rev", topic="Percentages", count=5, db_path=self.db_path)
        self.assertEqual(len(drill), 5)

        # Answer all 5 correctly -> spaced-repetition interval advances & marks completed
        responses = [{"question_item": q, "student_answer": q["answer"], "time_taken_s": 25.0} for q in drill]
        drill_res = submit_revision_drill("learner-rev", responses, db_path=self.db_path)
        self.assertEqual(drill_res["score_pct"], 100.0)
        sched_rows = get_revision_schedule("learner-rev", db_path=self.db_path)
        pct_rows = [r for r in sched_rows if r["topic"] == "Percentages"]
        self.assertTrue(any(r["interval_days"] >= 2 and r["revision_status"] == "completed" for r in pct_rows))

    # Feature 5: Exam Readiness Intelligence (Honest empty state + populated 5-pillar score)
    def test_feature5_exam_readiness_honesty_and_scoring(self):
        empty_rep = compute_exam_readiness("fresh-learner", db_path=self.db_path)
        self.assertFalse(empty_rep["has_evidence"])
        self.assertEqual(empty_rep["readiness_score"], 0.0)
        self.assertEqual(empty_rep["readiness_tier"], "Not Yet Assessed")

        # Populate attempts across multiple subjects + a completed mock exam
        samples = [
            ("Quantitative Aptitude", "Percentages", "What is 25% of 320?", "80", "80", 28.0),
            ("Quantitative Aptitude", "Percentages", "What is 10% of 200?", "20", "20", 22.0),
            ("Logical Reasoning", "Number Series", "2, 4, 6, ?", "8", "8", 25.0),
            ("Verbal Aptitude", "Verbal Ability", "Synonym of Brief?", "Concise", "Concise", 30.0),
            ("Mathematics", "Quadratic Equations", "Sum of roots of x^2 - 5x + 6 = 0?", "5", "5", 32.0),
        ]
        for subj, topic, qtxt, ans, corr, t_s in samples:
            submit_practice_attempt(
                "ready-learner",
                {"id": f"t-{topic[:3]}", "subject": subj, "topic": topic, "difficulty": "Medium", "question": qtxt, "answer": corr},
                student_answer=ans,
                time_taken_s=t_s,
                db_path=self.db_path,
            )
        mock = create_mock_exam("ready-learner", question_count=4, duration_minutes=10, db_path=self.db_path)
        grade_and_submit_mock_exam(
            mock["session"]["exam_id"],
            answers={q["id"]: q["answer"] for q in mock["questions"]},
            db_path=self.db_path,
        )

        rep = compute_exam_readiness("ready-learner", db_path=self.db_path)
        self.assertTrue(rep["has_evidence"])
        self.assertGreater(rep["readiness_score"], 65.0)
        self.assertEqual(len(rep["components"]), 5)
        self.assertEqual(len(rep["subject_breakdown"]), 4)
        self.assertTrue(rep["weak_area_action_plan"])

    # Feature 6: Explainable Answer Verification
    def test_feature6_explainable_verification_report(self):
        ok_res = _sample_solve_result(status="ok")
        rep = build_explainable_verification(ok_res)
        self.assertEqual(rep.score_pct, 100)
        self.assertEqual(rep.badge, "Verified & Strongly Grounded")
        self.assertEqual(len(rep.checks), 3)
        self.assertTrue(all(c.status == "passed" for c in rep.checks))

        # Unit mismatch triggers warning on Logical & Unit Consistency
        bad_unit = _sample_solve_result(status="ok")
        bad_unit.question = "Convert 20 m/s in km/h."
        bad_unit.final_answer = "20 m/s"
        bad_rep = build_explainable_verification(bad_unit)
        unit_chk = [c for c in bad_rep.checks if c.name == "Logical & Unit Consistency"][0]
        self.assertEqual(unit_chk.status, "warning")

        insuff = _sample_solve_result(status="insufficient")
        self.assertEqual(build_explainable_verification(insuff).score_pct, 0)


if __name__ == "__main__":
    unittest.main()
