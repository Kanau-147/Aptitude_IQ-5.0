"""Exam Readiness Intelligence Engine (Feature 5).

Computes a composite 0-100 readiness score from five measured pillars stored in SQLite:
  1. Accuracy (30%)
  2. Speed & Time Management (15%)
  3. Topic Coverage across the 4 AptitudeIQ subjects (20%)
  4. Mistake Reduction over time (20%)
  5. Practice Consistency & Mock Exam Exposure (15%)

CRITICAL HONESTY RULE:
Never fabricates scores when a student has no recorded practice, diagnostic, or mock-exam evidence.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from core.assessment import compare_pre_post_tests
from core.student_db import (
    get_mistake_records,
    get_student_attempts,
    get_student_mastery_map,
    list_exam_sessions,
)
from core.topics import APPROVED_SUBJECTS, normalize_subject


def _tier_for_score(score: float, has_evidence: bool) -> str:
    if not has_evidence:
        return "Not Yet Assessed"
    if score >= 85.0:
        return "Exam Ready"
    if score >= 70.0:
        return "Strong Contender"
    if score >= 50.0:
        return "Building Momentum"
    if score >= 25.0:
        return "Foundational Stage"
    return "Early Stage"


def compute_exam_readiness(
    student_id: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Compute composite 0-100 Exam Readiness Intelligence report from SQLite history."""
    attempts = get_student_attempts(student_id, limit=2000, db_path=db_path)
    mastery_map = get_student_mastery_map(student_id, db_path=db_path)
    mistakes = get_mistake_records(student_id, limit=1000, db_path=db_path)
    exam_sessions = [
        s for s in list_exam_sessions(student_id, limit=100, db_path=db_path) if s.get("status") in ("completed", "auto_submitted")
    ]
    pre_post = compare_pre_post_tests(student_id, db_path=db_path)

    if not attempts and not exam_sessions:
        zero_components = [
            {"name": "Accuracy", "weight_pct": 30, "score": 0.0, "detail": "No attempts recorded yet."},
            {"name": "Speed & Pacing", "weight_pct": 15, "score": 0.0, "detail": "No timed attempts recorded yet."},
            {"name": "Topic Coverage", "weight_pct": 20, "score": 0.0, "detail": "0 of 4 subjects practiced."},
            {"name": "Mistake Reduction", "weight_pct": 20, "score": 0.0, "detail": "Needs baseline practice or diagnostics."},
            {"name": "Consistency & Mocks", "weight_pct": 15, "score": 0.0, "detail": "0 sessions and 0 mock exams completed."},
        ]
        return {
            "student_id": student_id,
            "has_evidence": False,
            "readiness_score": 0.0,
            "readiness_tier": "Not Yet Assessed",
            "components": zero_components,
            "subject_breakdown": [
                {"subject": s, "topics_practiced": 0, "attempts": 0, "accuracy_pct": 0.0, "avg_mastery": 0.0}
                for s in APPROVED_SUBJECTS
            ],
            "topic_breakdown": [],
            "weak_area_action_plan": [
                {
                    "priority": "High",
                    "area": "Diagnostic Baseline",
                    "recommendation": "Complete a Diagnostic Pre-Test or 5 Practice questions to calibrate your readiness score.",
                    "target_page": "Practice & Quiz",
                },
                {
                    "priority": "Medium",
                    "area": "Timed Simulation",
                    "recommendation": "Take a short 10-minute Timed Mock Exam to measure pacing under time pressure.",
                    "target_page": "Timed Mock Exam",
                },
            ],
            "stats": {"total_attempts": 0, "completed_mocks": 0, "mistakes_logged": 0},
            "disclaimer": (
                "Exam Readiness (0-100) summarizes observed accuracy, solving speed, curriculum coverage, "
                "error reduction, and consistency. It reflects recorded AptitudeIQ activity only."
            ),
        }

    total_att = len(attempts)
    correct_att = sum(1 for a in attempts if a["is_correct"])
    raw_acc = (correct_att / total_att * 100.0) if total_att else 0.0

    # 1. Accuracy (30%) — blend overall attempt accuracy with completed mock exam average if available
    if exam_sessions and total_att:
        avg_mock = sum(float(s["score_pct"]) for s in exam_sessions) / len(exam_sessions)
        acc_score = round(0.65 * raw_acc + 0.35 * avg_mock, 1)
        acc_detail = f"Attempt accuracy {raw_acc:.1f}% across {total_att} Qs; mock avg {avg_mock:.1f}%."
    elif exam_sessions:
        acc_score = round(sum(float(s["score_pct"]) for s in exam_sessions) / len(exam_sessions), 1)
        acc_detail = f"Mock exam average {acc_score:.1f}% across {len(exam_sessions)} exam(s)."
    else:
        acc_score = round(raw_acc, 1)
        acc_detail = f"{correct_att}/{total_att} correct ({raw_acc:.1f}%)."

    # 2. Speed & Pacing (15%) — 45s or faster -> 100, scales down smoothly after 45s
    timed_vals = [float(a["time_taken_s"]) for a in attempts if float(a.get("time_taken_s") or 0.0) > 0]
    if timed_vals:
        avg_t = sum(timed_vals) / len(timed_vals)
        if avg_t <= 45.0:
            speed_score = 100.0
        else:
            speed_score = round(max(15.0, 100.0 - (avg_t - 45.0) * 0.85), 1)
        speed_detail = f"Average solving time {avg_t:.1f}s across {len(timed_vals)} timed item(s) (target <= 45s)."
    else:
        speed_score = 50.0
        speed_detail = "No timed responses recorded yet; neutral pacing baseline (50/100)."

    # 3. Topic Coverage (20%) — subjects covered (40%) + distinct topics practiced >= 1 time (60%)
    subj_attempts: dict[str, list[dict[str, Any]]] = defaultdict(list)
    topic_attempts: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for a in attempts:
        subj = normalize_subject(str(a.get("subject") or ""), topic=str(a.get("topic") or "")) or "Quantitative Aptitude"
        subj_attempts[subj].append(a)
        topic_attempts[str(a.get("topic") or "General Aptitude")].append(a)

    covered_subjects = sum(1 for s in APPROVED_SUBJECTS if subj_attempts.get(s))
    distinct_topics = len(topic_attempts)
    subj_cov_part = (covered_subjects / len(APPROVED_SUBJECTS)) * 40.0
    topic_cov_part = min(1.0, distinct_topics / 12.0) * 60.0
    coverage_score = round(subj_cov_part + topic_cov_part, 1)
    coverage_detail = f"{covered_subjects}/{len(APPROVED_SUBJECTS)} core subjects and {distinct_topics} topic(s) practiced."

    # 4. Mistake Reduction (20%) — real improvement over chronological attempts or Pre->Post delta
    if pre_post.get("has_both"):
        err_delta = pre_post["mistakes_pre"] - pre_post["mistakes_post"]
        score_gain = pre_post["score_delta_pct"]
        mr_score = round(max(10.0, min(100.0, 60.0 + score_gain * 0.8 + err_delta * 5.0)), 1)
        mr_detail = f"Measured Pre->Post delta {score_gain:+.1f}% (errors {pre_post['mistakes_pre']} -> {pre_post['mistakes_post']})."
    elif total_att >= 4:
        chrono = list(reversed(attempts))
        mid = len(chrono) // 2
        early = chrono[:mid]
        recent = chrono[mid:]
        early_err = sum(1 for a in early if not a["is_correct"]) / len(early)
        recent_err = sum(1 for a in recent if not a["is_correct"]) / len(recent)
        reduction = early_err - recent_err
        # Combine error reduction + low absolute recent error rate
        mr_score = round(max(0.0, min(100.0, 55.0 + reduction * 45.0 + (1.0 - recent_err) * 20.0)), 1)
        mr_detail = f"Error rate moved from {early_err * 100:.0f}% (early) to {recent_err * 100:.0f}% (recent)."
    else:
        mr_score = 50.0
        mr_detail = "Complete >= 4 attempts or a Pre+Post pair to track error reduction."

    # 5. Consistency & Mocks (15%)
    active_days = len({str(a.get("created_at") or "")[:10] for a in attempts if a.get("created_at")})
    mock_bonus = min(35.0, len(exam_sessions) * 15.0)
    day_pts = min(40.0, active_days * 10.0)
    volume_pts = min(25.0, total_att * 1.25)
    consistency_score = round(min(100.0, mock_bonus + day_pts + volume_pts), 1)
    consistency_detail = f"{active_days} active day(s), {total_att} attempt(s), {len(exam_sessions)} completed mock exam(s)."

    components = [
        {"name": "Accuracy", "weight_pct": 30, "score": acc_score, "detail": acc_detail},
        {"name": "Speed & Pacing", "weight_pct": 15, "score": speed_score, "detail": speed_detail},
        {"name": "Topic Coverage", "weight_pct": 20, "score": coverage_score, "detail": coverage_detail},
        {"name": "Mistake Reduction", "weight_pct": 20, "score": mr_score, "detail": mr_detail},
        {"name": "Consistency & Mocks", "weight_pct": 15, "score": consistency_score, "detail": consistency_detail},
    ]

    composite = round(sum((c["score"] * c["weight_pct"]) / 100.0 for c in components), 1)
    tier = _tier_for_score(composite, True)

    # Subject & Topic Breakdown
    mistake_by_topic = Counter(m["topic"] for m in mistakes if m.get("topic"))
    mistake_cat_by_topic: dict[str, Counter[str]] = defaultdict(Counter)
    for m in mistakes:
        if m.get("topic") and m.get("mistake_category"):
            mistake_cat_by_topic[m["topic"]][m["mistake_category"]] += 1

    subject_breakdown: list[dict[str, Any]] = []
    for subj in APPROVED_SUBJECTS:
        s_atts = subj_attempts.get(subj, [])
        s_topics = {a["topic"] for a in s_atts}
        s_acc = round((sum(1 for a in s_atts if a["is_correct"]) / len(s_atts)) * 100.0, 1) if s_atts else 0.0
        s_masteries = [float(mastery_map[t]["mastery_score"]) for t in s_topics if t in mastery_map]
        avg_m = round(sum(s_masteries) / len(s_masteries), 1) if s_masteries else 0.0
        subject_breakdown.append(
            {
                "subject": subj,
                "topics_practiced": len(s_topics),
                "attempts": len(s_atts),
                "accuracy_pct": s_acc,
                "avg_mastery": avg_m,
            }
        )

    topic_breakdown: list[dict[str, Any]] = []
    all_topics = sorted(set(topic_attempts.keys()) | set(mastery_map.keys()))
    for t in all_topics:
        t_atts = topic_attempts.get(t, [])
        m_row = mastery_map.get(t, {})
        subj = normalize_subject(str(m_row.get("subject") or ""), topic=t) or "Quantitative Aptitude"
        t_acc = round((sum(1 for a in t_atts if a["is_correct"]) / len(t_atts)) * 100.0, 1) if t_atts else 0.0
        dom_cat = mistake_cat_by_topic[t].most_common(1)[0][0] if mistake_cat_by_topic.get(t) else ""
        topic_breakdown.append(
            {
                "topic": t,
                "subject": subj,
                "mastery_score": float(m_row.get("mastery_score", 0.0)),
                "status": str(m_row.get("status") or "Learning"),
                "attempts_count": int(m_row.get("attempts_count") or len(t_atts)),
                "accuracy_pct": t_acc,
                "mistake_count": int(mistake_by_topic.get(t, 0)),
                "dominant_mistake": dom_cat,
            }
        )
    topic_breakdown.sort(key=lambda x: (x["mastery_score"], -x["mistake_count"], x["topic"]))

    # Weak-Area Action Plan
    action_plan: list[dict[str, Any]] = []
    weak_topics = [tb for tb in topic_breakdown if tb["mastery_score"] < 65.0 or tb["mistake_count"] >= 2]
    for tb in weak_topics[:3]:
        fix_hint = f" Focus on fixing `{tb['dominant_mistake']}`." if tb["dominant_mistake"] else ""
        action_plan.append(
            {
                "priority": "High" if tb["mastery_score"] < 45.0 else "Medium",
                "area": f"{tb['topic']} ({tb['subject']})",
                "recommendation": (
                    f"Current mastery {tb['mastery_score']:.1f}/100 ({tb['mistake_count']} error(s)). "
                    f"Run a 5-question Revision Drill or adaptive practice.{fix_hint}"
                ),
                "target_page": "Personalized Learning Path",
                "topic": tb["topic"],
            }
        )

    uncovered = [sb["subject"] for sb in subject_breakdown if sb["attempts"] == 0]
    if uncovered:
        action_plan.append(
            {
                "priority": "Medium",
                "area": f"Uncovered Subjects: {', '.join(uncovered)}",
                "recommendation": f"Practice at least 1 topic in {', '.join(uncovered)} to raise Topic Coverage above {coverage_score:.0f}/100.",
                "target_page": "Practice & Quiz",
            }
        )

    if not exam_sessions:
        action_plan.append(
            {
                "priority": "Medium",
                "area": "Mock Exam Stamina",
                "recommendation": "Complete at least 1 Timed Mock Exam to benchmark accuracy under countdown pressure.",
                "target_page": "Timed Mock Exam",
            }
        )

    if not action_plan:
        action_plan.append(
            {
                "priority": "Low",
                "area": "Maintain Peak Readiness",
                "recommendation": "All practiced topics are strong. Keep retention sharp with timed mixed Mock Exams.",
                "target_page": "Timed Mock Exam",
            }
        )

    return {
        "student_id": student_id,
        "has_evidence": True,
        "readiness_score": composite,
        "readiness_tier": tier,
        "components": components,
        "subject_breakdown": subject_breakdown,
        "topic_breakdown": topic_breakdown,
        "weak_area_action_plan": action_plan,
        "stats": {
            "total_attempts": total_att,
            "completed_mocks": len(exam_sessions),
            "mistakes_logged": len(mistakes),
        },
        "disclaimer": (
            "Exam Readiness (0-100) summarizes observed accuracy, solving speed, curriculum coverage, "
            "error reduction, and consistency. It reflects recorded AptitudeIQ activity only."
        ),
    }
