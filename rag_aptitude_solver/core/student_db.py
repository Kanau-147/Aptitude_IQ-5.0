"""SQLite persistence layer for AptitudeIQ student learning profiles, attempts, mastery,
concept prerequisite edges, quarantined AI-generated questions, question bank,
mistake records, learning paths, revision schedules, exam sessions, and assessments.

Privacy & Security Design:
- Uses parameterized SQL (`?` placeholders) exclusively; zero string interpolation of user data.
- Stores non-PII local student identifiers (`student_id`, display label, learning goal).
- Every student-facing query scopes strictly by `student_id` so one student never sees another
  student's private attempt history.
- Teacher/Admin analytics provide aggregate anonymized summaries across learners.
- Opens short-lived connections inside context managers so Windows file handles close cleanly.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from core.config import load_settings
from core.db_migrations import (
    CURRENT_SCHEMA_VERSION,
    get_schema_version,
    migrate_db,
    sync_practice_bank_to_db,
)
from core.topics import detect_topic, normalize_subject

DEFAULT_CONCEPT_EDGES: list[tuple[str, str, str, float]] = [
    ("Number System & Fractions", "Percentages", "Fractions and decimals convert directly to percentages.", 1.0),
    ("Number System & Fractions", "HCF and LCM", "Prime factorization and divisibility underpin HCF/LCM.", 1.0),
    ("Number System & Fractions", "Ratio and Proportion", "Ratios express multiplicative comparisons between quantities.", 1.0),
    ("Percentages", "Profit and Loss", "Profit % and discount % are percentage changes on CP or MP.", 1.0),
    ("Percentages", "Simple Interest", "Simple interest applies percentage rate linearly over time.", 1.0),
    ("Simple Interest", "Compound Interest", "Compound interest builds on simple interest with compounding.", 1.0),
    ("Percentages", "Compound Interest", "Successive percentage growth explains compounding factor (1 + r/100)^n.", 1.0),
    ("Percentages", "Averages", "Weighted averages and percentage shifts share base-value reasoning.", 0.7),
    ("Ratio and Proportion", "Time and Work", "Work rates vary inversely with days and proportionally with efficiency.", 1.0),
    ("Time and Work", "Pipes and Cisterns", "Inlet/outlet pipe problems extend work-rate addition and subtraction.", 1.0),
    ("Ratio and Proportion", "Time, Speed and Distance", "Constant distance implies inverse speed-time ratio.", 1.0),
    ("Number Series", "Arithmetic Progressions", "Constant-difference number series generalize to AP nth term and sum.", 1.0),
    ("Quadratic Equations", "Limits and Derivatives", "Factorization and polynomial roots simplify indeterminate limits.", 0.9),
    ("Sets, Relations and Functions", "Limits and Derivatives", "Domain, continuity, and function behavior underlie limits.", 1.0),
    ("Limits and Derivatives", "Integrals and Applications", "Integration reverses differentiation via antiderivatives.", 1.0),
]

_VALID_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{1,47}$")


def sanitize_student_id(raw_id: str) -> str:
    """Normalize a local non-PII student identifier."""
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "-", (raw_id or "").strip()).strip("-_")
    if len(cleaned) < 2:
        raise ValueError("Student ID must contain at least 2 alphanumeric characters.")
    return cleaned[:48].lower()


def _resolve_db_path(db_path: Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else load_settings().db_path


def _resolve_subject(topic: str, explicit_subject: str = "", fallback_text: str = "") -> str:
    norm = normalize_subject(explicit_subject, topic=topic)
    if norm:
        return norm
    return detect_topic(f"{topic} {fallback_text}".strip())["subject"]


@contextmanager
def _connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = _resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _needs_schema_init(target: Path) -> bool:
    if not target.exists() or target.stat().st_size == 0:
        return True
    conn = sqlite3.connect(str(target), timeout=15.0)
    try:
        if get_schema_version(conn) < CURRENT_SCHEMA_VERSION:
            return True
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        return not {
            "students",
            "attempts",
            "question_bank",
            "mistake_records",
            "revision_schedule",
            "user_accounts",
            "auth_sessions",
        }.issubset(tables)
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> Path:
    """Initialize SQLite schema safely via versioned migrations and seed baseline records."""
    target = _resolve_db_path(db_path)
    if _needs_schema_init(target):
        migrate_db(target, sync_bank=True)

    with _connect(target) as conn:
        # Seed default concept edges only if table is empty
        edge_count = conn.execute("SELECT COUNT(*) FROM concept_edges").fetchone()[0]
        if edge_count == 0:
            conn.executemany(
                """
                INSERT OR IGNORE INTO concept_edges(source_topic, target_topic, relationship_note, weight)
                VALUES (?, ?, ?, ?)
                """,
                DEFAULT_CONCEPT_EDGES,
            )

        # Seed default local demo profile if no students exist
        stu_count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if stu_count == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                INSERT INTO students(student_id, display_name, created_at, current_goal)
                VALUES (?, ?, ?, ?)
                """,
                ("demo-student", "Demo Learner (Local Profile)", now, "Placement Aptitude Readiness"),
            )

        qb_count = conn.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0]
        if qb_count == 0:
            sync_practice_bank_to_db(target, conn=conn)
    return target


# --------------------------------------------------------------------------- #
# Student Profile CRUD (Non-PII, Scoped by student_id)
# --------------------------------------------------------------------------- #
def create_or_get_student(
    student_id: str,
    display_name: str = "",
    current_goal: str = "Placement Aptitude Mastery",
    db_path: Path | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    label = (display_name or sid).strip()[:80]
    goal = (current_goal or "").strip()[:140]

    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT student_id, display_name, created_at, current_goal, current_profile FROM students WHERE student_id = ?",
            (sid,),
        ).fetchone()
        if row is not None:
            return dict(row)
        conn.execute(
            "INSERT INTO students(student_id, display_name, created_at, current_goal) VALUES (?, ?, ?, ?)",
            (sid, label, now, goal),
        )
        return {
            "student_id": sid,
            "display_name": label,
            "created_at": now,
            "current_goal": goal,
            "current_profile": "standard",
        }


def update_student_goal(student_id: str, current_goal: str, db_path: Path | None = None) -> bool:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE students SET current_goal = ? WHERE student_id = ?",
            (current_goal.strip()[:140], sid),
        )
        return cur.rowcount > 0


def get_student(student_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT student_id, display_name, created_at, current_goal, current_profile FROM students WHERE student_id = ?",
            (sid,),
        ).fetchone()
        return dict(row) if row else None


def list_students(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return local profile selector list (non-PII IDs & display labels only)."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT student_id, display_name, created_at, current_goal, current_profile FROM students ORDER BY created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Attempts, Mistake Records & Topic Mastery
# --------------------------------------------------------------------------- #
def record_attempt(
    student_id: str,
    *,
    question_text: str,
    topic: str,
    difficulty: str,
    selected_answer: str,
    verified_answer: str,
    is_correct: bool,
    subtopic: str = "",
    subject: str = "",
    working_steps: str = "",
    time_taken_s: float = 0.0,
    hints_used: int = 0,
    mistake_category: str = "",
    mistake_confidence: str = "",
    mistake_reason: str = "",
    session_id: str = "",
    question_id: str = "",
    session_type: str = "practice",
    db_path: Path | None = None,
) -> int:
    """Persist a single question attempt (and mistake diagnostic if incorrect) strictly under `student_id`."""
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    diff_norm = difficulty.strip().title() if difficulty else "Medium"
    if diff_norm not in ("Easy", "Medium", "Hard"):
        diff_norm = "Medium"

    topic_clean = topic.strip() or "General Aptitude"
    resolved_subject = _resolve_subject(topic_clean, subject, question_text)

    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO attempts(
                student_id, session_id, question_id, question_text, subject, topic, subtopic,
                difficulty, selected_answer, verified_answer, working_steps,
                is_correct, time_taken_s, hints_used, mistake_category,
                mistake_confidence, mistake_reason, session_type, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                session_id[:48],
                question_id[:48],
                question_text.strip(),
                resolved_subject,
                topic_clean,
                subtopic.strip(),
                diff_norm,
                selected_answer.strip(),
                verified_answer.strip(),
                working_steps.strip(),
                1 if is_correct else 0,
                max(0.0, float(time_taken_s)),
                max(0, int(hints_used)),
                mistake_category.strip(),
                mistake_confidence.strip(),
                mistake_reason.strip(),
                session_type.strip() or "practice",
                now,
            ),
        )
        attempt_id = int(cur.lastrowid)

        if not is_correct and mistake_category.strip():
            conn.execute(
                """
                INSERT INTO mistake_records(
                    attempt_id, student_id, question_id, subject, topic,
                    mistake_category, diagnosis_certainty, explanation, recommended_action, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    sid,
                    question_id[:48],
                    resolved_subject,
                    topic_clean,
                    mistake_category.strip(),
                    mistake_confidence.strip() or "probable",
                    mistake_reason.strip(),
                    f"Review {topic_clean} ({subtopic.strip() or 'core concepts'}) and retry at {diff_norm} difficulty.",
                    now,
                ),
            )
        return attempt_id


def get_student_attempts(
    student_id: str,
    *,
    topic: str | None = None,
    subject: str | None = None,
    session_type: str | None = None,
    limit: int = 500,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    clauses = ["student_id = ?"]
    params: list[Any] = [sid]
    if topic:
        clauses.append("topic = ?")
        params.append(topic)
    if subject:
        clauses.append("subject = ?")
        params.append(subject)
    if session_type:
        clauses.append("session_type = ?")
        params.append(session_type)
    params.append(max(1, min(limit, 5000)))

    sql = f"""
        SELECT id, student_id, session_id, question_id, question_text, subject, topic, subtopic,
               difficulty, selected_answer, verified_answer, working_steps,
               is_correct, time_taken_s, hints_used, mistake_category,
               mistake_confidence, mistake_reason, session_type, created_at
        FROM attempts
        WHERE {' AND '.join(clauses)}
        ORDER BY id DESC
        LIMIT ?
    """
    with _connect(db_path) as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
        out = [dict(r) for r in rows]
        for row in out:
            row["is_correct"] = bool(row["is_correct"])
        return out


def get_mistake_records(
    student_id: str,
    *,
    topic: str | None = None,
    limit: int = 200,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    clauses = ["student_id = ?"]
    params: list[Any] = [sid]
    if topic:
        clauses.append("topic = ?")
        params.append(topic)
    params.append(max(1, min(limit, 2000)))
    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT mistake_id, attempt_id, student_id, question_id, subject, topic,
                   mistake_category, diagnosis_certainty, explanation, recommended_action, created_at
            FROM mistake_records
            WHERE {' AND '.join(clauses)}
            ORDER BY mistake_id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_topic_mastery(
    student_id: str,
    topic: str,
    *,
    mastery_score: float,
    status: str,
    current_difficulty: str,
    attempts_count: int,
    correct_count: int,
    recent_streak: int,
    subject: str = "",
    incorrect_count: int | None = None,
    db_path: Path | None = None,
) -> None:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    topic_clean = topic.strip()
    resolved_subject = _resolve_subject(topic_clean, subject)
    inc_cnt = max(0, int(attempts_count) - int(correct_count)) if incorrect_count is None else max(0, int(incorrect_count))

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO topic_mastery(
                student_id, subject, topic, mastery_score, status, current_difficulty,
                attempts_count, correct_count, incorrect_count, recent_streak, last_practiced, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, topic) DO UPDATE SET
                subject = excluded.subject,
                mastery_score = excluded.mastery_score,
                status = excluded.status,
                current_difficulty = excluded.current_difficulty,
                attempts_count = excluded.attempts_count,
                correct_count = excluded.correct_count,
                incorrect_count = excluded.incorrect_count,
                recent_streak = excluded.recent_streak,
                last_practiced = excluded.last_practiced,
                updated_at = excluded.updated_at
            """,
            (
                sid,
                resolved_subject,
                topic_clean,
                round(float(mastery_score), 2),
                status,
                current_difficulty,
                int(attempts_count),
                int(correct_count),
                inc_cnt,
                int(recent_streak),
                now,
                now,
            ),
        )


def get_student_mastery_map(student_id: str, db_path: Path | None = None) -> dict[str, dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT subject, topic, mastery_score, status, current_difficulty,
                   attempts_count, correct_count, incorrect_count, recent_streak,
                   last_practiced, updated_at
            FROM topic_mastery
            WHERE student_id = ?
            ORDER BY mastery_score ASC, topic ASC
            """,
            (sid,),
        ).fetchall()
        return {r["topic"]: dict(r) for r in rows}


# --------------------------------------------------------------------------- #
# Curated Question Bank (SQLite view synced from data/practice_bank.json)
# --------------------------------------------------------------------------- #
def list_question_bank(
    *,
    subject: str | None = None,
    topic: str | None = None,
    difficulty: str | None = None,
    assessment_role: str | None = None,
    approval_status: str | None = "approved",
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if subject and subject != "all":
        clauses.append("subject = ?")
        params.append(normalize_subject(subject) or subject)
    if topic:
        clauses.append("topic = ?")
        params.append(topic)
    if difficulty:
        clauses.append("difficulty = ?")
        params.append(difficulty)
    if assessment_role:
        clauses.append("assessment_role = ?")
        params.append(assessment_role)
    if approval_status:
        clauses.append("approval_status = ?")
        params.append(approval_status)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT question_id, question_text, subject, topic, subtopic, difficulty,
                   question_type, options_json, correct_answer, math_check_expr,
                   explanation, solution_method, hint, assessment_role, pair_group,
                   source, created_at, approval_status
            FROM question_bank
            {where_sql}
            ORDER BY topic ASC, difficulty ASC, question_id ASC
            """,
            tuple(params),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["options"] = json.loads(d.pop("options_json") or "[]")
            out.append(d)
        return out


# --------------------------------------------------------------------------- #
# Learning Activities, Paths & Revision Schedule
# --------------------------------------------------------------------------- #
def log_learning_activity(
    student_id: str,
    *,
    topic: str,
    subtopic: str = "",
    activity_type: str = "subskill_practice",
    title: str = "",
    status: str = "completed",
    db_path: Path | None = None,
) -> int:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    completed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if status == "completed" else ""
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO learning_activities(student_id, topic, subtopic, activity_type, title, status, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, topic.strip(), subtopic.strip(), activity_type.strip(), title.strip(), status, completed_at),
        )
        return int(cur.lastrowid)


def get_learning_activities(student_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, student_id, topic, subtopic, activity_type, title, status, completed_at
            FROM learning_activities
            WHERE student_id = ?
            ORDER BY id DESC
            """,
            (sid,),
        ).fetchall()
        return [dict(r) for r in rows]


def save_learning_path_items(
    student_id: str,
    items: list[dict[str, Any]],
    db_path: Path | None = None,
) -> None:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        for idx, item in enumerate(items, start=1):
            topic = str(item.get("topic") or "").strip()
            if not topic:
                continue
            subj = _resolve_subject(topic, str(item.get("subject") or ""))
            conn.execute(
                """
                INSERT INTO learning_paths(
                    student_id, subject, topic, recommended_order, step_kind,
                    completion_status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(student_id, topic) DO UPDATE SET
                    subject = excluded.subject,
                    recommended_order = excluded.recommended_order,
                    step_kind = excluded.step_kind,
                    completion_status = excluded.completion_status,
                    updated_at = excluded.updated_at
                """,
                (
                    sid,
                    subj,
                    topic,
                    int(item.get("recommended_order", idx)),
                    str(item.get("step_kind") or "practice"),
                    str(item.get("completion_status") or "pending"),
                    now,
                    now,
                ),
            )


def get_learning_path_items(student_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT path_id, student_id, subject, topic, recommended_order,
                   step_kind, completion_status, created_at, updated_at
            FROM learning_paths
            WHERE student_id = ?
            ORDER BY recommended_order ASC, topic ASC
            """,
            (sid,),
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_revision_item(
    student_id: str,
    *,
    topic: str,
    scheduled_date: str,
    revision_status: str = "due",
    performance_score: float = 0.0,
    interval_days: int = 1,
    notes: str = "",
    subject: str = "",
    db_path: Path | None = None,
) -> None:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    topic_clean = topic.strip()
    subj = _resolve_subject(topic_clean, subject)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO revision_schedule(
                student_id, subject, topic, scheduled_date, revision_status,
                performance_score, interval_days, notes, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, topic, scheduled_date) DO UPDATE SET
                subject = excluded.subject,
                revision_status = excluded.revision_status,
                performance_score = excluded.performance_score,
                interval_days = excluded.interval_days,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                sid,
                subj,
                topic_clean,
                scheduled_date.strip(),
                revision_status.strip(),
                round(float(performance_score), 2),
                max(1, int(interval_days)),
                notes.strip(),
                now,
            ),
        )


def get_revision_schedule(student_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT revision_id, student_id, subject, topic, scheduled_date,
                   revision_status, performance_score, interval_days, notes, updated_at
            FROM revision_schedule
            WHERE student_id = ?
            ORDER BY scheduled_date ASC, topic ASC
            """,
            (sid,),
        ).fetchall()
        return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Concept Dependency Graph Persistence
# --------------------------------------------------------------------------- #
def list_concept_edges(db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT source_topic, target_topic, relationship_note, weight
            FROM concept_edges
            ORDER BY source_topic ASC, target_topic ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def save_concept_edge(
    source_topic: str,
    target_topic: str,
    relationship_note: str = "",
    weight: float = 1.0,
    db_path: Path | None = None,
) -> None:
    init_db(db_path)
    src = source_topic.strip()
    tgt = target_topic.strip()
    if not src or not tgt:
        raise ValueError("Source and target topics must both be non-empty.")
    if src.lower() == tgt.lower():
        raise ValueError("A topic cannot be a prerequisite of itself.")
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO concept_edges(source_topic, target_topic, relationship_note, weight)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(source_topic, target_topic) DO UPDATE SET
                relationship_note = excluded.relationship_note,
                weight = excluded.weight
            """,
            (src, tgt, relationship_note.strip(), float(weight)),
        )


def delete_concept_edge(source_topic: str, target_topic: str, db_path: Path | None = None) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM concept_edges WHERE source_topic = ? AND target_topic = ?",
            (source_topic.strip(), target_topic.strip()),
        )
        return cur.rowcount > 0


# --------------------------------------------------------------------------- #
# Quarantined AI-Generated Practice Questions (Separate from Pinecone KB)
# --------------------------------------------------------------------------- #
def save_generated_question(
    *,
    topic: str,
    subtopic: str,
    difficulty: str,
    question_text: str,
    correct_answer: str,
    math_verification_expr: str = "",
    step_by_step_solution: str = "",
    explanation: str = "",
    expected_method: str = "",
    validation_status: str = "needs_teacher_review",
    validation_notes: str = "",
    approved_by_teacher: bool = False,
    subject: str = "",
    question_type: str = "numeric",
    options: list[str] | None = None,
    source_metadata: str = "",
    db_path: Path | None = None,
) -> str:
    """Store an AI-generated practice question in SQLite quarantine (unapproved by default)."""
    init_db(db_path)
    qid = f"gen-{uuid.uuid4().hex[:10]}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    topic_clean = topic.strip()
    resolved_subject = _resolve_subject(topic_clean, subject, question_text)
    approval_status = "approved" if approved_by_teacher else "pending"

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO generated_questions(
                id, subject, topic, subtopic, difficulty, question_type, options_json,
                question_text, correct_answer, math_verification_expr, step_by_step_solution,
                explanation, expected_method, validation_status, validation_notes,
                source_metadata, approval_status, approved_by_teacher, reviewer, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?)
            """,
            (
                qid,
                resolved_subject,
                topic_clean,
                subtopic.strip(),
                difficulty.strip().title(),
                (question_type or "numeric").strip(),
                json.dumps(options or [], ensure_ascii=False),
                question_text.strip(),
                correct_answer.strip(),
                math_verification_expr.strip(),
                step_by_step_solution.strip(),
                explanation.strip(),
                expected_method.strip(),
                validation_status.strip(),
                validation_notes.strip(),
                source_metadata.strip(),
                approval_status,
                1 if approved_by_teacher else 0,
                now,
            ),
        )
    return qid


def list_generated_questions(
    *,
    approved_only: bool | None = None,
    topic: str | None = None,
    subject: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if approved_only is True:
        clauses.append("approved_by_teacher = 1")
    elif approved_only is False:
        clauses.append("approved_by_teacher = 0")
    if topic:
        clauses.append("topic = ?")
        params.append(topic)
    if subject and subject != "all":
        clauses.append("subject = ?")
        params.append(normalize_subject(subject) or subject)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT id, subject, topic, subtopic, difficulty, question_type, options_json,
                   question_text, correct_answer, math_verification_expr, step_by_step_solution,
                   explanation, expected_method, validation_status, validation_notes,
                   source_metadata, approval_status, approved_by_teacher, reviewer, created_at
            FROM generated_questions
            {where_sql}
            ORDER BY created_at DESC
            """,
            tuple(params),
        ).fetchall()
        out = [dict(r) for r in rows]
        for r in out:
            r["approved_by_teacher"] = bool(r["approved_by_teacher"])
            r["options"] = json.loads(r.pop("options_json") or "[]")
        return out


def set_generated_question_approval(
    question_id: str,
    approved: bool,
    reviewer: str = "teacher",
    notes: str = "",
    db_path: Path | None = None,
) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        status = "teacher_approved" if approved else "rejected_or_unapproved"
        app_status = "approved" if approved else "rejected"
        cur = conn.execute(
            """
            UPDATE generated_questions
            SET approved_by_teacher = ?,
                approval_status = ?,
                reviewer = ?,
                validation_status = CASE WHEN ? != '' THEN ? ELSE validation_status END,
                validation_notes = CASE WHEN ? != '' THEN ? ELSE validation_notes END
            WHERE id = ?
            """,
            (
                1 if approved else 0,
                app_status,
                reviewer.strip() if approved else "",
                status,
                status,
                notes.strip(),
                notes.strip(),
                question_id,
            ),
        )
        return cur.rowcount > 0


def delete_generated_question(question_id: str, db_path: Path | None = None) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM generated_questions WHERE id = ?", (question_id,))
        return cur.rowcount > 0


# --------------------------------------------------------------------------- #
# Pre-Test & Post-Test Assessments
# --------------------------------------------------------------------------- #
def save_assessment(
    student_id: str,
    *,
    assessment_type: str,
    pair_id: str,
    score_pct: float,
    total_questions: int,
    correct_count: int,
    avg_time_s: float,
    weak_topics: list[str],
    topic_scores: dict[str, float],
    incorrect_count: int | None = None,
    total_time_s: float = 0.0,
    subject_filter: str = "",
    db_path: Path | None = None,
) -> str:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    aid = f"{assessment_type}-{uuid.uuid4().hex[:8]}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inc_cnt = max(0, int(total_questions) - int(correct_count)) if incorrect_count is None else max(0, int(incorrect_count))

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO assessments(
                id, student_id, assessment_type, pair_id, score_pct, total_questions,
                correct_count, incorrect_count, avg_time_s, total_time_s, subject_filter,
                weak_topics_json, topic_scores_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                aid,
                sid,
                assessment_type.strip().lower(),
                pair_id.strip() or "default",
                round(float(score_pct), 2),
                int(total_questions),
                int(correct_count),
                inc_cnt,
                round(float(avg_time_s), 2),
                round(float(total_time_s), 2),
                subject_filter.strip(),
                json.dumps(weak_topics),
                json.dumps(topic_scores),
                now,
            ),
        )
    return aid


def get_student_assessments(student_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, student_id, assessment_type, pair_id, score_pct, total_questions,
                   correct_count, incorrect_count, avg_time_s, total_time_s, subject_filter,
                   weak_topics_json, topic_scores_json, created_at
            FROM assessments
            WHERE student_id = ?
            ORDER BY created_at DESC
            """,
            (sid,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["weak_topics"] = json.loads(d.pop("weak_topics_json") or "[]")
            d["topic_scores"] = json.loads(d.pop("topic_scores_json") or "{}")
            out.append(d)
        return out


# --------------------------------------------------------------------------- #
# Solver History (SQLite mirror alongside JSONL history)
# --------------------------------------------------------------------------- #
def save_solver_history(
    student_id: str,
    *,
    question: str,
    subject: str,
    topic: str,
    final_answer: str,
    status: str,
    confidence: str,
    solution_payload: dict[str, Any],
    db_path: Path | None = None,
) -> int:
    init_db(db_path)
    sid = sanitize_student_id(student_id or "demo-student")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO solver_history(
                student_id, question, subject, topic, final_answer, status, confidence, solution_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                question.strip(),
                _resolve_subject(topic or question, subject),
                topic.strip(),
                final_answer.strip(),
                status.strip(),
                confidence.strip(),
                json.dumps(solution_payload, ensure_ascii=False),
                now,
            ),
        )
        return int(cur.lastrowid)


def list_solver_history(
    student_id: str | None = None,
    *,
    limit: int = 50,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if student_id:
        clauses.append("student_id = ?")
        params.append(sanitize_student_id(student_id))
    params.append(max(1, min(limit, 500)))
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT id, student_id, question, subject, topic, final_answer,
                   status, confidence, solution_json, created_at
            FROM solver_history
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["solution_payload"] = json.loads(d.pop("solution_json") or "{}")
            out.append(d)
        return out


# --------------------------------------------------------------------------- #
# Socratic Hint Logging & Timed Mock Exam Sessions (Feature 1 & Feature 3)
# --------------------------------------------------------------------------- #
def record_socratic_hint_event(
    student_id: str,
    *,
    question: str,
    topic: str,
    subject: str = "",
    hints_revealed: int = 1,
    revealed_full: bool = False,
    db_path: Path | None = None,
) -> int:
    """Persist student Socratic hint usage into learning_activities."""
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    subj = _resolve_subject(topic or question, subject)
    status = "completed" if revealed_full else "in_progress"
    title = f"Socratic Mode ({subj}): {hints_revealed} hint(s) viewed"
    return log_learning_activity(
        sid,
        topic=topic.strip() or "General Aptitude",
        subtopic=question.strip()[:120],
        activity_type="socratic_hint",
        title=title,
        status=status,
        db_path=db_path,
    )


def create_exam_session_record(
    *,
    exam_id: str,
    student_id: str,
    title: str,
    subject_filter: str,
    duration_minutes: int,
    question_ids: list[str],
    config_payload: dict[str, Any],
    db_path: Path | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    create_or_get_student(sid, db_path=db_path)
    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    envelope = {
        "answers": {},
        "config": config_payload,
        "summary": {},
    }
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO exam_sessions(
                exam_id, student_id, title, subject_filter, duration_minutes, status,
                question_ids_json, answers_json, marked_json, score_pct, correct_count,
                incorrect_count, time_taken_s, started_at, completed_at
            )
            VALUES (?, ?, ?, ?, ?, 'in_progress', ?, ?, '[]', 0.0, 0, 0, 0.0, ?, '')
            """,
            (
                exam_id,
                sid,
                title.strip() or "Timed Mock Exam",
                subject_filter.strip() or "all",
                int(duration_minutes),
                json.dumps(question_ids),
                json.dumps(envelope, ensure_ascii=False),
                started_at,
            ),
        )
    return get_exam_session_record(exam_id, db_path=db_path) or {}


def update_exam_session_state(
    exam_id: str,
    *,
    answers: dict[str, str],
    marked_ids: list[str],
    db_path: Path | None = None,
) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT answers_json FROM exam_sessions WHERE exam_id = ?", (exam_id,)).fetchone()
        if row is None:
            return False
        raw = json.loads(row["answers_json"] or "{}")
        if "config" in raw:
            raw["answers"] = dict(answers)
        else:
            raw = {"answers": dict(answers), "config": {}, "summary": {}}
        conn.execute(
            "UPDATE exam_sessions SET answers_json = ?, marked_json = ? WHERE exam_id = ?",
            (json.dumps(raw, ensure_ascii=False), json.dumps(list(marked_ids)), exam_id),
        )
        return True


def finalize_exam_session_record(
    exam_id: str,
    *,
    status: str,
    answers: dict[str, str],
    marked_ids: list[str],
    score_pct: float,
    correct_count: int,
    incorrect_count: int,
    time_taken_s: float,
    summary_payload: dict[str, Any],
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    init_db(db_path)
    completed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        row = conn.execute("SELECT answers_json FROM exam_sessions WHERE exam_id = ?", (exam_id,)).fetchone()
        if row is None:
            return None
        raw = json.loads(row["answers_json"] or "{}")
        cfg = raw.get("config", {}) if isinstance(raw, dict) else {}
        envelope = {
            "answers": dict(answers),
            "config": cfg,
            "summary": summary_payload,
        }
        conn.execute(
            """
            UPDATE exam_sessions
            SET status = ?,
                answers_json = ?,
                marked_json = ?,
                score_pct = ?,
                correct_count = ?,
                incorrect_count = ?,
                time_taken_s = ?,
                completed_at = ?
            WHERE exam_id = ?
            """,
            (
                status,
                json.dumps(envelope, ensure_ascii=False),
                json.dumps(list(marked_ids)),
                round(float(score_pct), 2),
                int(correct_count),
                int(incorrect_count),
                round(float(time_taken_s), 2),
                completed_at,
                exam_id,
            ),
        )
    return get_exam_session_record(exam_id, db_path=db_path)


def _decode_exam_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["question_ids"] = json.loads(d.pop("question_ids_json") or "[]")
    d["marked_ids"] = json.loads(d.pop("marked_json") or "[]")
    raw_ans = json.loads(d.pop("answers_json") or "{}")
    if isinstance(raw_ans, dict) and "answers" in raw_ans:
        d["answers"] = raw_ans.get("answers", {})
        d["config"] = raw_ans.get("config", {})
        d["summary"] = raw_ans.get("summary", {})
    else:
        d["answers"] = raw_ans if isinstance(raw_ans, dict) else {}
        d["config"] = {}
        d["summary"] = {}
    return d


def get_exam_session_record(exam_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT exam_id, student_id, title, subject_filter, duration_minutes, status,
                   question_ids_json, answers_json, marked_json, score_pct, correct_count,
                   incorrect_count, time_taken_s, started_at, completed_at
            FROM exam_sessions
            WHERE exam_id = ?
            """,
            (exam_id,),
        ).fetchone()
        return _decode_exam_row(row) if row else None


def list_exam_sessions(student_id: str, *, limit: int = 30, db_path: Path | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    sid = sanitize_student_id(student_id)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT exam_id, student_id, title, subject_filter, duration_minutes, status,
                   question_ids_json, answers_json, marked_json, score_pct, correct_count,
                   incorrect_count, time_taken_s, started_at, completed_at
            FROM exam_sessions
            WHERE student_id = ?
            ORDER BY started_at DESC
            LIMIT ?
            """,
            (sid, max(1, min(limit, 200))),
        ).fetchall()
        return [_decode_exam_row(r) for r in rows]


# --------------------------------------------------------------------------- #
# Teacher / Admin Anonymized Aggregate Analytics (Privacy-Preserving)
# --------------------------------------------------------------------------- #
def get_aggregate_class_analytics(db_path: Path | None = None) -> dict[str, Any]:
    """Return anonymized aggregate performance metrics across all local profiles.

    Individual student attempt records and names are NOT mixed into this summary.
    """
    init_db(db_path)
    with _connect(db_path) as conn:
        total_students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        total_attempts = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        total_correct = conn.execute("SELECT COALESCE(SUM(is_correct), 0) FROM attempts").fetchone()[0]
        avg_time = conn.execute("SELECT COALESCE(AVG(time_taken_s), 0.0) FROM attempts").fetchone()[0]

        topic_rows = conn.execute(
            """
            SELECT topic,
                   COUNT(*) AS attempts,
                   SUM(is_correct) AS correct,
                   ROUND(AVG(time_taken_s), 2) AS avg_time_s
            FROM attempts
            GROUP BY topic
            ORDER BY attempts DESC, topic ASC
            """
        ).fetchall()

        mistake_rows = conn.execute(
            """
            SELECT mistake_category, COUNT(*) AS count
            FROM attempts
            WHERE is_correct = 0 AND mistake_category != ''
            GROUP BY mistake_category
            ORDER BY count DESC
            """
        ).fetchall()

        diff_rows = conn.execute(
            """
            SELECT difficulty, COUNT(*) AS attempts, SUM(is_correct) AS correct
            FROM attempts
            GROUP BY difficulty
            """
        ).fetchall()

        pending_gen = conn.execute(
            "SELECT COUNT(*) FROM generated_questions WHERE approved_by_teacher = 0"
        ).fetchone()[0]
        approved_gen = conn.execute(
            "SELECT COUNT(*) FROM generated_questions WHERE approved_by_teacher = 1"
        ).fetchone()[0]

        pre_post_rows = conn.execute(
            """
            SELECT assessment_type, COUNT(*) AS count, ROUND(AVG(score_pct), 2) AS avg_score_pct
            FROM assessments
            GROUP BY assessment_type
            """
        ).fetchall()

    topic_stats = []
    for r in topic_rows:
        acc = round((r["correct"] / r["attempts"]) * 100.0, 1) if r["attempts"] else 0.0
        topic_stats.append(
            {
                "topic": r["topic"],
                "attempts": r["attempts"],
                "correct": r["correct"],
                "accuracy_pct": acc,
                "avg_time_s": r["avg_time_s"] or 0.0,
            }
        )

    return {
        "student_profiles_count": total_students,
        "total_attempts": total_attempts,
        "overall_accuracy_pct": round((total_correct / total_attempts) * 100.0, 1) if total_attempts else 0.0,
        "avg_time_s": round(float(avg_time or 0.0), 2),
        "topic_stats": topic_stats,
        "mistake_distribution": [dict(r) for r in mistake_rows],
        "difficulty_stats": [
            {
                "difficulty": r["difficulty"],
                "attempts": r["attempts"],
                "correct": r["correct"],
                "accuracy_pct": round((r["correct"] / r["attempts"]) * 100.0, 1) if r["attempts"] else 0.0,
            }
            for r in diff_rows
        ],
        "generated_questions_pending": pending_gen,
        "generated_questions_approved": approved_gen,
        "assessment_summary": [dict(r) for r in pre_post_rows],
    }
