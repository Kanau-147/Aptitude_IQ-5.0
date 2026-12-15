"""Unit tests for core/evaluation.py, core/history.py, core/topics.py, and app startup syntax."""
from __future__ import annotations

import csv
import json
import py_compile
import tempfile
import unittest
from pathlib import Path

import tests.mocks  # noqa: F401
from core.evaluation import answers_match, compute_recall_at_k, evaluate, load_offtopic_set, load_test_set, save
from core.history import clear_history, delete_history_item, history_to_csv, load_history, save_history_item
from core.retrieval import RetrievedChunk
from core.solver import SolveResult, Source
from core.topics import delete_source, detect_topic
from tests.mocks import FakeGroqClient, FakeMatch, FakePineconeIndex, make_groq_message


class TestEvaluationHistoryAndTopics(unittest.TestCase):
    def test_answer_matching_variants(self):
        self.assertTrue(answers_match("Rs. 24,750", "24750"))
        self.assertTrue(answers_match("3/13", "\\frac{3}{13}"))
        self.assertTrue(answers_match("2:1", "2 : 1"))
        self.assertTrue(answers_match("4 and 5", "The roots are x=5 and x=4."))
        self.assertTrue(answers_match("105 degrees", "105°"))
        self.assertFalse(answers_match("1680", "1720"))

    def test_recall_at_k(self):
        chunks = [
            RetrievedChunk("1", "Percentages", "Formulas", "p.md", "aptitude", "txt", 0.8, 0.5, 0.75, "curated_note", False),
            RetrievedChunk("2", "Profit and Loss", "Ex 1", "pl.md", "aptitude", "txt", 0.6, 0.3, 0.55, "curated_note", False),
        ]
        self.assertEqual(compute_recall_at_k(["Percentages", "Time and Work"], chunks), 0.5)
        self.assertEqual(compute_recall_at_k(["Percentages"], chunks), 1.0)

    def test_history_persistence_delete_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            hfile = Path(tmp) / "history.jsonl"
            res = SolveResult(
                status="ok",
                question="What is 25% of 200?",
                detected_topic="Percentages",
                solution="25/100 * 200 = 50",
                final_answer="50",
                confidence="high",
                sources=[Source("Percentages", "Formulas", "pct.md", 0.8, "txt")],
                total_ms=1200.0,
                model="test-model",
            )
            e1 = save_history_item("What is 25% of 200?", res, history_file=hfile)
            save_history_item("Second question text?", res, history_file=hfile)

            loaded = load_history(hfile)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0]["result"].final_answer, "50")

            csv_text = history_to_csv(loaded)
            rows = list(csv.reader(csv_text.splitlines()))
            self.assertEqual(len(rows), 3)

            self.assertTrue(delete_history_item(e1["id"], history_file=hfile))
            self.assertEqual(len(load_history(hfile)), 1)

            clear_history(hfile)
            self.assertEqual(load_history(hfile), [])

    def test_document_deletion_preserves_other_docs(self):
        idx = FakePineconeIndex()
        idx.upsert(
            [
                {"id": "kb-a-0", "values": [0.1] * 768, "metadata": {"source": "doc_a.md", "topic": "A", "chunk": 0}},
                {"id": "kb-a-1", "values": [0.1] * 768, "metadata": {"source": "doc_a.md", "topic": "A", "chunk": 1}},
                {"id": "kb-b-0", "values": [0.1] * 768, "metadata": {"source": "doc_b.md", "topic": "B", "chunk": 0}},
            ]
        )
        removed = delete_source("doc_a.md", index=idx)
        self.assertEqual(removed, 2)
        self.assertNotIn("kb-a-0", idx.records)
        self.assertIn("kb-b-0", idx.records)

    def test_evaluation_pipeline_and_exports(self):
        idx = FakePineconeIndex()
        note = {"text": "25% of N = 18 => N = 72", "topic": "Percentages", "section": "Percentages", "source": "pct.md", "chunk": 0}
        idx.query_responses = [
            [FakeMatch("n1", 0.82, note)],
            [FakeMatch("n1", 0.82, note)],
            # Off-topic query (low score -> refused)
            [FakeMatch("o1", 0.20, {"text": "Other", "topic": "Other"})],
            [],
        ]
        groq = FakeGroqClient(
            [
                make_groq_message("### Concept Used\nPercentage [1]\n### Step-by-Step Solution\n72\n### Calculator Verification\nExact\n### Final Answer\n72"),
                make_groq_message('{"grounded": true}'),
            ]
        )
        # Patch embed and offtopic set size via direct unit test args
        from unittest.mock import patch

        sample_items = [
            {"id": 1, "topic": "Percentages", "question": "25% of a number is 18. Find the number.", "answer": "72", "relevant_sections": ["Percentages"], "provenance": "prepared_with_kb"}
        ]
        with patch("core.retrieval.embed", return_value=[[0.1] * 768]), patch(
            "core.evaluation.load_offtopic_set", return_value=[{"id": "off-1", "question": "Who won FIFA 2022?"}]
        ), patch.dict("os.environ", {"GROQ_API_KEY": "test-key"}):
            results, summary = evaluate(sample_items, judge=True, offtopic=True, index=idx, groq_client=groq)
            self.assertEqual(summary["answer_accuracy"], 1.0)
            self.assertEqual(summary["refusal_rate"], 1.0)
            self.assertEqual(summary["groundedness"], 1.0)

            with tempfile.TemporaryDirectory() as tmp:
                csv_p, json_p = save(results, summary, results_dir=Path(tmp))
                self.assertTrue(csv_p.exists())
                self.assertTrue(json_p.exists())
                parsed = json.loads(json_p.read_text(encoding="utf-8"))
                self.assertEqual(parsed["summary"]["questions"], 1)

    def test_datasets_and_topic_detection_and_app_syntax(self):
        from core.topics import APPROVED_SUBJECTS, TOPIC_TO_SUBJECT, check_subject_scope

        test_items = load_test_set()
        offtopic_items = load_offtopic_set()
        self.assertGreaterEqual(len(test_items), 24)
        self.assertGreaterEqual(len(offtopic_items), 28)

        for item in test_items:
            self.assertIn(item.get("subject"), APPROVED_SUBJECTS)
            self.assertIn(item.get("topic"), TOPIC_TO_SUBJECT)

        off_cats = {o.get("category") for o in offtopic_items}
        for required_cat in ("Physics", "Chemistry", "Biology", "History"):
            self.assertIn(required_cat, off_cats)
            cat_items = [o for o in offtopic_items if o.get("category") == required_cat]
            for o in cat_items:
                res = check_subject_scope(o["question"])
                self.assertFalse(res.allowed, f"Expected scope rejection for {required_cat}: {o['question']}")

        self.assertEqual(detect_topic("Find the compound interest on Rs. 8000")["topic"], "Simple and Compound Interest")

        root = Path(__file__).resolve().parent.parent
        for pyfile in [root / "app.py", *(root / "core").glob("*.py"), *(root / "pages").glob("*.py"), *(root / "scripts").glob("*.py")]:
            py_compile.compile(str(pyfile), doraise=True)


if __name__ == "__main__":
    unittest.main()
