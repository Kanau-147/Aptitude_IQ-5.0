"""Adaptive Difficulty Engine and Topic Mastery Scoring for AptitudeIQ.

TRANSPARENCY & LIMITATION DISCLOSURE:
Topic Mastery (0-100) is a practice-based progress indicator calculated from a student's
accuracy, difficulty level, attempt volume, recent consistency, repeated mistakes, and
hint usage. It is NOT a scientific IQ test or generalized intelligence measurement.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.student_db import get_student_attempts, upsert_topic_mastery

DIFFICULTY_LEVELS: tuple[str, ...] = ("Easy", "Medium", "Hard")
DIFFICULTY_WEIGHTS: dict[str, float] = {
    "Easy": 0.85,
    "Medium": 1.00,
    "Hard": 1.15,
}

MASTERY_DISCLAIMER = (
    "Topic Mastery (0-100) measures observed practice progress in this topic based on accuracy, "
    "question difficulty, consistency, and hints used. It is not a scientific IQ or intelligence test."
)


@dataclass(frozen=True)
class MasteryResult:
    topic: str
    mastery_score: float
    status: str  # "Not started" | "Learning" | "Improving" | "Proficient"
    attempts_count: int
    correct_count: int
    recent_streak: int
    recommended_difficulty: str
    difficulty_reason: str
    breakdown: dict[str, float] = field(default_factory=dict)
    disclaimer: str = MASTERY_DISCLAIMER


@dataclass(frozen=True)
class DifficultyDecision:
    current_difficulty: str
    next_difficulty: str
    changed: bool
    reason: str


def _compute_streak(attempts_newest_first: list[dict[str, Any]]) -> int:
    streak = 0
    for a in attempts_newest_first:
        if a.get("is_correct"):
            streak += 1
        else:
            break
    return streak


def adapt_difficulty(
    topic_attempts_newest_first: list[dict[str, Any]],
    current_difficulty: str = "Easy",
) -> DifficultyDecision:
    """Rule-based adaptive difficulty transition engine.

    Rules prevent abrupt drops after a single mistake and require consistent success
    before advancing to harder problems.
    """
    curr = current_difficulty if current_difficulty in DIFFICULTY_LEVELS else "Easy"
    if not topic_attempts_newest_first:
        return DifficultyDecision(curr, "Easy", curr != "Easy", "Starting at Easy difficulty for baseline calibration.")

    at_curr = [a for a in topic_attempts_newest_first if a.get("difficulty") == curr]
    recent_all = topic_attempts_newest_first[:4]
    consecutive_wrong = 0
    for a in topic_attempts_newest_first:
        if not a.get("is_correct"):
            consecutive_wrong += 1
        else:
            break

    # Promotion rules
    if curr == "Easy":
        recent_easy = [a for a in topic_attempts_newest_first[:4] if a.get("difficulty") == "Easy"]
        if len(recent_easy) >= 2:
            acc = sum(1 for a in recent_easy if a.get("is_correct")) / len(recent_easy)
            if acc >= 0.75 and consecutive_wrong == 0:
                return DifficultyDecision(
                    "Easy",
                    "Medium",
                    True,
                    f"Promoted to Medium after {acc * 100:.0f}% accuracy across {len(recent_easy)} recent Easy questions.",
                )

    elif curr == "Medium":
        recent_med = at_curr[:4]
        if len(recent_med) >= 3:
            acc = sum(1 for a in recent_med if a.get("is_correct")) / len(recent_med)
            avg_hints = sum(int(a.get("hints_used", 0)) for a in recent_med) / len(recent_med)
            if acc >= 0.80 and avg_hints <= 1.0 and consecutive_wrong == 0:
                return DifficultyDecision(
                    "Medium",
                    "Hard",
                    True,
                    f"Promoted to Hard after {acc * 100:.0f}% accuracy on {len(recent_med)} Medium questions with minimal hints.",
                )

    # Gradual demotion rules: NEVER drop on a single mistake
    if consecutive_wrong >= 2:
        if curr == "Hard":
            return DifficultyDecision(
                "Hard",
                "Medium",
                True,
                "Stepped down to Medium after 2+ consecutive incorrect attempts on Hard.",
            )
        if curr == "Medium":
            return DifficultyDecision(
                "Medium",
                "Easy",
                True,
                "Stepped down to Easy to rebuild core accuracy after 2+ consecutive incorrect attempts.",
            )

    if len(recent_all) >= 3:
        recent_acc = sum(1 for a in recent_all if a.get("is_correct")) / len(recent_all)
        if recent_acc < 0.45:
            if curr == "Hard":
                return DifficultyDecision(
                    "Hard",
                    "Medium",
                    True,
                    f"Adjusted from Hard to Medium because recent accuracy was {recent_acc * 100:.0f}%.",
                )
            if curr == "Medium":
                return DifficultyDecision(
                    "Medium",
                    "Easy",
                    True,
                    f"Adjusted from Medium to Easy because recent accuracy was {recent_acc * 100:.0f}%.",
                )

    return DifficultyDecision(
        curr,
        curr,
        False,
        f"Maintaining {curr} difficulty while gathering consistent evidence.",
    )


def compute_topic_mastery(
    topic: str,
    topic_attempts_newest_first: list[dict[str, Any]],
    current_difficulty: str = "Easy",
) -> MasteryResult:
    """Compute explainable 0-100 mastery score and status from a student's attempts in one topic."""
    n = len(topic_attempts_newest_first)
    if n == 0:
        return MasteryResult(
            topic=topic,
            mastery_score=0.0,
            status="Not started",
            attempts_count=0,
            correct_count=0,
            recent_streak=0,
            recommended_difficulty="Easy",
            difficulty_reason="No attempts recorded yet; starting at Easy.",
            breakdown={
                "weighted_accuracy_pct": 0.0,
                "recent_accuracy_pct": 0.0,
                "evidence_confidence": 0.0,
                "mistake_penalty": 0.0,
                "hint_penalty": 0.0,
            },
        )

    weighted_sum = 0.0
    total_weight = 0.0
    correct_count = 0
    total_hints = 0
    mistake_counts: Counter[str] = Counter()

    for a in topic_attempts_newest_first:
        w = DIFFICULTY_WEIGHTS.get(str(a.get("difficulty", "Medium")), 1.0)
        ok = 1.0 if a.get("is_correct") else 0.0
        weighted_sum += w * ok
        total_weight += w
        if ok:
            correct_count += 1
        else:
            cat = str(a.get("mistake_category") or "").strip()
            if cat:
                mistake_counts[cat] += 1
        total_hints += int(a.get("hints_used", 0))

    weighted_acc = (weighted_sum / total_weight) * 100.0 if total_weight > 0 else 0.0
    recent = topic_attempts_newest_first[:5]
    recent_acc = (sum(1 for a in recent if a.get("is_correct")) / len(recent)) * 100.0

    # Blend overall weighted performance (65%) with recent momentum (35%)
    blended_perf = 0.65 * weighted_acc + 0.35 * recent_acc

    # Evidence ramp ensures a single question cannot inflate mastery to Proficient (e.g. 100)
    evidence_factor = min(1.0, n / 5.0)

    # Repeated same-category mistake penalty
    max_repeat = max(mistake_counts.values(), default=0)
    mistake_penalty = min(15.0, max(0, max_repeat - 1) * 4.0)

    # Hint dependency penalty
    avg_hints = total_hints / n
    hint_penalty = min(10.0, avg_hints * 4.0)

    raw_score = blended_perf * evidence_factor - mistake_penalty - hint_penalty
    score = round(max(0.0, min(100.0, raw_score)), 1)

    if n < 2 or score < 45.0:
        status = "Learning"
    elif n < 3 or score < 75.0:
        status = "Improving"
    else:
        status = "Proficient"

    decision = adapt_difficulty(topic_attempts_newest_first, current_difficulty=current_difficulty)
    streak = _compute_streak(topic_attempts_newest_first)

    return MasteryResult(
        topic=topic,
        mastery_score=score,
        status=status,
        attempts_count=n,
        correct_count=correct_count,
        recent_streak=streak,
        recommended_difficulty=decision.next_difficulty,
        difficulty_reason=decision.reason,
        breakdown={
            "weighted_accuracy_pct": round(weighted_acc, 1),
            "recent_accuracy_pct": round(recent_acc, 1),
            "evidence_confidence": round(evidence_factor, 2),
            "mistake_penalty": round(mistake_penalty, 1),
            "hint_penalty": round(hint_penalty, 1),
        },
    )


def refresh_student_topic_mastery(
    student_id: str,
    topic: str,
    *,
    current_difficulty: str | None = None,
    db_path: Path | None = None,
) -> MasteryResult:
    """Recompute mastery & adaptive difficulty for `topic` and persist into SQLite."""
    attempts = get_student_attempts(student_id, topic=topic, db_path=db_path)
    diff_start = current_difficulty or (attempts[0]["difficulty"] if attempts else "Easy")
    res = compute_topic_mastery(topic, attempts, current_difficulty=diff_start)
    upsert_topic_mastery(
        student_id,
        topic,
        mastery_score=res.mastery_score,
        status=res.status,
        current_difficulty=res.recommended_difficulty,
        attempts_count=res.attempts_count,
        correct_count=res.correct_count,
        recent_streak=res.recent_streak,
        db_path=db_path,
    )
    return res
