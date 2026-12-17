"""Unit tests for core/student_db.py (SQLite persistence, privacy scoping, quarantine, aggregate stats)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import tests.mocks  # noqa: F401
from core.student_db import (
    create_or_get_student,
    get_aggregate_class_analytics,
    get_learning_activities,
    get_student_attempts,
    init_db,
    list_generated_questions,
    log_learning_activity,
    record_attempt,
    sanitize_student_id,
    save_generated_question,
    set_generated_question_approval,
    update_student_goal,
)


class TestStudentDB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test_aptitudeiq.db"
        init_db(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sanitize_student_id_and_goal_update(self):
        self.assertEqual(sanitize_student_id("Stu One!@#"), "stu-one")
        with self.assertRaises(ValueError):
            sanitize_student_id("!")
        create_or_get_student("alice-01", "Alice Learner", "Crack Placements", db_path=self.db)
        self.assertTrue(update_student_goal("alice-01", "Master Calculus", db_path=self.db))

    def test_student_privacy_isolation_between_profiles(self):
        create_or_get_student("stu-alpha", "Alpha", db_path=self.db)
        create_or_get_student("stu-beta", "Beta", db_path=self.db)

        record_attempt(
            "stu-alpha",
            question_text="25% of 200?",
            topic="Percentages",
            difficulty="Easy",
            selected_answer="50",
            verified_answer="50",
            is_correct=True,
            db_path=self.db,
        )
        record_attempt(
            "stu-beta",
            question_text="10% of 500?",
            topic="Percentages",
            difficulty="Easy",
            selected_answer="40",
            verified_answer="50",
            is_correct=False,
            mistake_category="Calculation error",
            db_path=self.db,
        )

        alpha_attempts = get_student_attempts("stu-alpha", db_path=self.db)
        beta_attempts = get_student_attempts("stu-beta", db_path=self.db)
        self.assertEqual(len(alpha_attempts), 1)
        self.assertEqual(alpha_attempts[0]["selected_answer"], "50")
        self.assertEqual(len(beta_attempts), 1)
        self.assertEqual(beta_attempts[0]["selected_answer"], "40")

    def test_quarantine_and_teacher_approval(self):
        qid = save_generated_question(
            topic="Percentages",
            subtopic="Basics",
            difficulty="Easy",
            question_text="What is 20% of 250?",
            correct_answer="50",
            math_verification_expr="250 * 20 / 100",
            step_by_step_solution="250 * 0.2 = 50",
            validation_status="verified_by_math_engine",
            db_path=self.db,
        )
        self.assertEqual(len(list_generated_questions(approved_only=True, db_path=self.db)), 0)
        self.assertEqual(len(list_generated_questions(approved_only=False, db_path=self.db)), 1)

        self.assertTrue(set_generated_question_approval(qid, True, reviewer="prof-kumar", db_path=self.db))
        approved = list_generated_questions(approved_only=True, db_path=self.db)
        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0]["reviewer"], "prof-kumar")

    def test_learning_activities_and_aggregate_analytics(self):
        create_or_get_student("stu-1", "Learner 1", db_path=self.db)
        log_learning_activity("stu-1", topic="Time and Work", subtopic="LCM method", status="completed", db_path=self.db)
        acts = get_learning_activities("stu-1", db_path=self.db)
        self.assertEqual(len(acts), 1)

        record_attempt(
            "stu-1",
            question_text="CI problem",
            topic="Compound Interest",
            difficulty="Medium",
            selected_answer="1600",
            verified_answer="1680",
            is_correct=False,
            mistake_category="Incorrect formula selection",
            time_taken_s=45.0,
            db_path=self.db,
        )
        agg = get_aggregate_class_analytics(db_path=self.db)
        self.assertGreaterEqual(agg["total_attempts"], 1)
        self.assertEqual(agg["mistake_distribution"][0]["mistake_category"], "Incorrect formula selection")

    def test_automatic_backup_and_v1_migration_preserves_existing_records(self):
        import sqlite3
        from core.db_migrations import CURRENT_SCHEMA_VERSION, _V1_BASE_SCHEMA, migrate_db, sync_practice_bank_to_db
        from core.student_db import get_student_mastery_map, list_question_bank

        with tempfile.TemporaryDirectory() as tmp:
            legacy_db = Path(tmp) / "aptitudeiq.db"
            conn = sqlite3.connect(str(legacy_db))
            conn.executescript(_V1_BASE_SCHEMA)
            conn.execute(
                "INSERT INTO students(student_id, display_name, created_at, current_goal) VALUES (?, ?, ?, ?)",
                ("legacy-stu", "Legacy Student", "2026-01-01 10:00:00", "Quant Mastery"),
            )
            conn.execute(
                """
                INSERT INTO attempts(student_id, question_text, topic, difficulty, selected_answer, verified_answer, is_correct, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("legacy-stu", "25% of 200?", "Percentages", "Easy", "50", "50", 1, "2026-01-01 10:05:00"),
            )
            conn.execute(
                """
                INSERT INTO topic_mastery(student_id, topic, mastery_score, status, current_difficulty, attempts_count, correct_count, recent_streak, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("legacy-stu", "Percentages", 72.0, "Improving", "Medium", 4, 3, 2, "2026-01-01 10:06:00"),
            )
            conn.execute(
                """
                INSERT INTO generated_questions(id, topic, subtopic, difficulty, question_text, correct_answer, step_by_step_solution, validation_status, approved_by_teacher, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("gen-legacy1", "Quadratic Equations", "Roots", "Medium", "Find roots of x^2-5x+6=0", "2 and 3", "Factor (x-2)(x-3)", "verified_by_math_engine", 1, "2026-01-01 10:07:00"),
            )
            conn.commit()
            conn.close()

            report = migrate_db(legacy_db)
            self.assertEqual(report.previous_version, 1)
            self.assertEqual(report.current_version, CURRENT_SCHEMA_VERSION)
            self.assertIsNotNone(report.backup_path)
            self.assertTrue(report.backup_path.exists())
            self.assertEqual(report.backup_path.parent, legacy_db.parent / "backups")

            # Verify backup actually preserves pre-migration student row
            bconn = sqlite3.connect(str(report.backup_path))
            b_stu = bconn.execute("SELECT student_id FROM students").fetchall()
            bconn.close()
            self.assertEqual([r[0] for r in b_stu], ["legacy-stu"])

            # Verify migrated DB preserved all existing records and backfilled subjects/counts
            attempts = get_student_attempts("legacy-stu", db_path=legacy_db)
            self.assertEqual(len(attempts), 1)
            self.assertEqual(attempts[0]["subject"], "Quantitative Aptitude")

            mastery = get_student_mastery_map("legacy-stu", db_path=legacy_db)
            self.assertEqual(mastery["Percentages"]["subject"], "Quantitative Aptitude")
            self.assertEqual(mastery["Percentages"]["incorrect_count"], 1)

            gen = list_generated_questions(approved_only=True, db_path=legacy_db)
            self.assertEqual(len(gen), 1)
            self.assertEqual(gen[0]["subject"], "Mathematics")
            self.assertEqual(gen[0]["approval_status"], "approved")

            # Verify question_bank synced idempotently from practice_bank.json
            from core.assessment import load_practice_bank

            expected_count = len(load_practice_bank())
            self.assertGreaterEqual(expected_count, 100)
            qb_first = list_question_bank(db_path=legacy_db)
            self.assertEqual(len(qb_first), expected_count)
            sync_practice_bank_to_db(legacy_db)
            qb_second = list_question_bank(db_path=legacy_db)
            self.assertEqual(len(qb_second), expected_count)

    def test_mistake_records_learning_paths_and_revision_schedule(self):
        from core.student_db import (
            get_learning_path_items,
            get_mistake_records,
            get_revision_schedule,
            save_learning_path_items,
            upsert_revision_item,
        )

        create_or_get_student("stu-track", "Tracker", db_path=self.db)
        record_attempt(
            "stu-track",
            question_id="ci-m1",
            question_text="Find CI on 8000 at 10% for 2 years.",
            subject="Quantitative Aptitude",
            topic="Compound Interest",
            difficulty="Medium",
            selected_answer="1600",
            verified_answer="1680",
            is_correct=False,
            mistake_category="Incorrect formula selection",
            mistake_confidence="confirmed",
            mistake_reason="Used SI formula instead of CI.",
            db_path=self.db,
        )
        mistakes = get_mistake_records("stu-track", db_path=self.db)
        self.assertEqual(len(mistakes), 1)
        self.assertEqual(mistakes[0]["subject"], "Quantitative Aptitude")
        self.assertEqual(mistakes[0]["mistake_category"], "Incorrect formula selection")

        save_learning_path_items(
            "stu-track",
            [{"topic": "Percentages", "recommended_order": 1, "step_kind": "prerequisite"}, {"topic": "Compound Interest", "recommended_order": 2, "step_kind": "practice"}],
            db_path=self.db,
        )
        lp = get_learning_path_items("stu-track", db_path=self.db)
        self.assertEqual([x["topic"] for x in lp], ["Percentages", "Compound Interest"])

        upsert_revision_item(
            "stu-track",
            topic="Compound Interest",
            scheduled_date="2026-12-15",
            revision_status="due",
            performance_score=40.0,
            interval_days=2,
            db_path=self.db,
        )
        rev = get_revision_schedule("stu-track", db_path=self.db)
        self.assertEqual(len(rev), 1)
        self.assertEqual(rev[0]["interval_days"], 2)


if __name__ == "__main__":
    unittest.main()
