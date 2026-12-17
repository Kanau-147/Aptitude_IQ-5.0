"""Unit tests for curated practice bank math checks, AI question generation quarantine, and Pre/Post assessments."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import tests.mocks  # noqa: F401
from core.assessment import (
    compare_pre_post_tests,
    export_comparison_csv,
    export_comparison_json,
    get_diagnostic_set,
    load_practice_bank,
    select_adaptive_question,
    submit_diagnostic_assessment,
)
from core.calculator import calculate
from core.evaluation import answers_match
from core.question_gen import generate_practice_question, validate_generated_payload
from core.retrieval import RetrievedChunk
from core.student_db import create_or_get_student, init_db, list_generated_questions
from tests.mocks import FakeGroqClient, make_groq_message


class TestQuestionGenAndAssessment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "assess.db"
        init_db(self.db)
        create_or_get_student("stu-diag", "Diagnostic Learner", db_path=self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_practice_bank_math_expressions_all_verify(self):
        bank = load_practice_bank()
        self.assertGreaterEqual(len(bank), 45)
        for q in bank:
            expr = (q.get("math_check_expr") or "").strip()
            if expr:
                res = calculate(expr)
                self.assertTrue(res.ok, f"Math check failed for {q['id']}: {res.error}")
                self.assertTrue(
                    answers_match(q["answer"], res.result),
                    f"Answer mismatch on {q['id']}: bank={q['answer']} vs calc={res.result}",
                )

    def test_question_generator_validates_and_quarantines(self):
        chunks = [
            RetrievedChunk(
                chunk_id="c1",
                topic="Percentages",
                section="Formulas",
                source="pct.md",
                subject="aptitude",
                text="Percentage value = (Rate / 100) * Base.",
                vector_score=0.82,
                keyword_score=0.5,
                hybrid_score=0.75,
                record_type="curated_note",
                verified=True,
            )
        ]

        # Valid math-checked question -> quarantined, NOT auto-approved
        valid_payload = json.dumps(
            {
                "question_text": "What is 15% of 400?",
                "subtopic": "Basic Percentage",
                "correct_answer": "60",
                "math_verification_expr": "400 * 15 / 100",
                "step_by_step_solution": "15% of 400 = (15/100) * 400 = 60.",
                "explanation": "Multiply base by percentage/100.",
                "expected_method": "Base * (R/100)",
            }
        )
        groq_ok = FakeGroqClient([make_groq_message(valid_payload)])
        res_ok = generate_practice_question(
            topic="Percentages",
            difficulty="Easy",
            context_chunks=chunks,
            groq_client=groq_ok,
            db_path=self.db,
        )
        self.assertTrue(res_ok.ok)
        self.assertEqual(res_ok.status, "quarantined")
        self.assertEqual(res_ok.validation_status, "verified_by_math_engine")
        self.assertFalse(res_ok.approved_by_teacher)
        self.assertEqual(len(list_generated_questions(approved_only=True, db_path=self.db)), 0)
        self.assertEqual(len(list_generated_questions(approved_only=False, db_path=self.db)), 1)

        # Inconsistent math answer -> rejected
        bad_payload = json.dumps(
            {
                "question_text": "What is 15% of 400?",
                "subtopic": "Basic Percentage",
                "correct_answer": "75",
                "math_verification_expr": "400 * 15 / 100",
                "step_by_step_solution": "Wrong arithmetic claims 75.",
            }
        )
        groq_bad = FakeGroqClient([make_groq_message(bad_payload)])
        res_bad = generate_practice_question(
            topic="Percentages",
            difficulty="Easy",
            context_chunks=chunks,
            groq_client=groq_bad,
            db_path=self.db,
        )
        self.assertFalse(res_bad.ok)
        self.assertEqual(res_bad.status, "rejected")
        self.assertIn("mismatch", res_bad.validation_notes.lower())

        # Non-numeric structural check -> needs_teacher_review
        ok_non_num, status_non_num, _ = validate_generated_payload(
            {
                "question_text": "Choose the closest synonym of LUCID from Clear, Murky, Slow, Rigid.",
                "correct_answer": "Clear",
                "math_verification_expr": "",
                "step_by_step_solution": "Lucid means expressed clearly and easy to understand.",
            }
        )
        self.assertTrue(ok_non_num)
        self.assertEqual(status_non_num, "needs_teacher_review")

    def test_pretest_posttest_workflow_and_honest_comparison(self):
        # Before taking tests -> honest has_both=False
        empty_cmp = compare_pre_post_tests("stu-diag", db_path=self.db)
        self.assertFalse(empty_cmp["has_both"])

        pre_items = get_diagnostic_set("pretest")
        post_items = get_diagnostic_set("posttest")
        self.assertGreaterEqual(len(pre_items), 8)
        self.assertEqual(len(pre_items), len(post_items))

        # Submit Pre-Test with 50% accuracy (alternating right & wrong)
        pre_responses = []
        for idx, item in enumerate(pre_items):
            ans = item["answer"] if idx % 2 == 0 else "99999"
            pre_responses.append({"question_item": item, "student_answer": ans, "time_taken_s": 30.0})
        pre_report = submit_diagnostic_assessment("stu-diag", "pretest", pre_responses, db_path=self.db)
        self.assertAlmostEqual(pre_report["score_pct"], 50.0, places=1)
        self.assertTrue(pre_report["weak_topics"])

        # Still missing Post-Test -> honest has_both=False
        mid_cmp = compare_pre_post_tests("stu-diag", db_path=self.db)
        self.assertFalse(mid_cmp["has_both"])

        # Submit Post-Test with 90% accuracy (only index 0 wrong)
        post_responses = []
        for idx, item in enumerate(post_items):
            ans = "99999" if idx == 0 else item["answer"]
            post_responses.append({"question_item": item, "student_answer": ans, "time_taken_s": 18.0})
        post_report = submit_diagnostic_assessment("stu-diag", "posttest", post_responses, db_path=self.db)
        self.assertAlmostEqual(post_report["score_pct"], 90.0, places=1)

        cmp_res = compare_pre_post_tests("stu-diag", db_path=self.db)
        self.assertTrue(cmp_res["has_both"])
        self.assertAlmostEqual(cmp_res["score_delta_pct"], 40.0, places=1)
        self.assertLess(cmp_res["time_delta_s"], 0.0)
        self.assertGreater(cmp_res["mistake_reduction"], 0)

        csv_out = export_comparison_csv(cmp_res)
        json_out = export_comparison_json(cmp_res)
        self.assertIn("pretest_pct", csv_out)
        self.assertIn('"score_delta_pct": 40.0', json_out)

        # Adaptive question selection picks Easy/Medium item
        sel = select_adaptive_question("stu-diag", "Percentages", db_path=self.db)
        self.assertIsNotNone(sel)

    def test_validate_practice_bank_and_out_of_scope_question_gen_rejected(self):
        from core.assessment import validate_practice_bank

        val = validate_practice_bank()
        self.assertTrue(val["ok"], f"Practice bank validation errors: {val['errors']}")
        self.assertGreaterEqual(val["count"], 100)
        self.assertEqual(val["count"], len(load_practice_bank()))
        self.assertEqual(set(val["subjects"].keys()), {"Quantitative Aptitude", "Logical Reasoning", "Verbal Aptitude", "Mathematics"})

        groq_unused = FakeGroqClient([])
        for bad_subject, bad_topic in [
            ("Physics", "Ohm's Law"),
            ("Chemistry", "Stoichiometry"),
            ("Biology", "Photosynthesis"),
            ("History", "French Revolution"),
        ]:
            res = generate_practice_question(
                topic=bad_topic,
                subject=bad_subject,
                difficulty="Medium",
                context_chunks=[],
                groq_client=groq_unused,
                db_path=self.db,
            )
            self.assertFalse(res.ok)
            self.assertEqual(res.status, "rejected")
            self.assertEqual(res.validation_status, "out_of_scope")
        self.assertEqual(len(groq_unused.calls), 0)


if __name__ == "__main__":
    unittest.main()
