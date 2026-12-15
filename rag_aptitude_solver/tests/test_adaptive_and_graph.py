"""Unit tests for core/adaptive.py and core/concept_graph.py."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import tests.mocks  # noqa: F401
from core.adaptive import (
    MASTERY_DISCLAIMER,
    adapt_difficulty,
    compute_topic_mastery,
    refresh_student_topic_mastery,
)
from core.concept_graph import (
    add_prerequisite_edge,
    build_concept_graph,
    generate_learning_path,
    remove_prerequisite_edge,
    would_create_cycle,
)
from core.student_db import create_or_get_student, init_db, record_attempt


class TestAdaptiveAndConceptGraph(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "adaptive_test.db"
        init_db(self.db)
        create_or_get_student("stu-1", "Adaptive Learner", db_path=self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_correct_cannot_inflate_mastery_to_proficient(self):
        res = compute_topic_mastery(
            "Percentages",
            [{"difficulty": "Medium", "is_correct": True, "hints_used": 0, "mistake_category": ""}],
            current_difficulty="Medium",
        )
        self.assertLess(res.mastery_score, 45.0)
        self.assertEqual(res.status, "Learning")
        self.assertIn("not a scientific iq", MASTERY_DISCLAIMER.lower())

    def test_proficient_after_consistent_evidence(self):
        attempts = [
            {"difficulty": "Hard", "is_correct": True, "hints_used": 0, "mistake_category": ""},
            {"difficulty": "Hard", "is_correct": True, "hints_used": 0, "mistake_category": ""},
            {"difficulty": "Medium", "is_correct": True, "hints_used": 0, "mistake_category": ""},
            {"difficulty": "Medium", "is_correct": True, "hints_used": 0, "mistake_category": ""},
            {"difficulty": "Easy", "is_correct": True, "hints_used": 0, "mistake_category": ""},
        ]
        res = compute_topic_mastery("Percentages", attempts, current_difficulty="Hard")
        self.assertGreaterEqual(res.mastery_score, 90.0)
        self.assertEqual(res.status, "Proficient")

    def test_adaptive_difficulty_no_abrupt_drop_on_single_error(self):
        # Single mistake on Medium should NOT drop to Easy immediately
        one_err = [
            {"difficulty": "Medium", "is_correct": False, "hints_used": 0},
            {"difficulty": "Medium", "is_correct": True, "hints_used": 0},
            {"difficulty": "Medium", "is_correct": True, "hints_used": 0},
        ]
        d1 = adapt_difficulty(one_err, current_difficulty="Medium")
        self.assertEqual(d1.next_difficulty, "Medium")
        self.assertFalse(d1.changed)

        # Two consecutive errors on Medium SHOULD step down to Easy
        two_err = [
            {"difficulty": "Medium", "is_correct": False, "hints_used": 0},
            {"difficulty": "Medium", "is_correct": False, "hints_used": 0},
            {"difficulty": "Medium", "is_correct": True, "hints_used": 0},
        ]
        d2 = adapt_difficulty(two_err, current_difficulty="Medium")
        self.assertEqual(d2.next_difficulty, "Easy")
        self.assertTrue(d2.changed)

        # Promotion Easy -> Medium on 2 correct Easy
        promo = adapt_difficulty(
            [
                {"difficulty": "Easy", "is_correct": True, "hints_used": 0},
                {"difficulty": "Easy", "is_correct": True, "hints_used": 0},
            ],
            current_difficulty="Easy",
        )
        self.assertEqual(promo.next_difficulty, "Medium")

    def test_concept_graph_cycle_detection_and_prerequisite_path(self):
        graph = build_concept_graph(self.db)
        prereqs = graph.ancestors("Compound Interest")
        self.assertIn("Percentages", prereqs)
        self.assertIn("Simple Interest", prereqs)

        # Adding Compound Interest -> Percentages must be rejected as a cycle
        self.assertTrue(would_create_cycle("Compound Interest", "Percentages", db_path=self.db))
        ok, msg = add_prerequisite_edge("Compound Interest", "Percentages", "Invalid cycle", db_path=self.db)
        self.assertFalse(ok)
        self.assertIn("cycle", msg.lower())

        # Valid new edge + removal
        ok_add, _ = add_prerequisite_edge("Percentages", "Custom Data Interpretation", "Uses % comparisons", db_path=self.db)
        self.assertTrue(ok_add)
        self.assertTrue(remove_prerequisite_edge("Percentages", "Custom Data Interpretation", db_path=self.db))

        # Student weak in Compound Interest gets Percentages/Simple Interest scheduled first
        for _ in range(2):
            record_attempt(
                "stu-1",
                question_text="CI problem",
                topic="Compound Interest",
                difficulty="Medium",
                selected_answer="1600",
                verified_answer="1680",
                is_correct=False,
                mistake_category="Incorrect formula selection",
                db_path=self.db,
            )
        refresh_student_topic_mastery("stu-1", "Compound Interest", db_path=self.db)

        plan = generate_learning_path("stu-1", db_path=self.db)
        ordered_topics = [s.topic for s in plan["steps"]]
        self.assertIn("Compound Interest", ordered_topics)
        self.assertIn("Percentages", ordered_topics)
        self.assertLess(ordered_topics.index("Percentages"), ordered_topics.index("Compound Interest"))


if __name__ == "__main__":
    unittest.main()
