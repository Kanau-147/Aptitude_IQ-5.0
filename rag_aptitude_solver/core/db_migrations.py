"""Idempotent SQLite schema migrations and automatic pre-migration backup for AptitudeIQ."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import load_settings
from core.logging_utils import get_logger
from core.topics import detect_topic, normalize_subject

logger = get_logger(__name__)

CURRENT_SCHEMA_VERSION = 3


@dataclass(frozen=True)
class MigrationReport:
    db_path: Path
    backup_path: Path | None
    previous_version: int
    current_version: int
    applied_migrations: list[int] = field(default_factory=list)
    added_columns: list[str] = field(default_factory=list)
    created_tables: list[str] = field(default_factory=list)
    synced_bank_count: int = 0
    dry_run: bool = False


def create_db_backup(db_path: Path, backup_dir: Path | None = None) -> Path:
    """Create a consistent SQLite backup copy inside `db_path.parent / 'backups'` before altering schema."""
    src_path = Path(db_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Cannot back up non-existent database: {src_path}")

    target_dir = Path(backup_dir) if backup_dir is not None else (src_path.parent / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = target_dir / f"{src_path.stem}_backup_{stamp}{src_path.suffix or '.db'}"

    src_conn = sqlite3.connect(str(src_path), timeout=15.0)
    dst_conn = sqlite3.connect(str(backup_path), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    logger.info("Created SQLite pre-migration backup at %s", backup_path)
    return backup_path


def _existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {r[0] for r in rows}


def _existing_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {r[1] for r in rows}


def _ensure_column(
    conn: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_def: str,
    added_tracker: list[str],
    *,
    dry_run: bool = False,
) -> bool:
    cols = _existing_columns(conn, table_name)
    if column_name in cols:
        return False
    added_tracker.append(f"{table_name}.{column_name}")
    if not dry_run:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")
    return True


def _resolve_canonical_subject(topic: str, raw_subject: str = "") -> str:
    norm = normalize_subject(raw_subject, topic=topic)
    if norm:
        return norm
    return detect_topic(topic)["subject"]


_V1_BASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    current_goal TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    session_id TEXT NOT NULL DEFAULT '',
    question_id TEXT NOT NULL DEFAULT '',
    question_text TEXT NOT NULL,
    topic TEXT NOT NULL,
    subtopic TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL,
    selected_answer TEXT NOT NULL,
    verified_answer TEXT NOT NULL DEFAULT '',
    working_steps TEXT NOT NULL DEFAULT '',
    is_correct INTEGER NOT NULL,
    time_taken_s REAL NOT NULL DEFAULT 0.0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    mistake_category TEXT NOT NULL DEFAULT '',
    mistake_confidence TEXT NOT NULL DEFAULT '',
    mistake_reason TEXT NOT NULL DEFAULT '',
    session_type TEXT NOT NULL DEFAULT 'practice',
    created_at TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attempts_student_topic
    ON attempts(student_id, topic, created_at);

CREATE TABLE IF NOT EXISTS topic_mastery (
    student_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    mastery_score REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'Not started',
    current_difficulty TEXT NOT NULL DEFAULT 'Easy',
    attempts_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    recent_streak INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (student_id, topic),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS learning_activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    subtopic TEXT NOT NULL DEFAULT '',
    activity_type TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'upcoming',
    completed_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS concept_edges (
    source_topic TEXT NOT NULL,
    target_topic TEXT NOT NULL,
    relationship_note TEXT NOT NULL DEFAULT '',
    weight REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (source_topic, target_topic)
);

CREATE TABLE IF NOT EXISTS generated_questions (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    subtopic TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL,
    question_text TEXT NOT NULL,
    correct_answer TEXT NOT NULL,
    math_verification_expr TEXT NOT NULL DEFAULT '',
    step_by_step_solution TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    expected_method TEXT NOT NULL DEFAULT '',
    validation_status TEXT NOT NULL,
    validation_notes TEXT NOT NULL DEFAULT '',
    approved_by_teacher INTEGER NOT NULL DEFAULT 0,
    reviewer TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    assessment_type TEXT NOT NULL,
    pair_id TEXT NOT NULL DEFAULT 'default',
    score_pct REAL NOT NULL,
    total_questions INTEGER NOT NULL,
    correct_count INTEGER NOT NULL,
    avg_time_s REAL NOT NULL DEFAULT 0.0,
    weak_topics_json TEXT NOT NULL DEFAULT '[]',
    topic_scores_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);
"""

_V2_NEW_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS question_bank (
    question_id TEXT PRIMARY KEY,
    question_text TEXT NOT NULL,
    subject TEXT NOT NULL,
    topic TEXT NOT NULL,
    subtopic TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL,
    question_type TEXT NOT NULL DEFAULT 'numeric',
    options_json TEXT NOT NULL DEFAULT '[]',
    correct_answer TEXT NOT NULL,
    math_check_expr TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    solution_method TEXT NOT NULL DEFAULT '',
    hint TEXT NOT NULL DEFAULT '',
    assessment_role TEXT NOT NULL DEFAULT 'practice',
    pair_group TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'curated_practice_bank',
    created_at TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'approved'
);

CREATE TABLE IF NOT EXISTS mistake_records (
    mistake_id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL DEFAULT 0,
    student_id TEXT NOT NULL,
    question_id TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL,
    mistake_category TEXT NOT NULL,
    diagnosis_certainty TEXT NOT NULL DEFAULT 'probable',
    explanation TEXT NOT NULL DEFAULT '',
    recommended_action TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS learning_paths (
    path_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL,
    recommended_order INTEGER NOT NULL DEFAULT 1,
    step_kind TEXT NOT NULL DEFAULT 'practice',
    completion_status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(student_id, topic),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS revision_schedule (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL,
    scheduled_date TEXT NOT NULL,
    revision_status TEXT NOT NULL DEFAULT 'due',
    performance_score REAL NOT NULL DEFAULT 0.0,
    interval_days INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(student_id, topic, scheduled_date),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exam_sessions (
    exam_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT 'Timed Mock Exam',
    subject_filter TEXT NOT NULL DEFAULT 'all',
    duration_minutes INTEGER NOT NULL DEFAULT 20,
    status TEXT NOT NULL DEFAULT 'in_progress',
    question_ids_json TEXT NOT NULL DEFAULT '[]',
    answers_json TEXT NOT NULL DEFAULT '{}',
    marked_json TEXT NOT NULL DEFAULT '[]',
    score_pct REAL NOT NULL DEFAULT 0.0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    incorrect_count INTEGER NOT NULL DEFAULT 0,
    time_taken_s REAL NOT NULL DEFAULT 0.0,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS solver_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL DEFAULT 'demo-student',
    question TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '',
    topic TEXT NOT NULL DEFAULT '',
    final_answer TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok',
    confidence TEXT NOT NULL DEFAULT '',
    solution_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_accounts (
    account_id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    student_id TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    recovery_pin_hash TEXT NOT NULL DEFAULT '',
    target_exam TEXT NOT NULL DEFAULT 'Placement Aptitude',
    role TEXT NOT NULL DEFAULT 'student',
    accepted_terms INTEGER NOT NULL DEFAULT 0,
    accepted_privacy INTEGER NOT NULL DEFAULT 0,
    accepted_honor_code INTEGER NOT NULL DEFAULT 0,
    marketing_opt_in INTEGER NOT NULL DEFAULT 0,
    terms_version TEXT NOT NULL DEFAULT '2026-01',
    email_verified INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    remember_me INTEGER NOT NULL DEFAULT 1,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES user_accounts(account_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attempts_student_subject ON attempts(student_id, subject, created_at);
CREATE INDEX IF NOT EXISTS idx_attempts_session ON attempts(session_id);
CREATE INDEX IF NOT EXISTS idx_topic_mastery_subject ON topic_mastery(student_id, subject);
CREATE INDEX IF NOT EXISTS idx_generated_questions_subject_status ON generated_questions(subject, approval_status);
CREATE INDEX IF NOT EXISTS idx_assessments_student_type ON assessments(student_id, assessment_type);
CREATE INDEX IF NOT EXISTS idx_question_bank_subject_topic_diff ON question_bank(subject, topic, difficulty);
CREATE INDEX IF NOT EXISTS idx_mistake_records_student_topic ON mistake_records(student_id, topic, created_at);
CREATE INDEX IF NOT EXISTS idx_learning_paths_student ON learning_paths(student_id, recommended_order);
CREATE INDEX IF NOT EXISTS idx_revision_schedule_student_date ON revision_schedule(student_id, scheduled_date, revision_status);
CREATE INDEX IF NOT EXISTS idx_exam_sessions_student ON exam_sessions(student_id, started_at);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_account ON auth_sessions(account_id, expires_at);
"""

_V2_NEW_TABLE_NAMES = (
    "question_bank",
    "mistake_records",
    "learning_paths",
    "revision_schedule",
    "exam_sessions",
    "solver_history",
    "user_accounts",
    "auth_sessions",
)

_V2_COLUMN_ADDITIONS: tuple[tuple[str, str, str], ...] = (
    ("students", "email", "TEXT NOT NULL DEFAULT ''"),
    ("students", "current_profile", "TEXT NOT NULL DEFAULT 'standard'"),
    ("students", "preferences_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("attempts", "subject", "TEXT NOT NULL DEFAULT ''"),
    ("topic_mastery", "subject", "TEXT NOT NULL DEFAULT ''"),
    ("topic_mastery", "incorrect_count", "INTEGER NOT NULL DEFAULT 0"),
    ("topic_mastery", "last_practiced", "TEXT NOT NULL DEFAULT ''"),
    ("generated_questions", "subject", "TEXT NOT NULL DEFAULT ''"),
    ("generated_questions", "question_type", "TEXT NOT NULL DEFAULT 'numeric'"),
    ("generated_questions", "options_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("generated_questions", "source_metadata", "TEXT NOT NULL DEFAULT ''"),
    ("generated_questions", "approval_status", "TEXT NOT NULL DEFAULT 'pending'"),
    ("assessments", "incorrect_count", "INTEGER NOT NULL DEFAULT 0"),
    ("assessments", "total_time_s", "REAL NOT NULL DEFAULT 0.0"),
    ("assessments", "subject_filter", "TEXT NOT NULL DEFAULT ''"),
)


def get_schema_version(conn: sqlite3.Connection) -> int:
    tables = _existing_tables(conn)
    if "schema_migrations" not in tables:
        return 1 if "students" in tables else 0
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    return int(row[0] or 0) if row else 0


def _needs_v2_work(conn: sqlite3.Connection) -> bool:
    if get_schema_version(conn) < CURRENT_SCHEMA_VERSION:
        return True
    tables = _existing_tables(conn)
    for t in _V2_NEW_TABLE_NAMES:
        if t not in tables:
            return True
    for table_name, col_name, _ in _V2_COLUMN_ADDITIONS:
        if table_name in tables and col_name not in _existing_columns(conn, table_name):
            return True
    return False


def sync_practice_bank_to_db(
    db_path: Path | None = None,
    bank_path: Path | None = None,
    *,
    conn: sqlite3.Connection | None = None,
) -> int:
    """Idempotently sync curated `data/practice_bank.json` items into SQLite `question_bank`."""
    settings = load_settings()
    json_path = Path(bank_path) if bank_path is not None else settings.practice_bank_file
    if not json_path.exists():
        return 0

    raw = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return 0

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows: list[tuple[Any, ...]] = []
    for item in raw:
        qid = str(item.get("id") or "").strip()
        q_text = str(item.get("question") or "").strip()
        topic = str(item.get("topic") or "General").strip()
        ans = str(item.get("answer") or "").strip()
        if not qid or not q_text or not ans:
            continue
        subj = _resolve_canonical_subject(topic, str(item.get("subject") or ""))
        diff = str(item.get("difficulty") or "Medium").strip().title()
        if diff not in ("Easy", "Medium", "Hard"):
            diff = "Medium"
        q_type = str(item.get("question_type") or "numeric").strip()
        options_json = json.dumps(item.get("options") or [], ensure_ascii=False)
        rows.append(
            (
                qid,
                q_text,
                subj,
                topic,
                str(item.get("subtopic") or "").strip(),
                diff,
                q_type,
                options_json,
                ans,
                str(item.get("math_check_expr") or "").strip(),
                str(item.get("step_by_step") or "").strip(),
                str(item.get("expected_method") or "").strip(),
                str(item.get("hint") or "").strip(),
                str(item.get("assessment_role") or "practice").strip(),
                str(item.get("pair_group") or "").strip(),
                str(item.get("source") or "curated_practice_bank").strip(),
                now,
                str(item.get("approval_status") or "approved").strip(),
            )
        )

    if not rows:
        return 0

    sql = """
        INSERT INTO question_bank(
            question_id, question_text, subject, topic, subtopic, difficulty,
            question_type, options_json, correct_answer, math_check_expr,
            explanation, solution_method, hint, assessment_role, pair_group,
            source, created_at, approval_status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(question_id) DO UPDATE SET
            question_text = excluded.question_text,
            subject = excluded.subject,
            topic = excluded.topic,
            subtopic = excluded.subtopic,
            difficulty = excluded.difficulty,
            question_type = excluded.question_type,
            options_json = excluded.options_json,
            correct_answer = excluded.correct_answer,
            math_check_expr = excluded.math_check_expr,
            explanation = excluded.explanation,
            solution_method = excluded.solution_method,
            hint = excluded.hint,
            assessment_role = excluded.assessment_role,
            pair_group = excluded.pair_group,
            source = excluded.source,
            approval_status = excluded.approval_status
    """

    if conn is not None:
        conn.executemany(sql, rows)
        return len(rows)

    target = Path(db_path) if db_path is not None else settings.db_path
    with sqlite3.connect(str(target), timeout=15.0) as local_conn:
        local_conn.executemany(sql, rows)
        local_conn.commit()
    return len(rows)


def _backfill_existing_records(conn: sqlite3.Connection) -> None:
    """Safely populate newly added metadata columns on pre-existing rows without deleting any record."""
    attempt_rows = conn.execute("SELECT id, topic, subject FROM attempts WHERE subject = '' OR subject IS NULL").fetchall()
    for row_id, topic, _ in attempt_rows:
        conn.execute(
            "UPDATE attempts SET subject = ? WHERE id = ?",
            (_resolve_canonical_subject(str(topic or "")), row_id),
        )

    tm_rows = conn.execute(
        "SELECT student_id, topic, subject, attempts_count, correct_count, incorrect_count, last_practiced, updated_at FROM topic_mastery"
    ).fetchall()
    for sid, topic, subj, att_cnt, cor_cnt, inc_cnt, last_p, upd in tm_rows:
        new_subj = subj or _resolve_canonical_subject(str(topic or ""))
        new_inc = max(0, int(att_cnt or 0) - int(cor_cnt or 0)) if int(inc_cnt or 0) == 0 and int(att_cnt or 0) > int(cor_cnt or 0) else int(inc_cnt or 0)
        new_last = last_p or upd or ""
        if new_subj != subj or new_inc != inc_cnt or new_last != last_p:
            conn.execute(
                """
                UPDATE topic_mastery
                SET subject = ?, incorrect_count = ?, last_practiced = ?
                WHERE student_id = ? AND topic = ?
                """,
                (new_subj, new_inc, new_last, sid, topic),
            )

    gq_rows = conn.execute(
        "SELECT id, topic, subject, approved_by_teacher, approval_status FROM generated_questions"
    ).fetchall()
    for qid, topic, subj, approved, app_status in gq_rows:
        new_subj = subj or _resolve_canonical_subject(str(topic or ""))
        new_status = app_status or ("approved" if approved else "pending")
        if approved and new_status == "pending":
            new_status = "approved"
        if new_subj != subj or new_status != app_status:
            conn.execute(
                "UPDATE generated_questions SET subject = ?, approval_status = ? WHERE id = ?",
                (new_subj, new_status, qid),
            )

    ass_rows = conn.execute(
        "SELECT id, total_questions, correct_count, incorrect_count FROM assessments WHERE incorrect_count = 0 AND total_questions > correct_count"
    ).fetchall()
    for aid, tot_q, cor_q, _ in ass_rows:
        conn.execute(
            "UPDATE assessments SET incorrect_count = ? WHERE id = ?",
            (max(0, int(tot_q or 0) - int(cor_q or 0)), aid),
        )


def migrate_db(
    db_path: Path | None = None,
    *,
    dry_run: bool = False,
    sync_bank: bool = True,
    bank_path: Path | None = None,
) -> MigrationReport:
    """Apply versioned idempotent SQLite migrations, backing up existing non-empty DBs first."""
    target = Path(db_path) if db_path is not None else load_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)

    existed_nonempty = target.exists() and target.stat().st_size > 0
    backup_path: Path | None = None

    inspect_conn = sqlite3.connect(str(target), timeout=15.0)
    try:
        prev_version = get_schema_version(inspect_conn)
        pending = _needs_v2_work(inspect_conn)
        existing_tables_before = _existing_tables(inspect_conn)
    finally:
        inspect_conn.close()

    if dry_run:
        added_cols: list[str] = []
        created_tbls: list[str] = [t for t in _V2_NEW_TABLE_NAMES if t not in existing_tables_before]
        if existed_nonempty:
            tmp_conn = sqlite3.connect(str(target), timeout=15.0)
            try:
                for tname, cname, cdef in _V2_COLUMN_ADDITIONS:
                    if tname in existing_tables_before:
                        _ensure_column(tmp_conn, tname, cname, cdef, added_cols, dry_run=True)
            finally:
                tmp_conn.close()
        return MigrationReport(
            db_path=target,
            backup_path=None,
            previous_version=prev_version,
            current_version=CURRENT_SCHEMA_VERSION if pending else prev_version,
            applied_migrations=[CURRENT_SCHEMA_VERSION] if pending else [],
            added_columns=added_cols,
            created_tables=created_tbls,
            synced_bank_count=0,
            dry_run=True,
        )

    if existed_nonempty and pending:
        backup_path = create_db_backup(target)

    added_columns: list[str] = []
    created_tables: list[str] = []
    applied: list[int] = []
    synced_count = 0

    conn = sqlite3.connect(str(target), timeout=15.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )

        # Ensure base v1 tables exist for fresh databases
        conn.executescript(_V1_BASE_SCHEMA)
        if prev_version < 1:
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, description, applied_at) VALUES (?, ?, ?)",
                (1, "Initial 7-table AptitudeIQ schema", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            applied.append(1)

        tables_now = _existing_tables(conn)
        for tbl in _V2_NEW_TABLE_NAMES:
            if tbl not in tables_now:
                created_tables.append(tbl)

        for tname, cname, cdef in _V2_COLUMN_ADDITIONS:
            _ensure_column(conn, tname, cname, cdef, added_columns, dry_run=False)

        conn.executescript(_V2_NEW_TABLES_SQL)
        _backfill_existing_records(conn)

        if sync_bank:
            synced_count = sync_practice_bank_to_db(target, bank_path=bank_path, conn=conn)

        if prev_version < 2 or any(t in created_tables for t in ("question_bank", "mistake_records", "learning_paths", "revision_schedule", "exam_sessions", "solver_history")) or added_columns:
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, description, applied_at) VALUES (?, ?, ?)",
                (
                    2,
                    "Strict 4-subject metadata columns, question_bank, mistake_records, learning_paths, revision_schedule, exam_sessions, solver_history",
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            if 2 not in applied:
                applied.append(2)

        if prev_version < 3 or "user_accounts" in created_tables or "auth_sessions" in created_tables:
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, description, applied_at) VALUES (?, ?, ?)",
                (
                    3,
                    "Email + password authentication (user_accounts, auth_sessions) and LLM account formalities",
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            if 3 not in applied:
                applied.append(3)

        conn.commit()
        final_version = get_schema_version(conn)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return MigrationReport(
        db_path=target,
        backup_path=backup_path,
        previous_version=prev_version,
        current_version=final_version,
        applied_migrations=applied,
        added_columns=added_columns,
        created_tables=created_tables,
        synced_bank_count=synced_count,
        dry_run=False,
    )
