"""Unit tests for core/solver.py (validation, retrieval threshold, tools, fallback, citations)."""
from __future__ import annotations

import os
import unittest

import tests.mocks  # noqa: F401
from core.clients import PermanentAPIError, chat_completion_with_fallback
from core.solver import answer, parse_response, prepare, solve
from tests.mocks import FakeGroqClient, FakeMatch, FakePineconeIndex, make_groq_message


class _RateLimitErr(Exception):
    status_code = 429


class _AuthErr(Exception):
    status_code = 401


class TestSolver(unittest.TestCase):
    def setUp(self):
        self._old_key = os.environ.get("GROQ_API_KEY")
        os.environ["GROQ_API_KEY"] = "test-key-placeholder"

    def tearDown(self):
        if self._old_key is None:
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = self._old_key

    def test_empty_and_invalid_questions(self):
        for bad in ["", "   ", "hi", "1234567890", "x" * 3500, "__import__('os').system('ls')"]:
            res = prepare(bad)
            self.assertEqual(res.status, "invalid", f"Expected invalid for {bad!r}")

    def test_insufficient_context_below_threshold(self):
        idx = FakePineconeIndex()
        idx.query_responses = [
            [FakeMatch("m1", 0.25, {"text": "Unrelated topic", "topic": "Other", "chunk": 0})],
            [FakeMatch("m2", 0.22, {"question": "Random GK", "topic": "GK"})],
        ]
        res = solve("Who won the 2022 World Cup final match?", index=idx, query_vector=[0.1] * 768)
        self.assertEqual(res.status, "insufficient")

    def test_tool_calling_and_citation_validation(self):
        idx = FakePineconeIndex()
        note_md = {"text": "CI Formula: A = P(1+R/100)^T", "topic": "Simple and Compound Interest", "section": "Formulas", "source": "si_ci.md", "chunk": 0}
        idx.query_responses = [
            [FakeMatch("n1", 0.78, note_md), FakeMatch("n2", 0.70, {**note_md, "section": "Ex 1", "chunk": 1})],
            [FakeMatch("n1", 0.78, note_md)],
        ]
        groq = FakeGroqClient(
            [
                make_groq_message(
                    "",
                    tool_calls=[{"id": "tc1", "name": "calculate", "arguments": '{"expression": "8000 * (1 + 10/100)^2 - 8000"}'}],
                ),
                make_groq_message(
                    "### Concept Used\nCompound interest formula [1][99].\n\n"
                    "### Step-by-Step Solution\n1. $CI = 1680$.\n\n"
                    "### Calculator Verification\nPython computed 1680.\n\n"
                    "### Final Answer\nRs. 1,680"
                ),
            ]
        )
        res = solve(
            "A sum of Rs. 8,000 is lent at 10% per annum compound interest for 2 years. Find CI.",
            index=idx,
            groq_client=groq,
            query_vector=[0.2] * 768,
        )
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.final_answer, "Rs. 1,680")
        self.assertEqual(res.confidence, "high")
        self.assertEqual(res.calculations, [("8000 * (1 + 10/100)^2 - 8000", "1680")])
        self.assertNotIn("[99]", res.solution)
        self.assertTrue(res.citation_warnings)

    def test_out_of_scope_subjects_rejected_before_llm_and_insufficient_context_reply(self):
        idx = FakePineconeIndex()
        groq_unused = FakeGroqClient([])
        for q in [
            "Explain quantum tunneling in semiconductors.",
            "Calculate the molarity and enthalpy of a chemical equation.",
            "Describe how chlorophyll and mitochondria work during photosynthesis.",
            "Analyze the causes of the French Revolution.",
        ]:
            res = solve(q, index=idx, groq_client=groq_unused, query_vector=[0.1] * 768)
            self.assertEqual(res.status, "insufficient")
        self.assertEqual(len(groq_unused.calls), 0)

        note_md = {"text": "Quadratic basics notes", "topic": "Quadratic Equations", "section": "Basics", "source": "qe.md", "chunk": 0}
        idx.query_responses = [[FakeMatch("n1", 0.65, note_md)], [FakeMatch("n1", 0.65, note_md)]]
        groq = FakeGroqClient([make_groq_message("INSUFFICIENT_CONTEXT")])
        res = solve(
            "Find the discriminant of the cubic polynomial x^3 - 2x + 1 = 0 using quadratic formulas.",
            index=idx,
            groq_client=groq,
            query_vector=[0.1] * 768,
        )
        self.assertEqual(res.status, "insufficient")
        self.assertEqual(len(groq.calls), 1)

    def test_model_fallback_and_auth_no_retry(self):
        groq_fallback = FakeGroqClient([_RateLimitErr("rate limit"), make_groq_message("OK")])
        resp = chat_completion_with_fallback(
            [{"role": "user", "content": "hi"}],
            client=groq_fallback,
        )
        self.assertTrue(resp.fallback_triggered)
        self.assertEqual(len(groq_fallback.calls), 2)

        groq_auth = FakeGroqClient([_AuthErr("invalid api key")])
        with self.assertRaises(PermanentAPIError):
            chat_completion_with_fallback([{"role": "user", "content": "hi"}], client=groq_auth)
        self.assertEqual(len(groq_auth.calls), 1)

    def test_followup_and_parse_response(self):
        from core.solver import _expand_followup_query

        sol, ans, warns = parse_response(
            "### Concept Used\nRate [1]\n### Step-by-Step Solution\n\\(x = 5\\)\n### Final Answer\n5",
            num_sources=1,
        )
        self.assertIn("$x = 5$", sol)
        self.assertEqual(ans, "5")
        self.assertEqual(warns, [])

        sol2, ans2, _ = parse_response(
            "### Concept Used\n$1\\\n\\text{m/s} = \\frac{18}{5}\\ \\text{km/h}$\n"
            "### Step-by-Step Solution\n$$\n\\text{Speed} = \\frac{240}{12}\n$$\n"
            "### Final Answer\n$$\n72\\ \\text{km/h}\n$$",
            num_sources=0,
        )
        self.assertIn("$1\\ \\text{m/s} = \\frac{18}{5}\\ \\text{km/h}$", sol2)
        self.assertEqual(ans2, "72 km/h")

        expanded = _expand_followup_query(
            "Why?",
            [{"role": "user", "content": "Find CI on Rs 8000 at 10% for 2 years."}],
        )
        self.assertIn("8000", expanded)
        self.assertIn("Why?", expanded)

    def test_api_failure_returns_safe_error_status(self):
        from unittest.mock import patch

        idx = FakePineconeIndex()
        note_md = {"text": "Rate notes", "topic": "Time and Work", "section": "Formulas", "source": "tw.md", "chunk": 0}
        idx.query_responses = [[FakeMatch("n1", 0.75, note_md)], [FakeMatch("n1", 0.75, note_md)]]
        failing_groq = FakeGroqClient([ConnectionError("Network unreachable")] * 15)
        with patch("core.clients.time.sleep", return_value=None):
            res = solve("A and B complete work in 10 days.", index=idx, groq_client=failing_groq, query_vector=[0.1] * 768)
        self.assertEqual(res.status, "error")
        self.assertIn("failed", res.message.lower())


if __name__ == "__main__":
    unittest.main()
