"""Intelligent Spaced-Repetition Revision Scheduler (Feature 4).

Models memory decay using a forgetting curve R = exp(-delta_t / S) combined with
topic mastery scores and mistake frequency, persists schedules to SQLite
(`revision_schedule`), and generates focused 5-question revision drills.
"""
from __future__ import annotations

import math
import uuid
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from core.assessment import submit_practice_attempt
from core.exam_engine import load_exam_question_pool
from core.mistakes import MistakeAnalysis
from core.student_db import (
    get_mistake_records,
    get_revision_schedule,
    get_student_attempts,
    get_student_mastery_map,
    log_learning_activity,
    upsert_revision_item,
)
from core.topics import normalize_subject

STARTER_FOUNDATION_TOPICS: tuple[str, ...] = (
    "Percentages",
    "Number System & Fractions",
    "Profit and Loss",
    "Number Series",
    "Verbal Ability",
    "Quadratic Equations",
)


def _parse_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return None


def compute_retention_and_urgency(
    *,
    mastery_score: float,
    mistake_count: int,
    interval_days: int = 1,
    last_practiced: str | None = None,
    scheduled_date: str | None = None,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Compute forgetting-curve retention (%) and revision urgency (0-100)."""
    now = now_dt or datetime.now()
    last_dt = _parse_dt(last_practiced)
    if last_dt is None:
        days_since = 3.0 if mistake_count > 0 else 1.0
    else:
        days_since = max(0.1, (now - last_dt).total_seconds() / 86400.0)

    # Stability grows with spaced-repetition interval and verified mastery
    stability = max(1.2, float(interval_days) * (0.65 + (max(0.0, float(mastery_score)) / 100.0)))
    retention = math.exp(-days_since / stability)
    retention_pct = round(max(0.0, min(100.0, retention * 100.0)), 1)

    sched_dt = _parse_dt(scheduled_date)
    overdue_days = 0.0
    if sched_dt is not None:
        overdue_days = max(0.0, (now.date() - sched_dt.date()).days)

    urgency = (
        (1.0 - retention) * 42.0
        + max(0.0, 100.0 - float(mastery_score)) * 0.34
        + min(18.0, int(mistake_count) * 4.5)
        + min(12.0, overdue_days * 3.0)
    )
    urgency_score = round(max(0.0, min(100.0, urgency)), 1)
    return {
        "retention_pct": retention_pct,
        "urgency_score": urgency_score,
        "days_since_practice": round(days_since, 2),
        "overdue_days": int(overdue_days),
        "stability_days": round(stability, 2),
    }


def sync_revision_schedule(
    student_id: str,
    *,
    now_dt: datetime | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Recompute and persist the student's spaced-repetition queue in SQLite."""
    now = now_dt or datetime.now()
    today_str = now.strftime("%Y-%m-%d")

    mastery_map = get_student_mastery_map(student_id, db_path=db_path)
    mistakes = get_mistake_records(student_id, limit=500, db_path=db_path)
    attempts = get_student_attempts(student_id, limit=500, db_path=db_path)
    existing_rows = get_revision_schedule(student_id, db_path=db_path)

    mistake_counts = Counter(m["topic"] for m in mistakes if m.get("topic"))
    attempt_counts = Counter(a["topic"] for a in attempts if a.get("topic"))
    latest_by_topic: dict[str, dict[str, Any]] = {}
    for row in existing_rows:
        t = row["topic"]
        prev = latest_by_topic.get(t)
        if prev is None or str(row.get("updated_at", "")) >= str(prev.get("updated_at", "")):
            latest_by_topic[t] = row

    tracked_topics = set(mastery_map.keys()) | set(mistake_counts.keys()) | set(attempt_counts.keys())
    if not tracked_topics:
        tracked_topics = set(STARTER_FOUNDATION_TOPICS)

    enriched: list[dict[str, Any]] = []
    for topic in sorted(tracked_topics):
        m_info = mastery_map.get(topic, {})
        m_score = float(m_info.get("mastery_score", 0.0))
        m_cnt = int(mistake_counts.get(topic, 0))
        att_cnt = int(m_info.get("attempts_count") or attempt_counts.get(topic, 0))
        prev_sched = latest_by_topic.get(topic, {})
        interval_days = max(1, int(prev_sched.get("interval_days") or 1))
        prev_status = str(prev_sched.get("revision_status") or "")
        sched_date = str(prev_sched.get("scheduled_date") or today_str)
        last_practiced = m_info.get("last_practiced") or prev_sched.get("updated_at")

        # High mistakes or weak mastery force immediate review queue
        if att_cnt > 0 and (m_cnt >= 2 or m_score < 55.0):
            sched_date = today_str if prev_status != "completed" or m_cnt >= 2 else sched_date
            status = "due"
            interval_days = 1 if m_score < 45.0 else interval_days
        elif att_cnt == 0:
            status = "upcoming"
            sched_date = prev_sched.get("scheduled_date") or today_str
        else:
            sched_dt = _parse_dt(sched_date)
            if sched_dt is not None and sched_dt.date() <= now.date() and prev_status != "completed":
                status = "due"
            elif prev_status == "completed" and sched_dt is not None and sched_dt.date() > now.date():
                status = "completed"
            else:
                status = prev_status or "upcoming"

        curve = compute_retention_and_urgency(
            mastery_score=m_score,
            mistake_count=m_cnt,
            interval_days=interval_days,
            last_practiced=last_practiced,
            scheduled_date=sched_date,
            now_dt=now,
        )

        # If forgetting curve retention dropped below 55% on a practiced topic, mark due now
        if att_cnt > 0 and curve["retention_pct"] < 55.0:
            status = "due"
            sched_date = today_str

        subj = normalize_subject(str(m_info.get("subject") or ""), topic=topic) or "Quantitative Aptitude"
        note = (
            f"{m_cnt} mistake(s), mastery {m_score:.1f}/100, est. retention {curve['retention_pct']:.0f}%."
            if att_cnt > 0
            else "Foundation starter topic — try a 5-question warm-up drill."
        )

        upsert_revision_item(
            student_id,
            topic=topic,
            scheduled_date=sched_date,
            revision_status=status,
            performance_score=m_score,
            interval_days=interval_days,
            notes=note,
            subject=subj,
            db_path=db_path,
        )

        enriched.append(
            {
                "student_id": student_id,
                "subject": subj,
                "topic": topic,
                "scheduled_date": sched_date,
                "revision_status": status,
                "mastery_score": m_score,
                "attempts_count": att_cnt,
                "mistake_count": m_cnt,
                "interval_days": interval_days,
                "retention_pct": curve["retention_pct"],
                "urgency_score": curve["urgency_score"],
                "days_since_practice": curve["days_since_practice"],
                "notes": note,
            }
        )

    status_rank = {"due": 0, "upcoming": 1, "completed": 2}
    enriched.sort(
        key=lambda x: (
            status_rank.get(x["revision_status"], 1),
            -x["urgency_score"],
            x["mastery_score"],
            x["topic"],
        )
    )
    return enriched


def build_revision_drill(
    student_id: str,
    *,
    topic: str | None = None,
    count: int = 5,
    bank_path: Path | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Build a focused 5-question revision drill prioritizing weak/high-mistake topics."""
    queue = sync_revision_schedule(student_id, db_path=db_path)
    pool = load_exam_question_pool(subject_filter="all", bank_path=bank_path, db_path=db_path)
    if not pool:
        return []

    attempts = get_student_attempts(student_id, limit=300, db_path=db_path)
    wrong_qids = {a["question_id"] for a in attempts if not a["is_correct"] and a.get("question_id")}
    seen_qids = {a["question_id"] for a in attempts if a.get("question_id")}

    priority_topics: list[str] = []
    if topic and topic.strip():
        priority_topics.append(topic.strip())
    for item in queue:
        if item["topic"] not in priority_topics:
            priority_topics.append(item["topic"])

    chosen: list[dict[str, Any]] = []
    chosen_ids: set[str] = set()

    def _pick_from_topic(t_name: str) -> None:
        candidates = [q for q in pool if q["topic"] == t_name and q["id"] not in chosen_ids]
        # Prefer previously missed questions first, then unseen, then rest
        candidates.sort(
            key=lambda q: (
                0 if q["id"] in wrong_qids else (1 if q["id"] not in seen_qids else 2),
                {"Easy": 0, "Medium": 1, "Hard": 2}.get(q["difficulty"], 1),
                q["id"],
            )
        )
        for q in candidates:
            chosen.append(q)
            chosen_ids.add(q["id"])
            if len(chosen) >= count:
                return

    if topic and topic.strip():
        _pick_from_topic(topic.strip())

    for t in priority_topics:
        if len(chosen) >= count:
            break
        _pick_from_topic(t)

    if len(chosen) < count:
        for q in pool:
            if q["id"] not in chosen_ids:
                chosen.append(q)
                chosen_ids.add(q["id"])
                if len(chosen) >= count:
                    break

    return chosen[: max(1, int(count))]


def submit_revision_drill(
    student_id: str,
    responses: list[dict[str, Any]],
    *,
    now_dt: datetime | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grade a revision drill and update spaced-repetition intervals in `revision_schedule`."""
    if not responses:
        raise ValueError("Cannot submit an empty revision drill.")

    now = now_dt or datetime.now()
    drill_id = f"rev-{uuid.uuid4().hex[:8]}"
    existing_map: dict[str, dict[str, Any]] = {}
    for row in get_revision_schedule(student_id, db_path=db_path):
        existing_map[row["topic"]] = row

    correct_total = 0
    topic_counts: dict[str, list[bool]] = {}
    item_feedback: list[dict[str, Any]] = []

    for r in responses:
        q_item = r["question_item"]
        ans = str(r.get("student_answer") or "").strip()
        steps = str(r.get("working_steps") or "").strip()
        t_sec = max(0.0, float(r.get("time_taken_s") or 0.0))

        res = submit_practice_attempt(
            student_id,
            q_item,
            student_answer=ans,
            working_steps=steps,
            time_taken_s=t_sec,
            session_type="revision_drill",
            session_id=drill_id,
            db_path=db_path,
        )
        analysis: MistakeAnalysis = res["analysis"]
        topic = str(q_item.get("topic") or "General Aptitude")
        topic_counts.setdefault(topic, []).append(analysis.is_correct)
        if analysis.is_correct:
            correct_total += 1
        item_feedback.append(
            {
                "question_id": q_item.get("id", ""),
                "topic": topic,
                "question": q_item.get("question", ""),
                "student_answer": ans,
                "verified_answer": q_item.get("answer", ""),
                "is_correct": analysis.is_correct,
                "mistake_category": analysis.mistake_category,
                "why_it_went_wrong": analysis.why_it_went_wrong,
            }
        )

    topic_updates: list[dict[str, Any]] = []
    for topic, outcomes in topic_counts.items():
        acc_pct = round((sum(1 for x in outcomes if x) / len(outcomes)) * 100.0, 1)
        prev = existing_map.get(topic, {})
        prev_interval = max(1, int(prev.get("interval_days") or 1))

        if acc_pct >= 80.0:
            next_interval = min(30, max(2, prev_interval * 2))
            next_status = "completed"
            next_date = (now + timedelta(days=next_interval)).strftime("%Y-%m-%d")
        elif acc_pct >= 60.0:
            next_interval = min(14, max(2, prev_interval + 1))
            next_status = "upcoming"
            next_date = (now + timedelta(days=next_interval)).strftime("%Y-%m-%d")
        else:
            next_interval = 1
            next_status = "due"
            next_date = now.strftime("%Y-%m-%d")

        subj = normalize_subject("", topic=topic) or "Quantitative Aptitude"
        note = f"Drill accuracy {acc_pct:.0f}% -> next review in {next_interval} day(s)."
        upsert_revision_item(
            student_id,
            topic=topic,
            scheduled_date=next_date,
            revision_status=next_status,
            performance_score=acc_pct,
            interval_days=next_interval,
            notes=note,
            subject=subj,
            db_path=db_path,
        )
        log_learning_activity(
            student_id,
            topic=topic,
            subtopic=f"Revision Drill ({sum(outcomes)}/{len(outcomes)})",
            activity_type="revision_drill",
            title=note,
            status="completed",
            db_path=db_path,
        )
        topic_updates.append(
            {
                "topic": topic,
                "drill_accuracy_pct": acc_pct,
                "next_interval_days": next_interval,
                "next_scheduled_date": next_date,
                "revision_status": next_status,
            }
        )

    total_q = len(responses)
    score_pct = round((correct_total / total_q) * 100.0, 1)
    return {
        "drill_id": drill_id,
        "total_questions": total_q,
        "correct_count": correct_total,
        "score_pct": score_pct,
        "topic_updates": topic_updates,
        "item_feedback": item_feedback,
    }
