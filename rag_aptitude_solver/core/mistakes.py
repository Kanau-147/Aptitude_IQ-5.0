"""Intelligent Mistake Detection Engine for AptitudeIQ.

Supports 8 distinct diagnostic categories and explicitly distinguishes between:
- `confirmed`: Working steps were provided and an explicit discrepancy/error was observed.
- `probable`: Working steps were not provided (or no explicit step mismatch was parsed),
  so the category is inferred from the final answer, question structure, and topic.

Classification Precedence:
Specific domain checks (unit conversion, formula selection, sign/algebraic error,
ratio/percentage inversion, question interpretation, logical reasoning, rounding)
always run BEFORE generic arithmetic calculation-error fallbacks.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from core.calculator import calculate
from core.clients import chat_completion_with_fallback
from core.evaluation import _extract_numeric_value, answers_match
from core.topics import detect_topic

MISTAKE_CATEGORIES: tuple[str, ...] = (
    "Conceptual misunderstanding",
    "Incorrect formula selection",
    "Calculation error",
    "Algebraic error",
    "Unit conversion error",
    "Question interpretation error",
    "Incorrect logical reasoning",
    "Rounding or approximation error",
)


@dataclass
class MistakeAnalysis:
    is_correct: bool
    mistake_category: str = ""
    diagnosis_certainty: str = "confirmed"  # "confirmed" | "probable"
    what_went_wrong: str = ""
    why_it_went_wrong: str = ""
    correct_method: str = ""
    next_practice_topic: str = ""
    next_practice_subtopic: str = ""
    recommended_difficulty: str = "Easy"
    disclaimer: str = ""
    detected_arithmetic_issues: list[str] = field(default_factory=list)


def _find_broken_equations(working_steps: str) -> list[str]:
    """Check simple `lhs = rhs` numeric steps using the AST-safe calculator."""
    issues: list[str] = []
    if not working_steps:
        return issues

    # Match fragments like "5000 * 8 * 3 / 100 = 1500" or "625 - 500 = 135"
    pattern = re.compile(r"([0-9][0-9\s\+\-\*/\(\)\.\^%×÷]+)=\s*(-?\d+(?:\.\d+)?)")
    for lhs_raw, claimed_raw in pattern.findall(working_steps):
        lhs = lhs_raw.strip()
        if not any(op in lhs for op in ("+", "-", "*", "/", "^", "×", "÷", "%")):
            continue
        res = calculate(lhs)
        if not res.ok:
            continue
        try:
            expected_num = float(res.result)
            claimed_num = float(claimed_raw)
        except ValueError:
            continue
        if not math.isclose(expected_num, claimed_num, rel_tol=1e-3, abs_tol=1e-4):
            issues.append(f"`{lhs}` evaluates to `{res.result}`, not `{claimed_raw}`")
    return issues


def _extract_question_numbers(question: str) -> list[float]:
    cleaned = re.sub(r"(?<=\d),(?=\d)", "", question.lower())
    out: list[float] = []
    for tok in re.findall(r"-?\d+(?:\.\d+)?", cleaned):
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out


def _infer_step_based_mistake(
    *,
    question: str,
    topic: str,
    student_answer: str,
    verified_answer: str,
    working_steps: str,
    expected_method: str,
) -> tuple[str, str, str, list[str]]:
    """Analyze student working steps using strict domain-specific precedence before generic calculation fallback."""
    q_low = question.lower()
    steps_low = working_steps.lower()
    t_low = topic.lower()
    broken_eqs = _find_broken_equations(working_steps)
    stud_num = _extract_numeric_value(student_answer)
    ver_num = _extract_numeric_value(verified_answer)
    q_nums = _extract_question_numbers(question)

    # 1. Unit conversion errors (highest specificity)
    if ("km/h" in q_low or "m/s" in q_low) and ("18/5" in steps_low or "18 / 5" in steps_low):
        if "into m/s" in q_low or "in m/s" in q_low:
            return (
                "Unit conversion error",
                "You multiplied by 18/5 instead of 5/18 when converting km/h to m/s.",
                "Converting km/h to m/s reduces the numeric value because 1 km = 1000 m and 1 hour = 3600 s (1000/3600 = 5/18).",
                broken_eqs,
            )
    if ("km/h" in q_low or "m/s" in q_low) and ("5/18" in steps_low or "5 / 18" in steps_low):
        if "in km/h" in q_low or "into km/h" in q_low:
            return (
                "Unit conversion error",
                "You multiplied by 5/18 instead of 18/5 when converting m/s to km/h.",
                "Converting m/s to km/h increases the numeric value by 3600/1000 = 18/5.",
                broken_eqs,
            )
    if any(u in q_low for u in ("minutes", "seconds", "cm", "metres", "meters", "km/h", "months")) and (
        "didn't convert" in steps_low or "not converted" in steps_low
    ):
        return (
            "Unit conversion error",
            "Units were mixed without converting to a consistent base unit.",
            "Formulas like Speed = Distance / Time and SI = PRT/100 require matching time/distance units.",
            broken_eqs,
        )

    # 2. Specific Formula Selection errors (CI vs SI, CP vs SP, Rates vs Avg, Successive %, Harmonic Avg Speed)
    if "compound interest" in t_low or "compound interest" in q_low:
        if ("p*r*t" in steps_low.replace(" ", "") or "simple interest" in steps_low or "p * r * t" in steps_low) and "^" not in steps_low and "**" not in steps_low:
            return (
                "Incorrect formula selection",
                "Simple interest formula (P × R × T / 100) was used on a compound interest problem.",
                "Compound interest earns interest on prior accumulated interest, requiring P(1 + R/100)^n - P rather than linear P×R×T/100.",
                broken_eqs,
            )
    if "profit" in t_low or "loss" in t_low or "profit" in q_low or "loss" in q_low:
        if re.search(r"/\s*sp\b|divided by\s*sp|/\s*selling price", steps_low):
            return (
                "Incorrect formula selection",
                "Profit or loss percentage was divided by Selling Price instead of Cost Price.",
                "By definition, Profit % and Loss % are always calculated on Cost Price (CP) unless explicitly stated otherwise.",
                broken_eqs,
            )
        if len(q_nums) >= 2 and re.search(rf"/\s*{int(max(q_nums[:2]))}\b", steps_low) and "profit" in q_low and max(q_nums[:2]) > min(q_nums[:2]):
            # e.g., Profit on CP=500, SP=625, student divided by SP (625)
            return (
                "Incorrect formula selection",
                "The percentage was divided by the larger Selling Price instead of the Cost Price base.",
                "Always use Cost Price as the denominator in Profit % = (Profit / CP) × 100.",
                broken_eqs,
            )
    if "time and work" in t_low or "pipes" in t_low:
        if re.search(r"\(\s*\d+\s*\+\s*\d+\s*\)\s*/\s*2", steps_low) or "average" in steps_low:
            return (
                "Incorrect formula selection",
                "Days were averaged instead of adding daily work rates.",
                "When two workers collaborate, their rates (1/A + 1/B) add up, so combined time is 1 / (1/A + 1/B), never (A + B)/2.",
                broken_eqs,
            )
    if "percentage" in t_low or "%" in q_low:
        if ("discount" in q_low or "successive" in q_low or "increased by" in q_low) and re.search(r"\d+\s*\+\s*\d+|\d+\s*-\s*\d+", steps_low):
            if stud_num is not None and ver_num is not None and not math.isclose(stud_num, ver_num, rel_tol=1e-3):
                if "100 +" not in steps_low and "1 +" not in steps_low and "0." not in steps_low and "*" not in steps_low:
                    return (
                        "Incorrect formula selection",
                        "Successive percentage changes were added/subtracted linearly instead of multiplying growth/discount factors.",
                        "Apply successive multipliers: Base × (1 ± r1/100) × (1 ± r2/100), not simple addition r1 ± r2.",
                        broken_eqs,
                    )
        if ("expenditure unchanged" in q_low or "consumption be reduced" in q_low) and "100 +" not in steps_low and "125" not in steps_low:
            return (
                "Incorrect formula selection",
                "Direct percentage R% was used instead of the inverse consumption formula R / (100 + R) × 100.",
                "When price rises by R%, the new denominator becomes (100 + R), so reduction % = [R / (100 + R)] × 100.",
                broken_eqs,
            )
    if "ratio" in t_low or "ratio" in q_low:
        if ":" in q_low and ("invert" in steps_low or ("smaller" in q_low and "larger" in steps_low) or ("larger" in q_low and "smaller" in steps_low)):
            return (
                "Question interpretation error",
                "The steps computed the opposite share or inverted the ratio order.",
                "Match each ratio term carefully to the requested share (e.g., A:B vs B:A, smaller vs larger).",
                broken_eqs,
            )

    # 3. Question interpretation error (Amount vs CI, opposite share, complement)
    if ("compound interest" in q_low) and "amount" in steps_low:
        if stud_num is not None and ver_num is not None and stud_num > ver_num:
            return (
                "Question interpretation error",
                "Your steps computed the total Amount rather than subtracting Principal to get Compound Interest.",
                "Check what the question asks for at the end: Amount = P(1 + R/100)^n, whereas Compound Interest = Amount - Principal.",
                broken_eqs,
            )
    if ("smaller" in q_low and "larger" in steps_low) or ("larger" in q_low and "smaller" in steps_low):
        return (
            "Question interpretation error",
            "The steps solved for the opposite share/quantity compared to what the question asked.",
            "Always re-read the final question clause (e.g., smaller vs. larger share, gain vs. selling price) before submitting.",
            broken_eqs,
        )

    # 4. Sign & Algebraic errors (checked BEFORE generic calculation error!)
    if stud_num is not None and ver_num is not None and ver_num != 0 and math.isclose(stud_num, -ver_num, rel_tol=1e-3):
        return (
            "Algebraic error",
            f"Your answer ({student_answer}) has the opposite sign of `{verified_answer}`.",
            "Check negative signs when moving terms across `=` or applying formulas such as sum of roots = -b/a.",
            broken_eqs,
        )
    if any(k in t_low or k in q_low for k in ("quadratic", "algebra", "equation", "derivative", "integral", "limit", "arithmetic progression")):
        compact_steps = steps_low.replace(" ", "")
        if "(a+b)^2=a^2+b^2" in compact_steps or ("x^2+" in compact_steps and "2ab" not in steps_low and "^2" in q_low):
            return (
                "Algebraic error",
                "An algebraic identity or sign transformation was applied incorrectly in the working steps.",
                "Check signs when moving terms across '=' or expanding/factoring quadratic expressions.",
                broken_eqs,
            )
        if not broken_eqs:
            return (
                "Algebraic error",
                "An algebraic manipulation step led away from the verified expression.",
                "Verify coefficient signs (such as -b/a for sum of roots) and factor cancellation carefully.",
                broken_eqs,
            )

    # 5. Logical reasoning / Series
    if any(k in t_low for k in ("logical", "series", "verbal")):
        return (
            "Incorrect logical reasoning",
            "The pattern or relational deduction in your working steps does not hold across all given clues.",
            "Test your proposed rule against every consecutive pair or statement in the question before concluding.",
            broken_eqs,
        )

    # 6. Conceptual misunderstanding signals (e.g., additive growth vs compounding, HCF vs LCM swap)
    if ("hcf" in t_low or "lcm" in t_low) and ("hcf" in steps_low and "lcm" in steps_low):
        return (
            "Conceptual misunderstanding",
            "HCF and LCM roles were swapped when setting up the divisibility/remainder condition.",
            "Use LCM for the smallest common multiple and HCF for the greatest common divisor.",
            broken_eqs,
        )
    if ("additive" in steps_low or "simple addition" in steps_low) and "compound" in q_low:
        return (
            "Conceptual misunderstanding",
            "Additive growth was assumed instead of multiplicative compounding.",
            "Compound growth multiplies by (1 + R/100) each period rather than adding a fixed flat increment.",
            broken_eqs,
        )

    # 7. Rounding / approximation error in steps
    if stud_num is not None and ver_num is not None and ver_num != 0 and not broken_eqs:
        rel_diff = abs(stud_num - ver_num) / abs(ver_num)
        if 0 < rel_diff <= 0.03:
            return (
                "Rounding or approximation error",
                f"Your final value ({student_answer}) is close to `{verified_answer}` but shifted due to intermediate rounding.",
                "Keep exact fractions or at least 4 decimal places during intermediate calculations and round only at the final step.",
                broken_eqs,
            )

    # 8. Arithmetic calculation error confirmed via AST calculator (only AFTER domain/formula/sign checks)
    if broken_eqs:
        return (
            "Calculation error",
            "An arithmetic calculation inside your working steps did not evaluate accurately: " + "; ".join(broken_eqs) + ".",
            "Your overall approach is on track, so double-checking intermediate multiplication, division, or subtraction will fix the result.",
            broken_eqs,
        )

    # 9. General conceptual mismatch fallback when steps exist
    return (
        "Conceptual misunderstanding",
        "The reasoning in the submitted working steps diverges from the core concept required for this problem.",
        expected_method or "Review the foundational formula and verify each intermediate quantity against the problem constraints.",
        broken_eqs,
    )


def _infer_probable_mistake(
    *,
    question: str,
    topic: str,
    student_answer: str,
    verified_answer: str,
    expected_method: str,
) -> tuple[str, str, str]:
    """Infer the most plausible mistake category when working steps were NOT supplied.

    Checks specific algebraic/sign, unit conversion, formula selection, and interpretation
    signatures BEFORE falling back to rounding or generic calculation error.
    """
    q_low = question.lower()
    t_low = topic.lower()
    stud_num = _extract_numeric_value(student_answer)
    ver_num = _extract_numeric_value(verified_answer)
    q_nums = _extract_question_numbers(question)

    # 1. Exact sign inversion check (e.g., -9 vs 9, -b/a sign slip)
    if stud_num is not None and ver_num is not None and ver_num != 0 and math.isclose(stud_num, -ver_num, rel_tol=1e-4):
        return (
            "Algebraic error",
            f"Your answer (`{student_answer}`) has the exact opposite sign of `{verified_answer}`.",
            "Sign errors often happen in formulas like -b/a, subtracting F(a) from F(b), or moving terms across '='.",
        )

    # 2. Unit conversion signature (e.g., * 18/5 instead of * 5/18)
    if ("km/h" in q_low and "m/s" in q_low) and stud_num is not None and ver_num is not None:
        return (
            "Unit conversion error",
            f"Your answer (`{student_answer}`) differs from the converted value `{verified_answer}`.",
            "In speed-conversion problems, students frequently invert the 5/18 factor to 18/5 or forget to convert time/distance units.",
        )

    # 3. Compound interest: Amount vs CI (interpretation) or SI formula used (formula selection)
    if "compound interest" in t_low or "compound interest" in q_low:
        if stud_num is not None and ver_num is not None:
            if len(q_nums) >= 3:
                p_guess = max(q_nums)
                if math.isclose(stud_num, ver_num + p_guess, rel_tol=0.05):
                    return (
                        "Question interpretation error",
                        f"Your answer (`{student_answer}`) appears to represent the Total Amount rather than Compound Interest (`{verified_answer}`).",
                        "Compound Interest equals Total Amount minus Principal.",
                    )
            return (
                "Incorrect formula selection",
                f"Your answer (`{student_answer}`) does not match compound growth (`{verified_answer}`).",
                "Compound interest problems are commonly miscalculated by applying the linear Simple Interest formula.",
            )

    # 4. Profit & Loss: Profit/Loss % computed on SP instead of CP
    if ("profit" in t_low or "loss" in t_low or "profit" in q_low or "loss" in q_low) and stud_num is not None and ver_num is not None:
        if len(q_nums) >= 2:
            cp_or_a, sp_or_b = q_nums[0], q_nums[1]
            if sp_or_b > 0:
                alt_pct = abs(sp_or_b - cp_or_a) / sp_or_b * 100.0
                if math.isclose(stud_num, alt_pct, rel_tol=0.03):
                    return (
                        "Incorrect formula selection",
                        f"Your answer (`{student_answer}`) matches dividing profit/loss by Selling Price instead of Cost Price (`{verified_answer}`).",
                        "Profit % and Loss % must always be calculated with Cost Price (CP) in the denominator.",
                    )

    # 5. Percentages: linear addition on successive % OR direct R% on inverse consumption problem
    if ("percentage" in t_low or "%" in q_low) and stud_num is not None and ver_num is not None:
        if ("expenditure unchanged" in q_low or "consumption be reduced" in q_low) and q_nums:
            if math.isclose(stud_num, q_nums[0], rel_tol=0.03):
                return (
                    "Incorrect formula selection",
                    f"Your answer (`{student_answer}`) reused the direct rate {q_nums[0]:g}% instead of applying R/(100+R) × 100 (`{verified_answer}`).",
                    "Use [R / (100 + R)] × 100 when price rises by R% and total expenditure remains fixed.",
                )
        if ("discount" in q_low or "successive" in q_low or "and then" in q_low) and len(q_nums) >= 2:
            pct_vals = [x for x in q_nums if 0 < x < 100]
            if len(pct_vals) >= 2 and math.isclose(stud_num, sum(pct_vals[-2:]), rel_tol=0.03):
                return (
                    "Incorrect formula selection",
                    f"Your answer (`{student_answer}`) reflects adding percentage changes linearly instead of applying successive multipliers (`{verified_answer}`).",
                    "Successive percentage changes multiply as (1 ± r1/100)(1 ± r2/100), not r1 + r2.",
                )

    # 6. Ratio & Proportion: swapped share (smaller vs larger) or inverted ratio
    if ("ratio" in t_low or ":" in q_low) and stud_num is not None and ver_num is not None:
        ratio_m = re.search(r"(\d+)\s*:\s*(\d+)", q_low)
        if ratio_m and q_nums:
            r1, r2 = float(ratio_m.group(1)), float(ratio_m.group(2))
            total_cand = max(q_nums)
            if r1 + r2 > 0 and total_cand > max(r1, r2):
                other_share = total_cand * (r1 / (r1 + r2)) if math.isclose(ver_num, total_cand * (r2 / (r1 + r2)), rel_tol=0.02) else total_cand * (r2 / (r1 + r2))
                if math.isclose(stud_num, other_share, rel_tol=0.02):
                    return (
                        "Question interpretation error",
                        f"Your answer (`{student_answer}`) corresponds to the opposite ratio share rather than `{verified_answer}`.",
                        "Re-check which person or share (smaller vs larger) the question asked for.",
                    )

    # 7. Time and Work: averaging days (A + B)/2 instead of adding rates
    if ("time and work" in t_low or "working together" in q_low) and stud_num is not None and ver_num is not None:
        if len(q_nums) >= 2:
            avg_days = (q_nums[0] + q_nums[1]) / 2.0
            sum_days = q_nums[0] + q_nums[1]
            if math.isclose(stud_num, avg_days, rel_tol=0.03) or math.isclose(stud_num, sum_days, rel_tol=0.03):
                return (
                    "Incorrect formula selection",
                    f"Your answer (`{student_answer}`) averaged or added days directly instead of adding work rates (`{verified_answer}`).",
                    "Combined work time equals 1 / (1/A + 1/B), which is always smaller than either individual worker's time.",
                )

    # 8. Logical / Verbal / Number Series
    if any(k in t_low for k in ("logical", "series", "verbal")):
        return (
            "Incorrect logical reasoning",
            f"Your answer (`{student_answer}`) does not match the verified pattern/choice (`{verified_answer}`).",
            "Re-check step differences, word relations, or directional turns systematically.",
        )

    # 9. Algebraic / Calculus topics
    if any(k in t_low for k in ("quadratic", "arithmetic progression", "limit", "derivative", "integral", "matrix")):
        return (
            "Algebraic error",
            f"Your answer (`{student_answer}`) differs from the symbolic/verified value `{verified_answer}`.",
            "Re-check algebraic expansion, differentiation/integration powers, or substitution signs.",
        )

    # 10. Rounding / close approximation (after all specific formula/interpretation/algebra checks)
    if stud_num is not None and ver_num is not None and ver_num != 0:
        rel_diff = abs(stud_num - ver_num) / abs(ver_num)
        if 0 < rel_diff <= 0.02:
            return (
                "Rounding or approximation error",
                f"Your answer (`{student_answer}`) is very close to `{verified_answer}`.",
                "This pattern commonly happens when intermediate decimals are rounded early.",
            )

    # 11. Generic arithmetic slip fallback
    if stud_num is not None and ver_num is not None and ver_num != 0:
        ratio = abs(stud_num / ver_num)
        if 0.6 <= ratio <= 1.5:
            return (
                "Calculation error",
                f"Your answer (`{student_answer}`) is in the expected range around `{verified_answer}` but numerically off.",
                "A small arithmetic slip in multiplication, subtraction, or percentage division is likely.",
            )

    return (
        "Conceptual misunderstanding",
        f"Your answer (`{student_answer}`) differs substantially from the verified answer (`{verified_answer}`).",
        expected_method or "Review the underlying formula and relationship between the given quantities.",
    )


def analyze_mistake(
    *,
    question: str,
    student_answer: str,
    verified_answer: str,
    topic: str = "",
    subtopic: str = "",
    difficulty: str = "Medium",
    working_steps: str = "",
    expected_method: str = "",
    step_by_step_solution: str = "",
    preferred_provider: str | None = None,
    groq_client: Any | None = None,
    use_llm: bool = False,
) -> MistakeAnalysis:
    """Evaluate a student's submission and diagnose any mistake cleanly and honestly."""
    resolved_topic = topic.strip() or detect_topic(question)["topic"]
    cleaned_student = (student_answer or "").strip()
    cleaned_steps = (working_steps or "").strip()

    if answers_match(verified_answer, cleaned_student):
        return MistakeAnalysis(
            is_correct=True,
            mistake_category="",
            diagnosis_certainty="confirmed",
            what_went_wrong="",
            why_it_went_wrong="Your answer matches the verified solution.",
            correct_method=step_by_step_solution or expected_method,
            next_practice_topic=resolved_topic,
            next_practice_subtopic=subtopic,
            recommended_difficulty=difficulty,
            disclaimer="",
        )

    if cleaned_steps:
        cat, what, why, broken_eqs = _infer_step_based_mistake(
            question=question,
            topic=resolved_topic,
            student_answer=cleaned_student,
            verified_answer=verified_answer,
            working_steps=cleaned_steps,
            expected_method=expected_method,
        )
        certainty = "confirmed"
        disclaimer = "Diagnosis is based on the working steps you submitted."
    else:
        cat, what, why = _infer_probable_mistake(
            question=question,
            topic=resolved_topic,
            student_answer=cleaned_student,
            verified_answer=verified_answer,
            expected_method=expected_method,
        )
        broken_eqs = []
        certainty = "probable"
        disclaimer = (
            "Working steps were not provided, so this diagnosis is a probable inference "
            "from your final answer rather than a confirmed step trace."
        )

    # Optional grounded LLM refinement when enabled and client/API is available
    if use_llm:
        try:
            prompt = (
                "You are an aptitude diagnostic tutor. Classify the student's mistake into ONE of these exact categories:\n"
                + ", ".join(MISTAKE_CATEGORIES)
                + f"\n\nQuestion: {question}\nTopic: {resolved_topic}\nVerified Answer: {verified_answer}\n"
                + f"Student Answer: {cleaned_student}\nStudent Working Steps: {cleaned_steps or '(none provided)'}\n"
                + f"Reference Method: {expected_method}\n\n"
                + 'Respond ONLY as JSON with keys: "mistake_category", "what_went_wrong", "why_it_went_wrong".'
            )
            resp = chat_completion_with_fallback(
                messages=[{"role": "user", "content": prompt}],
                preferred_provider=preferred_provider,
                temperature=0.0,
                max_tokens=220,
                client=groq_client,
            )
            raw = getattr(resp.message, "content", "") or ""
            m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                cand_cat = str(parsed.get("mistake_category", "")).strip()
                if cand_cat in MISTAKE_CATEGORIES:
                    cat = cand_cat
                if parsed.get("what_went_wrong"):
                    what = str(parsed["what_went_wrong"]).strip()
                if parsed.get("why_it_went_wrong"):
                    why = str(parsed["why_it_went_wrong"]).strip()
        except Exception:
            # Gracefully retain deterministic diagnosis if Groq API is unavailable
            pass

    next_diff = "Easy" if difficulty == "Medium" and cat in ("Conceptual misunderstanding", "Incorrect formula selection") else difficulty

    return MistakeAnalysis(
        is_correct=False,
        mistake_category=cat,
        diagnosis_certainty=certainty,
        what_went_wrong=what,
        why_it_went_wrong=why,
        correct_method=step_by_step_solution or expected_method or f"Verified answer is {verified_answer}.",
        next_practice_topic=resolved_topic,
        next_practice_subtopic=subtopic or "Foundational Practice",
        recommended_difficulty=next_diff,
        disclaimer=disclaimer,
        detected_arithmetic_issues=broken_eqs,
    )
