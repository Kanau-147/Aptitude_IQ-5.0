"""Adaptive Practice Selector and Pre-Test / Post-Test Assessment Engine.

CRITICAL HONESTY RULE:
All pre-test and post-test comparisons compute true measured differences strictly from
stored SQLite assessments and attempts. The system never fabricates post-test gains.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from core.adaptive import refresh_student_topic_mastery
from core.calculator import calculate
from core.concept_graph import generate_learning_path
from core.config import load_settings
from core.mistakes import MistakeAnalysis, analyze_mistake
from core.student_db import (
    get_student_assessments,
    get_student_attempts,
    get_student_mastery_map,
    list_generated_questions,
    record_attempt,
    save_assessment,
)
from core.topics import APPROVED_SUBJECTS, normalize_subject


def load_practice_bank(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or load_settings().practice_bank_file
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return list(data) if isinstance(data, list) else []


def validate_practice_bank(path: Path | None = None) -> dict[str, Any]:
    """Validate structure, unique IDs, strict 4-subject scope, difficulties, and math expressions."""
    from core.evaluation import answers_match

    bank = load_practice_bank(path)
    errors: list[str] = []
    seen_ids: set[str] = set()
    subject_counts: dict[str, int] = {s: 0 for s in APPROVED_SUBJECTS}

    if not bank:
        return {"ok": False, "count": 0, "errors": ["Practice bank is empty or missing."], "subjects": subject_counts}

    for idx, item in enumerate(bank):
        qid = str(item.get("id") or "").strip()
        if not qid:
            errors.append(f"Item at index {idx} is missing 'id'.")
        elif qid in seen_ids:
            errors.append(f"Duplicate question id '{qid}'.")
        seen_ids.add(qid)

        topic = str(item.get("topic") or "").strip()
        subj = normalize_subject(str(item.get("subject") or ""), topic=topic)
        if subj not in APPROVED_SUBJECTS:
            errors.append(f"Item '{qid}' has non-approved subject '{item.get('subject')}' (topic='{topic}').")
        else:
            subject_counts[subj] += 1

        diff = str(item.get("difficulty") or "").strip().title()
        if diff not in ("Easy", "Medium", "Hard"):
            errors.append(f"Item '{qid}' has invalid difficulty '{item.get('difficulty')}'.")

        if not str(item.get("question") or "").strip():
            errors.append(f"Item '{qid}' has empty question text.")
        if not str(item.get("answer") or "").strip():
            errors.append(f"Item '{qid}' has empty answer.")

        expr = str(item.get("math_check_expr") or "").strip()
        if expr:
            res = calculate(expr)
            if not res.ok:
                errors.append(f"Item '{qid}' math_check_expr failed: {res.error}")
            elif not answers_match(str(item.get("answer") or ""), res.result):
                errors.append(f"Item '{qid}' answer '{item.get('answer')}' != '{res.result}'.")

    return {
        "ok": len(errors) == 0,
        "count": len(bank),
        "errors": errors,
        "subjects": subject_counts,
    }


def list_practice_topics(path: Path | None = None, *, subject_filter: str | None = None) -> list[str]:
    bank = load_practice_bank(path)
    target_subj = normalize_subject(subject_filter) if subject_filter and subject_filter != "all" else ""
    seen: list[str] = []
    for item in bank:
        t = str(item.get("topic") or "").strip()
        if not t:
            continue
        if target_subj:
            item_subj = normalize_subject(str(item.get("subject") or ""), topic=t)
            if item_subj != target_subj:
                continue
        if t not in seen:
            seen.append(t)
    return seen


def select_adaptive_question(
    student_id: str,
    topic: str,
    *,
    requested_difficulty: str | None = None,
    subject_filter: str | None = None,
    exclude_ids: set[str] | None = None,
    include_approved_ai: bool = True,
    bank_path: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Pick a practice question matching the student's adaptive difficulty for `topic`."""
    mastery_map = get_student_mastery_map(student_id, db_path=db_path)
    target_diff = requested_difficulty or mastery_map.get(topic, {}).get("current_difficulty") or "Easy"
    excluded = exclude_ids or set()
    target_subj = normalize_subject(subject_filter) if subject_filter and subject_filter != "all" else ""

    pool: list[dict[str, Any]] = [
        q
        for q in load_practice_bank(bank_path)
        if q.get("topic") == topic
        and q.get("assessment_role", "practice") == "practice"
        and (not target_subj or normalize_subject(str(q.get("subject") or ""), topic=topic) == target_subj)
    ]
    if include_approved_ai:
        for gq in list_generated_questions(approved_only=True, topic=topic, subject=target_subj or None, db_path=db_path):
            pool.append(
                {
                    "id": gq["id"],
                    "subject": gq.get("subject") or normalize_subject("", topic=gq["topic"]),
                    "topic": gq["topic"],
                    "subtopic": gq["subtopic"],
                    "difficulty": gq["difficulty"],
                    "question": gq["question_text"],
                    "answer": gq["correct_answer"],
                    "math_check_expr": gq["math_verification_expr"],
                    "expected_method": gq["expected_method"],
                    "hint": gq["explanation"],
                    "step_by_step": gq["step_by_step_solution"],
                    "source_kind": "teacher_approved_ai",
                }
            )

    if not pool:
        return None

    unseen = [q for q in pool if q.get("id") not in excluded]
    candidates = unseen or pool

    exact = [q for q in candidates if q.get("difficulty") == target_diff]
    if exact:
        return exact[0]

    # Smooth fallback to nearest available difficulty
    fallback_order = {
        "Easy": ("Medium", "Hard"),
        "Medium": ("Easy", "Hard"),
        "Hard": ("Medium", "Easy"),
    }.get(target_diff, ("Easy", "Medium", "Hard"))
    for d in fallback_order:
        near = [q for q in candidates if q.get("difficulty") == d]
        if near:
            return near[0]
    return candidates[0]


def get_diagnostic_set(
    assessment_type: str = "pretest",
    *,
    topics_filter: list[str] | None = None,
    bank_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return paired diagnostic questions for `pretest` or `posttest`."""
    role = assessment_type.strip().lower()
    if role not in ("pretest", "posttest"):
        raise ValueError("assessment_type must be 'pretest' or 'posttest'.")
    bank = load_practice_bank(bank_path)
    items = [q for q in bank if q.get("assessment_role") == role]
    if topics_filter:
        allowed = set(topics_filter)
        items = [q for q in items if q.get("topic") in allowed]
    return items


def submit_practice_attempt(
    student_id: str,
    question_item: dict[str, Any],
    *,
    student_answer: str,
    working_steps: str = "",
    time_taken_s: float = 0.0,
    hints_used: int = 0,
    session_type: str = "practice",
    session_id: str = "",
    use_llm: bool = False,
    groq_client: Any | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Evaluate a submitted practice answer, diagnose mistakes, save attempt, and refresh mastery."""
    topic = str(question_item.get("topic") or "General Aptitude")
    subject = normalize_subject(str(question_item.get("subject") or ""), topic=topic)
    difficulty = str(question_item.get("difficulty") or "Medium")
    verified_answer = str(question_item.get("answer") or "")

    analysis: MistakeAnalysis = analyze_mistake(
        question=str(question_item.get("question") or ""),
        student_answer=student_answer,
        verified_answer=verified_answer,
        topic=topic,
        subtopic=str(question_item.get("subtopic") or ""),
        difficulty=difficulty,
        working_steps=working_steps,
        expected_method=str(question_item.get("expected_method") or ""),
        step_by_step_solution=str(question_item.get("step_by_step") or ""),
        use_llm=use_llm,
        groq_client=groq_client,
    )

    attempt_id = record_attempt(
        student_id,
        session_id=session_id,
        question_id=str(question_item.get("id") or ""),
        question_text=str(question_item.get("question") or ""),
        subject=subject,
        topic=topic,
        subtopic=str(question_item.get("subtopic") or ""),
        difficulty=difficulty,
        selected_answer=student_answer,
        verified_answer=verified_answer,
        working_steps=working_steps,
        is_correct=analysis.is_correct,
        time_taken_s=time_taken_s,
        hints_used=hints_used,
        mistake_category=analysis.mistake_category,
        mistake_confidence=analysis.diagnosis_certainty if not analysis.is_correct else "",
        mistake_reason=analysis.why_it_went_wrong if not analysis.is_correct else "",
        session_type=session_type,
        db_path=db_path,
    )

    mastery = refresh_student_topic_mastery(student_id, topic, db_path=db_path)
    return {
        "attempt_id": attempt_id,
        "analysis": analysis,
        "mastery": mastery,
    }


def submit_diagnostic_assessment(
    student_id: str,
    assessment_type: str,
    responses: list[dict[str, Any]],
    *,
    pair_id: str = "default",
    subject_filter: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grade and persist a full Pre-Test or Post-Test session and generate weak-topic path."""
    atype = assessment_type.strip().lower()
    if atype not in ("pretest", "posttest"):
        raise ValueError("assessment_type must be 'pretest' or 'posttest'.")
    if not responses:
        raise ValueError("Cannot submit an empty assessment.")

    session_id = f"{atype}-{uuid.uuid4().hex[:8]}"
    correct_count = 0
    total_time = 0.0
    topic_totals: dict[str, int] = defaultdict(int)
    topic_correct: dict[str, int] = defaultdict(int)
    item_feedback: list[dict[str, Any]] = []

    for r in responses:
        q_item = r["question_item"]
        ans = str(r.get("student_answer") or "")
        steps = str(r.get("working_steps") or "")
        t_sec = max(0.0, float(r.get("time_taken_s") or 0.0))
        hints = int(r.get("hints_used") or 0)

        res = submit_practice_attempt(
            student_id,
            q_item,
            student_answer=ans,
            working_steps=steps,
            time_taken_s=t_sec,
            hints_used=hints,
            session_type=atype,
            session_id=session_id,
            db_path=db_path,
        )
        analysis: MistakeAnalysis = res["analysis"]
        topic = str(q_item.get("topic") or "General Aptitude")
        topic_totals[topic] += 1
        total_time += t_sec
        if analysis.is_correct:
            correct_count += 1
            topic_correct[topic] += 1

        item_feedback.append(
            {
                "question_id": q_item.get("id", ""),
                "topic": topic,
                "question": q_item.get("question", ""),
                "student_answer": ans,
                "verified_answer": q_item.get("answer", ""),
                "is_correct": analysis.is_correct,
                "mistake_category": analysis.mistake_category,
                "diagnosis_certainty": analysis.diagnosis_certainty,
                "why_it_went_wrong": analysis.why_it_went_wrong,
            }
        )

    total_q = len(responses)
    score_pct = round((correct_count / total_q) * 100.0, 2)
    avg_time_s = round(total_time / total_q, 2)

    topic_scores: dict[str, float] = {}
    weak_topics: list[str] = []
    for t, cnt in topic_totals.items():
        pct = round((topic_correct[t] / cnt) * 100.0, 1)
        topic_scores[t] = pct
        if pct < 65.0:
            weak_topics.append(t)

    assessment_id = save_assessment(
        student_id,
        assessment_type=atype,
        pair_id=pair_id,
        score_pct=score_pct,
        total_questions=total_q,
        correct_count=correct_count,
        incorrect_count=total_q - correct_count,
        avg_time_s=avg_time_s,
        total_time_s=round(total_time, 2),
        subject_filter=subject_filter,
        weak_topics=weak_topics,
        topic_scores=topic_scores,
        db_path=db_path,
    )

    learning_path = generate_learning_path(student_id, db_path=db_path)

    return {
        "assessment_id": assessment_id,
        "session_id": session_id,
        "assessment_type": atype,
        "score_pct": score_pct,
        "correct_count": correct_count,
        "total_questions": total_q,
        "avg_time_s": avg_time_s,
        "weak_topics": weak_topics,
        "topic_scores": topic_scores,
        "item_feedback": item_feedback,
        "learning_path": learning_path,
    }


def compare_pre_post_tests(
    student_id: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Compare measured Pre-Test and Post-Test scores without fabricating any gains."""
    assessments = get_student_assessments(student_id, db_path=db_path)
    pretests = [a for a in assessments if a["assessment_type"] == "pretest"]
    posttests = [a for a in assessments if a["assessment_type"] == "posttest"]

    if not pretests or not posttests:
        return {
            "has_both": False,
            "pretests_count": len(pretests),
            "posttests_count": len(posttests),
            "message": (
                "Complete both a Diagnostic Pre-Test and a Post-Test to view measured score deltas."
            ),
        }

    # Earliest pretest (baseline) vs latest posttest
    pre = pretests[-1]
    post = posttests[0]

    pre_attempts = get_student_attempts(student_id, session_type="pretest", db_path=db_path)
    post_attempts = get_student_attempts(student_id, session_type="posttest", db_path=db_path)
    pre_mistakes = sum(1 for a in pre_attempts if not a.get("is_correct"))
    post_mistakes = sum(1 for a in post_attempts if not a.get("is_correct"))

    all_topics = sorted(set(pre["topic_scores"].keys()) | set(post["topic_scores"].keys()))
    topic_comparison = []
    for t in all_topics:
        p_val = pre["topic_scores"].get(t)
        q_val = post["topic_scores"].get(t)
        delta = round(q_val - p_val, 1) if (p_val is not None and q_val is not None) else None
        topic_comparison.append(
            {
                "topic": t,
                "pretest_pct": p_val,
                "posttest_pct": q_val,
                "delta_pct": delta,
            }
        )

    return {
        "has_both": True,
        "student_id": student_id,
        "pretest": pre,
        "posttest": post,
        "pre_score_pct": pre["score_pct"],
        "post_score_pct": post["score_pct"],
        "score_delta_pct": round(post["score_pct"] - pre["score_pct"], 2),
        "avg_time_pre_s": pre["avg_time_s"],
        "avg_time_post_s": post["avg_time_s"],
        "time_delta_s": round(post["avg_time_s"] - pre["avg_time_s"], 2),
        "mistakes_pre": pre_mistakes,
        "mistakes_post": post_mistakes,
        "mistake_reduction": pre_mistakes - post_mistakes,
        "topic_comparison": topic_comparison,
    }


def export_comparison_csv(comparison: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["topic", "pretest_pct", "posttest_pct", "delta_pct"])
    for row in comparison.get("topic_comparison", []):
        writer.writerow([row["topic"], row["pretest_pct"], row["posttest_pct"], row["delta_pct"]])
    return buf.getvalue()


def export_comparison_json(comparison: dict[str, Any]) -> str:
    return json.dumps(comparison, indent=2, ensure_ascii=False)
