"""Unit tests for core/mistakes.py (8 categories + probable vs confirmed diagnosis)."""
from __future__ import annotations

import unittest

import tests.mocks  # noqa: F401
from core.mistakes import MISTAKE_CATEGORIES, analyze_mistake
from tests.mocks import FakeGroqClient, make_groq_message


class TestMistakeDetection(unittest.TestCase):
    def test_exact_match_is_correct(self):
        res = analyze_mistake(
            question="What is 25% of 320?",
            student_answer="80",
            verified_answer="80",
            topic="Percentages",
        )
        self.assertTrue(res.is_correct)
        self.assertEqual(res.mistake_category, "")

    def test_probable_when_working_steps_omitted(self):
        res = analyze_mistake(
            question="Find compound interest on Rs. 8,000 at 10% for 2 years compounded annually.",
            student_answer="1600",
            verified_answer="1680",
            topic="Compound Interest",
            working_steps="",
        )
        self.assertFalse(res.is_correct)
        self.assertEqual(res.diagnosis_certainty, "probable")
        self.assertIn("probable", res.disclaimer.lower())
        self.assertEqual(res.mistake_category, "Incorrect formula selection")

    def test_confirmed_calculation_error_via_calculator(self):
        res = analyze_mistake(
            question="An item is bought for Rs. 500 and sold for Rs. 625. Find the profit percentage.",
            student_answer="27%",
            verified_answer="25%",
            topic="Profit and Loss",
            working_steps="Profit = 625 - 500 = 135; Profit % = 135 / 500 * 100 = 27",
        )
        self.assertFalse(res.is_correct)
        self.assertEqual(res.diagnosis_certainty, "confirmed")
        self.assertEqual(res.mistake_category, "Calculation error")
        self.assertTrue(res.detected_arithmetic_issues)

    def test_confirmed_unit_conversion_error(self):
        res = analyze_mistake(
            question="Convert 72 km/h into m/s.",
            student_answer="129.6",
            verified_answer="20",
            topic="Time, Speed and Distance",
            working_steps="72 * 18/5 = 259.2",
        )
        self.assertEqual(res.diagnosis_certainty, "confirmed")
        self.assertEqual(res.mistake_category, "Unit conversion error")

    def test_confirmed_question_interpretation_and_algebraic_and_rounding(self):
        # Question interpretation (Amount vs CI)
        res_qi = analyze_mistake(
            question="Find compound interest on Rs. 1,000 at 10% for 2 years.",
            student_answer="1210",
            verified_answer="210",
            topic="Compound Interest",
            working_steps="Amount = 1000 * 1.21 = 1210",
        )
        self.assertEqual(res_qi.mistake_category, "Question interpretation error")

        # Algebraic error (opposite sign on sum of roots)
        res_alg = analyze_mistake(
            question="Find the sum of the roots of x^2 - 9x + 20 = 0.",
            student_answer="-9",
            verified_answer="9",
            topic="Quadratic Equations",
            working_steps="",
        )
        self.assertEqual(res_alg.mistake_category, "Algebraic error")

        # Rounding / approximation error (close within 2%)
        res_rnd = analyze_mistake(
            question="Find final amount.",
            student_answer="99.5",
            verified_answer="100",
            topic="Percentages",
            working_steps="",
        )
        self.assertEqual(res_rnd.mistake_category, "Rounding or approximation error")

        # Logical reasoning
        res_log = analyze_mistake(
            question="Find next number in series: 3, 7, 11, 15, ?",
            student_answer="20",
            verified_answer="19",
            topic="Number Series",
            working_steps="Added 5 at the end",
        )
        self.assertEqual(res_log.mistake_category, "Incorrect logical reasoning")
        self.assertEqual(len(MISTAKE_CATEGORIES), 8)

    def test_optional_llm_refinement_uses_client(self):
        fake_llm = FakeGroqClient(
            [
                make_groq_message(
                    '{"mistake_category": "Conceptual misunderstanding", '
                    '"what_went_wrong": "Used additive growth.", '
                    '"why_it_went_wrong": "Compounding is multiplicative."}'
                )
            ]
        )
        res = analyze_mistake(
            question="Find CI on 1000 at 10% for 2 years.",
            student_answer="200",
            verified_answer="210",
            topic="Compound Interest",
            working_steps="Used simple addition 100 + 100 = 200",
            use_llm=True,
            groq_client=fake_llm,
        )
        self.assertEqual(res.mistake_category, "Conceptual misunderstanding")
        self.assertEqual(res.what_went_wrong, "Used additive growth.")

    def test_precedence_formula_and_interpretation_beat_calculation_fallback(self):
        # Profit % divided by SP (625) instead of CP (500) -> 20% instead of 25%
        res_pl = analyze_mistake(
            question="An item is bought for Rs. 500 and sold for Rs. 625. Find the profit percentage.",
            student_answer="20%",
            verified_answer="25%",
            topic="Profit and Loss",
            working_steps="",
        )
        self.assertEqual(res_pl.mistake_category, "Incorrect formula selection")

        # Same with steps showing division by SP
        res_pl_steps = analyze_mistake(
            question="An item is bought for Rs. 500 and sold for Rs. 625. Find the profit percentage.",
            student_answer="20%",
            verified_answer="25%",
            topic="Profit and Loss",
            working_steps="Profit = 625 - 500 = 125; Profit % = 125 / 625 * 100 = 20",
        )
        self.assertEqual(res_pl_steps.mistake_category, "Incorrect formula selection")

        # Price-consumption inverse percentage: student entered 25% directly instead of 20%
        res_pct = analyze_mistake(
            question="If the price of sugar increases by 25%, by what percentage must consumption be reduced to keep total expenditure unchanged?",
            student_answer="25%",
            verified_answer="20%",
            topic="Percentages",
            working_steps="",
        )
        self.assertEqual(res_pct.mistake_category, "Incorrect formula selection")

        # Time and Work: averaging days (15 + 10)/2 = 12.5 instead of 6
        res_tw = analyze_mistake(
            question="A can do a piece of work in 15 days and B in 10 days. How long will they take together?",
            student_answer="12.5",
            verified_answer="6",
            topic="Time and Work",
            working_steps="(15 + 10) / 2 = 12.5",
        )
        self.assertEqual(res_tw.mistake_category, "Incorrect formula selection")

        # Opposite ratio share (3:2 of 500 -> smaller 200 vs larger 300)
        res_ratio = analyze_mistake(
            question="Divide 500 in the ratio 3:2. Find the larger share.",
            student_answer="200",
            verified_answer="300",
            topic="Ratio and Proportion",
            working_steps="",
        )
        self.assertEqual(res_ratio.mistake_category, "Question interpretation error")


if __name__ == "__main__":
    unittest.main()
