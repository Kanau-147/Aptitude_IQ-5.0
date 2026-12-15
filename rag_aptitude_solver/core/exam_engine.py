"""Timed Mock Exam Simulation Engine (Feature 3).

Supports configurable mock exams (duration, question count, 4-subject/topic mix,
positive & negative marking), live timer tracking, question palette states
(answered / unanswered / marked for review), automatic submission on expiration,
and section-wise analytics persisted to SQLite (`exam_sessions`).
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from core.assessment import load_practice_bank, submit_practice_attempt
from core.mistakes import MistakeAnalysis
from core.student_db import (
    create_exam_session_record,
    finalize_exam_session_record,
    get_exam_session_record,
    list_exam_sessions,
    list_generated_questions,
    list_question_bank,
    update_exam_session_state,
)
from core.topics import APPROVED_SUBJECTS, normalize_subject


def _normalize_question_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize SQLite question_bank / generated_questions / JSON practice_bank items."""
    qid = str(raw.get("question_id") or raw.get("id") or "")
    topic = str(raw.get("topic") or "General Aptitude").strip()
    subject = normalize_subject(str(raw.get("subject") or ""), topic=topic) or "Quantitative Aptitude"
    q_text = str(raw.get("question_text") or raw.get("question") or "").strip()
    answer = str(raw.get("correct_answer") or raw.get("answer") or "").strip()
    return {
        "id": qid,
        "question_id": qid,
        "subject": subject,
        "topic": topic,
        "subtopic": str(raw.get("subtopic") or "").strip(),
        "difficulty": str(raw.get("difficulty") or "Medium").strip().title(),
        "question_type": str(raw.get("question_type") or "numeric").strip(),
        "options": list(raw.get("options") or []),
        "question": q_text,
        "answer": answer,
        "math_check_expr": str(raw.get("math_check_expr") or raw.get("math_verification_expr") or "").strip(),
        "expected_method": str(raw.get("expected_method") or "").strip(),
        "hint": str(raw.get("hint") or raw.get("explanation") or "").strip(),
        "step_by_step": str(raw.get("solution_method") or raw.get("step_by_step") or raw.get("step_by_step_solution") or "").strip(),
        "assessment_role": str(raw.get("assessment_role") or "practice").strip(),
    }


def load_exam_question_pool(
    *,
    subject_filter: str = "all",
    topics_filter: list[str] | None = None,
    include_approved_ai: bool = True,
    bank_path: Path | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Load approved aptitude & math questions from SQLite question_bank (+ approved AI)."""
    target_subj = normalize_subject(subject_filter) if subject_filter and subject_filter != "all" else ""
    allowed_topics = {t.strip() for t in (topics_filter or []) if t and t.strip()}

    raw_rows = list_question_bank(
        subject=target_subj or None,
        approval_status="approved",
        db_path=db_path,
    )
    if not raw_rows and bank_path is not None:
        raw_rows = load_practice_bank(bank_path)

    pool: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row in raw_rows:
        q = _normalize_question_dict(row)
        if not q["id"] or q["id"] in seen_ids:
            continue
        if q["subject"] not in APPROVED_SUBJECTS:
            continue
        if target_subj and q["subject"] != target_subj:
            continue
        if allowed_topics and q["topic"] not in allowed_topics:
            continue
        seen_ids.add(q["id"])
        pool.append(q)

    if include_approved_ai:
        for gq in list_generated_questions(approved_only=True, subject=target_subj or None, db_path=db_path):
            q = _normalize_question_dict(gq)
            if not q["id"] or q["id"] in seen_ids:
                continue
            if q["subject"] not in APPROVED_SUBJECTS:
                continue
            if allowed_topics and q["topic"] not in allowed_topics:
                continue
            seen_ids.add(q["id"])
            pool.append(q)

    return pool


def _select_balanced_questions(pool: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Round-robin pick across subjects & topics so a mock exam spans diverse sections."""
    if count <= 0 or not pool:
        return []
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in pool:
        buckets[(item["subject"], item["topic"])].append(item)

    keys = sorted(buckets.keys())
    selected: list[dict[str, Any]] = []
    while len(selected) < count:
        added_any = False
        for k in keys:
            if buckets[k]:
                selected.append(buckets[k].pop(0))
                added_any = True
                if len(selected) >= count:
                    break
        if not added_any:
            break
    return selected


def _resolve_questions_for_ids(question_ids: list[str], db_path: Path | None = None) -> list[dict[str, Any]]:
    all_q = load_exam_question_pool(subject_filter="all", db_path=db_path)
    by_id = {q["id"]: q for q in all_q}
    return [by_id[qid] for qid in question_ids if qid in by_id]


def create_mock_exam(
    student_id: str,
    *,
    title: str = "Timed Mock Exam",
    subject_filter: str = "all",
    topics_filter: list[str] | None = None,
    question_count: int = 10,
    duration_minutes: int = 15,
    negative_marking: float = 0.25,
    marks_per_question: float = 1.0,
    bank_path: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Create and persist a new timed mock exam session in SQLite."""
    pool = load_exam_question_pool(
        subject_filter=subject_filter,
        topics_filter=topics_filter,
        bank_path=bank_path,
        db_path=db_path,
    )
    if not pool:
        raise ValueError("No approved questions matched the selected subject/topic filters.")

    selected = _select_balanced_questions(pool, min(max(1, int(question_count)), len(pool)))
    exam_id = f"exam-{uuid.uuid4().hex[:8]}"
    norm_subj = normalize_subject(subject_filter) if subject_filter and subject_filter != "all" else "all"
    config_payload = {
        "negative_marking": max(0.0, float(negative_marking)),
        "marks_per_question": max(0.25, float(marks_per_question)),
        "topics_filter": list(topics_filter or []),
        "requested_count": int(question_count),
        "actual_count": len(selected),
    }

    session = create_exam_session_record(
        exam_id=exam_id,
        student_id=student_id,
        title=title,
        subject_filter=norm_subj,
        duration_minutes=max(1, int(duration_minutes)),
        question_ids=[q["id"] for q in selected],
        config_payload=config_payload,
        db_path=db_path,
    )
    return {
        "session": session,
        "questions": selected,
        "timer": compute_exam_timer(session),
        "palette": build_exam_palette(selected, session.get("answers", {}), session.get("marked_ids", [])),
    }


def compute_exam_timer(
    session: dict[str, Any],
    *,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Compute elapsed seconds, remaining seconds, formatted MM:SS, and expiry flag."""
    total_s = max(60, int(session.get("duration_minutes") or 15) * 60)
    started_raw = str(session.get("started_at") or "").strip()
    now = now_dt or datetime.now()
    try:
        started_dt = datetime.strptime(started_raw, "%Y-%m-%d %H:%M:%S")
        elapsed_s = max(0.0, (now - started_dt).total_seconds())
    except ValueError:
        elapsed_s = 0.0

    remaining_s = max(0.0, total_s - elapsed_s)
    mins = int(remaining_s) // 60
    secs = int(remaining_s) % 60
    is_active = session.get("status") == "in_progress"
    return {
        "total_s": total_s,
        "elapsed_s": round(elapsed_s, 1),
        "remaining_s": round(remaining_s, 1),
        "remaining_mmss": f"{mins:02d}:{secs:02d}",
        "expired": is_active and remaining_s <= 0.0,
    }


def build_exam_palette(
    questions: list[dict[str, Any]],
    answers: dict[str, str],
    marked_ids: list[str] | set[str],
) -> list[dict[str, Any]]:
    """Build question palette entries with answered / unanswered / marked_review status."""
    marked = set(marked_ids or [])
    palette: list[dict[str, Any]] = []
    for idx, q in enumerate(questions, start=1):
        qid = q["id"]
        has_ans = bool(str(answers.get(qid) or "").strip())
        is_marked = qid in marked
        if has_ans and is_marked:
            state = "answered_and_marked"
        elif is_marked:
            state = "marked_review"
        elif has_ans:
            state = "answered"
        else:
            state = "unanswered"
        palette.append(
            {
                "index": idx,
                "question_id": qid,
                "topic": q["topic"],
                "subject": q["subject"],
                "state": state,
                "answered": has_ans,
                "marked": is_marked,
            }
        )
    return palette


def save_mock_exam_progress(
    exam_id: str,
    *,
    answers: dict[str, str],
    marked_ids: list[str] | None = None,
    db_path: Path | None = None,
) -> bool:
    """Persist intermediate exam answers and marked-for-review question IDs."""
    return update_exam_session_state(
        exam_id,
        answers=answers,
        marked_ids=list(marked_ids or []),
        db_path=db_path,
    )


def get_mock_exam_bundle(
    exam_id: str,
    *,
    now_dt: datetime | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Reload an exam session alongside its ordered questions, timer, and palette."""
    session = get_exam_session_record(exam_id, db_path=db_path)
    if session is None:
        return None
    questions = _resolve_questions_for_ids(session["question_ids"], db_path=db_path)
    timer = compute_exam_timer(session, now_dt=now_dt)
    palette = build_exam_palette(questions, session["answers"], session["marked_ids"])
    return {
        "session": session,
        "questions": questions,
        "timer": timer,
        "palette": palette,
    }


def grade_and_submit_mock_exam(
    exam_id: str,
    *,
    answers: dict[str, str] | None = None,
    marked_ids: list[str] | None = None,
    auto_submitted: bool = False,
    time_taken_s: float | None = None,
    now_dt: datetime | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grade a mock exam with optional negative marking, persist attempts & section analytics."""
    session = get_exam_session_record(exam_id, db_path=db_path)
    if session is None:
        raise ValueError(f"Mock exam session '{exam_id}' not found.")

    questions = _resolve_questions_for_ids(session["question_ids"], db_path=db_path)
    if session["status"] in ("completed", "auto_submitted") and session.get("summary"):
        return {
            "session": session,
            "questions": questions,
            "summary": session["summary"],
            "already_submitted": True,
        }

    final_answers = dict(session["answers"] if answers is None else answers)
    final_marked = list(session["marked_ids"] if marked_ids is None else marked_ids)
    cfg = session.get("config", {})
    marks_per_q = float(cfg.get("marks_per_question", 1.0))
    neg_mark = float(cfg.get("negative_marking", 0.25))

    timer = compute_exam_timer(session, now_dt=now_dt)
    elapsed_s = float(time_taken_s) if time_taken_s is not None else float(timer["elapsed_s"])
    total_q = len(questions)
    per_q_time = round(elapsed_s / max(1, total_q), 2)

    correct_count = 0
    incorrect_count = 0
    skipped_count = 0
    raw_marks = 0.0

    subj_stats: dict[str, dict[str, Any]] = {}
    topic_stats: dict[str, dict[str, Any]] = {}
    item_results: list[dict[str, Any]] = []

    for q in questions:
        qid = q["id"]
        subj = q["subject"]
        topic = q["topic"]
        stud_ans = str(final_answers.get(qid) or "").strip()

        s_bucket = subj_stats.setdefault(
            subj,
            {"subject": subj, "total": 0, "attempted": 0, "correct": 0, "incorrect": 0, "skipped": 0, "net_marks": 0.0},
        )
        t_bucket = topic_stats.setdefault(
            topic,
            {"topic": topic, "subject": subj, "total": 0, "attempted": 0, "correct": 0, "incorrect": 0, "skipped": 0, "net_marks": 0.0},
        )
        s_bucket["total"] += 1
        t_bucket["total"] += 1

        if not stud_ans:
            skipped_count += 1
            s_bucket["skipped"] += 1
            t_bucket["skipped"] += 1
            item_results.append(
                {
                    "question_id": qid,
                    "subject": subj,
                    "topic": topic,
                    "question": q["question"],
                    "student_answer": "",
                    "verified_answer": q["answer"],
                    "status": "skipped",
                    "is_correct": False,
                    "marks_awarded": 0.0,
                    "mistake_category": "",
                    "why_it_went_wrong": "Question left unanswered.",
                    "marked_for_review": qid in final_marked,
                }
            )
            continue

        res = submit_practice_attempt(
            session["student_id"],
            q,
            student_answer=stud_ans,
            working_steps="",
            time_taken_s=per_q_time,
            hints_used=0,
            session_type="mock_exam",
            session_id=exam_id,
            db_path=db_path,
        )
        analysis: MistakeAnalysis = res["analysis"]
        s_bucket["attempted"] += 1
        t_bucket["attempted"] += 1

        if analysis.is_correct:
            correct_count += 1
            delta = marks_per_q
            raw_marks += delta
            s_bucket["correct"] += 1
            t_bucket["correct"] += 1
            status_str = "correct"
        else:
            incorrect_count += 1
            delta = -neg_mark
            raw_marks += delta
            s_bucket["incorrect"] += 1
            t_bucket["incorrect"] += 1
            status_str = "incorrect"

        s_bucket["net_marks"] = round(s_bucket["net_marks"] + delta, 2)
        t_bucket["net_marks"] = round(t_bucket["net_marks"] + delta, 2)

        item_results.append(
            {
                "question_id": qid,
                "subject": subj,
                "topic": topic,
                "question": q["question"],
                "student_answer": stud_ans,
                "verified_answer": q["answer"],
                "status": status_str,
                "is_correct": analysis.is_correct,
                "marks_awarded": round(delta, 2),
                "mistake_category": analysis.mistake_category,
                "diagnosis_certainty": analysis.diagnosis_certainty,
                "why_it_went_wrong": analysis.why_it_went_wrong,
                "marked_for_review": qid in final_marked,
            }
        )

    for bucket in (*subj_stats.values(), *topic_stats.values()):
        att = bucket["attempted"]
        bucket["accuracy_pct"] = round((bucket["correct"] / att) * 100.0, 1) if att else 0.0

    max_marks = total_q * marks_per_q
    score_pct = round(max(0.0, (raw_marks / max_marks) * 100.0), 2) if max_marks > 0 else 0.0
    attempted_count = correct_count + incorrect_count
    accuracy_pct = round((correct_count / attempted_count) * 100.0, 1) if attempted_count else 0.0

    summary_payload = {
        "exam_id": exam_id,
        "title": session["title"],
        "auto_submitted": bool(auto_submitted),
        "total_questions": total_q,
        "attempted_count": attempted_count,
        "correct_count": correct_count,
        "incorrect_count": incorrect_count,
        "skipped_count": skipped_count,
        "marks_per_question": marks_per_q,
        "negative_marking": neg_mark,
        "raw_marks": round(raw_marks, 2),
        "max_marks": round(max_marks, 2),
        "negative_deductions": round(incorrect_count * neg_mark, 2),
        "score_pct": score_pct,
        "accuracy_pct": accuracy_pct,
        "time_taken_s": round(elapsed_s, 1),
        "section_by_subject": sorted(subj_stats.values(), key=lambda x: x["subject"]),
        "section_by_topic": sorted(topic_stats.values(), key=lambda x: (x["subject"], x["topic"])),
        "item_results": item_results,
    }

    updated_session = finalize_exam_session_record(
        exam_id,
        status="auto_submitted" if auto_submitted else "completed",
        answers=final_answers,
        marked_ids=final_marked,
        score_pct=score_pct,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        time_taken_s=elapsed_s,
        summary_payload=summary_payload,
        db_path=db_path,
    )

    return {
        "session": updated_session,
        "questions": questions,
        "summary": summary_payload,
        "already_submitted": False,
    }


def check_and_autosubmit_mock_exam(
    exam_id: str,
    *,
    now_dt: datetime | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Auto-submit an active exam session if its countdown timer has expired."""
    bundle = get_mock_exam_bundle(exam_id, now_dt=now_dt, db_path=db_path)
    if bundle is None:
        raise ValueError(f"Mock exam session '{exam_id}' not found.")

    session = bundle["session"]
    timer = bundle["timer"]
    if session["status"] == "in_progress" and timer["expired"]:
        res = grade_and_submit_mock_exam(
            exam_id,
            answers=session["answers"],
            marked_ids=session["marked_ids"],
            auto_submitted=True,
            time_taken_s=float(timer["total_s"]),
            now_dt=now_dt,
            db_path=db_path,
        )
        res["auto_submitted"] = True
        res["timer"] = timer
        return res

    return {
        "auto_submitted": False,
        "session": session,
        "questions": bundle["questions"],
        "timer": timer,
        "palette": bundle["palette"],
        "summary": session.get("summary", {}),
    }


def get_student_mock_history(student_id: str, *, limit: int = 25, db_path: Path | None = None) -> list[dict[str, Any]]:
    return list_exam_sessions(student_id, limit=limit, db_path=db_path)
