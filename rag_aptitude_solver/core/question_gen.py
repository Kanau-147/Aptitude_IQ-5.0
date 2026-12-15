"""AI-Generated Practice Question Engine with Math Verification and Quarantine.

CRITICAL DESIGN RULES:
1. Generated questions are NEVER inserted automatically into the trusted Pinecone KB.
2. Every generated question is checked for structural completeness and, whenever a
   numeric/algebraic verification expression is applicable, verified via `core.calculator`.
3. Questions whose math check fails or contradicts the claimed answer are rejected.
4. Validated questions are stored in SQLite `generated_questions` with
   `approved_by_teacher = False` until explicitly approved by a Teacher/Admin.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.calculator import calculate, symbolic_math
from core.clients import PermanentAPIError, TransientAPIError, chat_completion_with_fallback
from core.evaluation import answers_match
from core.retrieval import retrieve
from core.security import safe_user_error
from core.student_db import save_generated_question
from core.topics import check_subject_scope, normalize_subject


@dataclass
class GeneratedQuestionResult:
    ok: bool
    status: str  # "quarantined" | "rejected" | "error"
    question_id: str = ""
    subject: str = ""
    topic: str = ""
    subtopic: str = ""
    difficulty: str = "Medium"
    question_text: str = ""
    correct_answer: str = ""
    math_verification_expr: str = ""
    step_by_step_solution: str = ""
    explanation: str = ""
    expected_method: str = ""
    validation_status: str = ""
    validation_notes: str = ""
    approved_by_teacher: bool = False
    model_used: str = ""
    provider_used: str = ""
    message: str = ""


def _extract_json_block(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        raise ValueError("Model output did not contain a valid JSON object.")
    return json.loads(m.group(0))


def validate_generated_payload(payload: dict[str, Any]) -> tuple[bool, str, str]:
    """Validate structure and mathematically verify generated question payload.

    Returns (is_valid, validation_status, validation_notes).
    """
    q_text = str(payload.get("question_text") or payload.get("question") or "").strip()
    ans = str(payload.get("correct_answer") or payload.get("answer") or "").strip()
    steps = str(payload.get("step_by_step_solution") or payload.get("step_by_step") or "").strip()
    expr = str(payload.get("math_verification_expr") or "").strip()
    sym_op = str(payload.get("symbolic_operation") or "").strip().lower()

    if len(q_text) < 15:
        return False, "rejected", "Generated question text is missing or too short."
    if not ans:
        return False, "rejected", "Generated question is missing a final answer."
    if len(steps) < 15:
        return False, "rejected", "Generated question is missing a step-by-step solution."

    if expr:
        if sym_op in ("solve", "simplify", "expand", "factor", "diff", "integrate", "limit"):
            calc_res = symbolic_math(sym_op, expr)
            if not calc_res.ok:
                return False, "rejected", f"Symbolic math verification failed: {calc_res.error}"
            if not answers_match(ans, calc_res.result):
                return (
                    False,
                    "rejected",
                    f"Answer mismatch: claimed '{ans}' vs SymPy '{calc_res.result}'.",
                )
            return True, "verified_by_math_engine", f"Verified via SymPy ({calc_res.expression} = {calc_res.result})."

        calc_res = calculate(expr)
        if not calc_res.ok:
            return False, "rejected", f"Calculator verification expression failed: {calc_res.error}"
        if not answers_match(ans, calc_res.result):
            return (
                False,
                "rejected",
                f"Answer mismatch: claimed '{ans}' vs Python calculator '{calc_res.result}'.",
            )
        return True, "verified_by_math_engine", f"Verified via Python AST calculator ({expr} = {calc_res.result})."

    # Non-numeric / conceptual / verbal question without an arithmetic check expression
    return (
        True,
        "needs_teacher_review",
        "No arithmetic check expression provided; structurally valid and quarantined pending teacher review.",
    )


def generate_practice_question(
    *,
    topic: str,
    difficulty: str = "Medium",
    subtopic: str = "",
    subject: str = "",
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    context_chunks: list[Any] | None = None,
    index: Any | None = None,
    groq_client: Any | None = None,
    db_path: Path | None = None,
) -> GeneratedQuestionResult:
    """Generate a single grounded practice question, verify its math, and quarantine in SQLite."""
    scope_res = check_subject_scope(
        f"{topic} {subtopic}",
        explicit_subject=subject,
        explicit_topic=topic,
    )
    if not scope_res.allowed:
        return GeneratedQuestionResult(
            ok=False,
            status="rejected",
            topic=topic,
            difficulty=difficulty or "Medium",
            validation_status="out_of_scope",
            validation_notes=scope_res.reason,
            message=scope_res.reason,
        )
    resolved_subject = normalize_subject(subject, topic=topic) or scope_res.subject

    diff = difficulty.strip().title() if difficulty else "Medium"
    if diff not in ("Easy", "Medium", "Hard"):
        diff = "Medium"

    try:
        if context_chunks is None:
            ret = retrieve(f"{topic} {subtopic} formula example", top_k=4, index=index)
            chunks = ret.chunks
        else:
            chunks = list(context_chunks)
    except Exception as exc:
        return GeneratedQuestionResult(
            ok=False,
            status="error",
            topic=topic,
            difficulty=diff,
            message=safe_user_error(exc, "Failed to retrieve reference notes for question generation"),
        )

    context_text = "\n\n".join(
        f"[{i}] {getattr(c, 'topic', topic)} ({getattr(c, 'section', '')}): {getattr(c, 'text', '')[:500]}"
        for i, c in enumerate(chunks[:4], start=1)
    ) or f"Topic: {topic}. Generate a standard aptitude practice problem."

    prompt = (
        "Create ONE original, unambiguous practice aptitude/math question strictly appropriate for the requested topic and difficulty.\n"
        f"Topic: {topic}\n"
        f"Subtopic: {subtopic or 'Core Practice'}\n"
        f"Difficulty: {diff}\n\n"
        f"Reference Notes:\n{context_text}\n\n"
        "Respond ONLY with valid JSON containing these keys:\n"
        "- question_text (clear problem statement)\n"
        "- subtopic (short subtopic label)\n"
        "- correct_answer (concise final answer value)\n"
        "- math_verification_expr (pure Python arithmetic expression such as '8000 * (1 + 10/100)**2 - 8000', or '' if purely verbal/logic)\n"
        "- step_by_step_solution (clear numbered steps)\n"
        "- explanation (brief concept takeaway)\n"
        "- expected_method (short formula/approach description)\n"
    )

    try:
        resp = chat_completion_with_fallback(
            messages=[
                {
                    "role": "system",
                    "content": "You design accurate academic aptitude problems and always output valid JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            temperature=0.35,
            max_tokens=700,
            client=groq_client,
        )
        raw_content = getattr(resp.message, "content", "") or ""
        payload = _extract_json_block(raw_content)
    except (PermanentAPIError, TransientAPIError) as exc:
        return GeneratedQuestionResult(
            ok=False,
            status="error",
            topic=topic,
            difficulty=diff,
            message=safe_user_error(exc, "Question generation LLM call failed"),
        )
    except Exception as exc:
        return GeneratedQuestionResult(
            ok=False,
            status="rejected",
            topic=topic,
            difficulty=diff,
            message=safe_user_error(exc, "Invalid generated question payload"),
        )

    is_valid, val_status, val_notes = validate_generated_payload(payload)
    q_text = str(payload.get("question_text") or payload.get("question") or "").strip()
    ans = str(payload.get("correct_answer") or payload.get("answer") or "").strip()
    steps = str(payload.get("step_by_step_solution") or payload.get("step_by_step") or "").strip()
    expr = str(payload.get("math_verification_expr") or "").strip()
    expl = str(payload.get("explanation") or "").strip()
    method = str(payload.get("expected_method") or "").strip()
    sub = str(payload.get("subtopic") or subtopic or "Generated Practice").strip()

    if not is_valid:
        return GeneratedQuestionResult(
            ok=False,
            status="rejected",
            subject=resolved_subject,
            topic=topic,
            subtopic=sub,
            difficulty=diff,
            question_text=q_text,
            correct_answer=ans,
            math_verification_expr=expr,
            step_by_step_solution=steps,
            explanation=expl,
            expected_method=method,
            validation_status=val_status,
            validation_notes=val_notes,
            approved_by_teacher=False,
            model_used=resp.model_used,
            provider_used=resp.provider_used,
            message=f"Question rejected during validation: {val_notes}",
        )

    qid = save_generated_question(
        topic=topic,
        subtopic=sub,
        difficulty=diff,
        question_text=q_text,
        correct_answer=ans,
        math_verification_expr=expr,
        step_by_step_solution=steps,
        explanation=expl,
        expected_method=method,
        validation_status=val_status,
        validation_notes=val_notes,
        approved_by_teacher=False,
        subject=resolved_subject,
        db_path=db_path,
    )
    return GeneratedQuestionResult(
        ok=True,
        status="quarantined",
        question_id=qid,
        subject=resolved_subject,
        topic=topic,
        subtopic=sub,
        difficulty=diff,
        question_text=q_text,
        correct_answer=ans,
        math_verification_expr=expr,
        step_by_step_solution=steps,
        explanation=expl,
        expected_method=method,
        validation_status=val_status,
        validation_notes=val_notes,
        approved_by_teacher=False,
        model_used=resp.model_used,
        provider_used=resp.provider_used,
        message="Question validated and placed in teacher review quarantine (`approved_by_teacher=False`).",
    )
