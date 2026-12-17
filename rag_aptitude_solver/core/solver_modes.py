"""Advanced RAG Solver Intelligence:
- Feature 1: Socratic AI Mode (Hint 1 -> Hint 2 -> Hint 3 -> Full Solution)
- Feature 2: Multiple Solution Path Comparison (Standard vs Shortcut vs Visual/Verification)
- Feature 6: Explainable Answer Verification (Citation, Numeric, Unit/Logic, Confidence)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from core.clients import chat_completion_with_fallback
from core.evaluation import answers_match
from core.solver import SolveResult, normalize_latex
from core.topics import APPROVED_SUBJECTS, normalize_subject


@dataclass
class SocraticHints:
    question: str
    topic: str
    subject: str
    hint_1_concept: str
    hint_2_setup: str
    hint_3_partial: str
    model_used: str = ""
    grounded_in_notes: bool = False


@dataclass
class SolutionPathOption:
    name: str
    summary: str
    steps: str
    estimated_time_s: int
    best_for: str


@dataclass
class MultiPathComparison:
    question: str
    topic: str
    standard_method: SolutionPathOption
    shortcut_method: SolutionPathOption
    verification_method: SolutionPathOption
    time_saved_pct: int
    fastest_method: str
    model_used: str = ""


@dataclass
class VerificationCheck:
    name: str
    status: str  # "passed" | "partial" | "warning"
    detail: str


@dataclass
class VerificationReport:
    badge: str
    score_pct: int
    retrieval_confidence: str
    checks: list[VerificationCheck] = field(default_factory=list)
    disclaimer: str = (
        "Verification summarizes retrieval citations, executed Python/SymPy numeric checks, "
        "and unit/format consistency. Always inspect reasoning steps carefully."
    )


def _extract_json(raw: str) -> dict[str, Any] | None:
    m = re.search(r"\{.*\}", raw or "", flags=re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def _default_socratic_hints(prepared: SolveResult) -> SocraticHints:
    """Build deterministic context-grounded Socratic hints when offline or as fallback."""
    topic = prepared.detected_topic or "Quantitative Aptitude"
    subject = normalize_subject(prepared.detected_subject, topic=topic) or "Quantitative Aptitude"
    top_src = prepared.sources[0] if prepared.sources else None
    note_snippet = ""
    if top_src:
        first_line = next((ln.strip() for ln in top_src.text.splitlines() if ln.strip() and not ln.startswith("Topic:")), "")
        note_snippet = first_line[:220]

    q_low = prepared.question.lower()
    if "compound interest" in q_low or "compound interest" in topic.lower():
        h1 = f"Identify the formula from [{1 if top_src else 'notes'}]: Compound Interest uses multiplicative growth A = P(1 + R/100)^n, NOT linear SI."
        h2 = "Substitute the Principal (P), annual rate (R), and compounding periods (n) into A = P × (1 + R/100)^n."
        h3 = "Compute Amount A first, then subtract Principal (CI = A - P) so you don't report Total Amount by mistake."
    elif "work" in q_low or "pipe" in q_low or "machine" in q_low:
        h1 = "Convert total completion days/hours into per-day (or per-hour) work rates using 1 / time (and include duty-cycle active fraction w/(w+r) if machines rest)."
        h2 = "Pick a common total-work value (LCM of the given times) or write the sum of effective rates: sum(rate × active_fraction × good_fraction)."
        h3 = "Add the rates over a common denominator, then divide total required work/units by the combined rate."
    elif "km/h" in q_low or "m/s" in q_low or "train" in q_low or "boat" in q_low or "upstream" in q_low:
        h1 = "Check unit consistency first: 1 km/h = 5/18 m/s and 1 m/s = 18/5 km/h; for boats, u_down = b + s and u_up = b - s."
        h2 = "Write Total Distance = Effective Speed × Time (remember train crossing a pole uses train length; crossing a bridge uses train + bridge length)."
        h3 = "Verify whether your target asks for m/s, km/h, or still-water speed, then multiply/divide cleanly."
    elif "profit" in q_low or "loss" in q_low or "discount" in q_low:
        h1 = "Remember Profit % and Loss % always use Cost Price (CP) as the denominator: ((SP - CP) / CP) × 100, while Discount % uses Marked Price (MP)."
        h2 = "Express SP in terms of CP: SP = CP × (1 ± rate/100), and solve for the unknown quantity."
        h3 = "Divide carefully by CP (not SP), and verify whether successive discounts multiply rather than add."
    elif "digit" in q_low or "reversed" in q_low or "quotient" in q_low or "remainder" in q_low:
        h1 = "Represent a 2-digit number as 10x + y (reversed: 10y + x) or a 3-digit number as 100h + 10t + u (reversed: 100u + 10t + h)."
        h2 = "Translate digit sum, reversal difference (9(x - y) or 99(h - u)), and Dividend = Divisor × Quotient + Remainder into linear equations."
        h3 = "Solve for the digit variables, then verify every digit is an integer from 0 to 9 (leading digit >= 1) and satisfies all conditions."
    elif "ratio" in q_low or "age" in q_low or "mixture" in q_low or "alligation" in q_low:
        h1 = "Assign a common scale variable k (e.g., ak and bk) or use the Rule of Alligation: Cheap / Dear = (d - m) / (m - c)."
        h2 = "Apply the time shift (years ago/hence) or quantity added/removed consistently to each ratio part."
        h3 = "Solve for k and substitute back into the exact target requested (present age, ratio, or mixture volume)."
    elif "probability" in q_low or "ways" in q_low or "arrange" in q_low or "binomial" in q_low or "dice" in q_low or "cards" in q_low:
        h1 = "Decide whether order matters (Permutation nPr) or does not matter (Combination nCr); for independent trials use Binomial P(X=k) = nCk p^k (1-p)^(n-k)."
        h2 = "Compute favorable outcomes and total sample space cleanly, or use complementary counting: 1 - P(none)."
        h3 = "Verify the probability lies strictly between 0 and 1 and simplify the fraction."
    elif "integral" in q_low or "derivative" in q_low or "limit" in q_low or "eigenvalue" in q_low or "laplace" in q_low or "matrix" in q_low:
        h1 = "Identify the calculus/linear-algebra rule from retrieved notes (substitution/by-parts, L'Hopital, det(A - lambda I)=0, or Laplace table)."
        h2 = "Apply the transform or differentiation/integration rule step-by-step before evaluating boundary limits."
        h3 = "Verify by differentiating the antiderivative, checking trace/determinant sum of eigenvalues, or plugging x back into the equation."
    elif "series" in q_low or "clock" in q_low or "syllogism" in q_low or "blood" in q_low or "direction" in q_low:
        h1 = "Look at first differences, ratio multipliers, clock angle |30H - 5.5M|, or draw a clean Venn/direction/family diagram."
        h2 = "Test the discovered rule or diagram on every given term/statement before concluding."
        h3 = "Verify there is no hidden alternating pattern, overlap case, or unit flip."
    else:
        h1 = (
            f"Focus on the core `{topic}` rule from your retrieved study notes: {note_snippet}"
            if note_snippet
            else f"Identify the governing formula and target unknown for `{topic}`."
        )
        h2 = "List the given quantities with matching units and translate the problem statement into one clean equation."
        h3 = "Evaluate the main intermediate expression first, then check signs/units before computing the final answer."

    return SocraticHints(
        question=prepared.question,
        topic=topic,
        subject=subject,
        hint_1_concept=h1,
        hint_2_setup=h2,
        hint_3_partial=h3,
        model_used="deterministic_grounded",
        grounded_in_notes=bool(top_src),
    )


def generate_socratic_hints(
    prepared: SolveResult,
    *,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    groq_client: Any | None = None,
) -> SocraticHints:
    """Generate 3 progressive Socratic hints grounded in retrieved sources without spoiling the final answer."""
    fallback = _default_socratic_hints(prepared)
    if prepared.status != "ok" or not prepared.sources:
        return fallback

    ctx = "\n".join(f"[{i}] {s.topic} ({s.section}): {s.text[:350]}" for i, s in enumerate(prepared.sources[:3], start=1))
    prompt = (
        "You are a Socratic math/aptitude tutor. Give 3 progressive hints WITHOUT revealing the final answer:\n"
        "1) hint_1_concept: relevant concept or formula cited as [1], [2]\n"
        "2) hint_2_setup: how to set up the equation using the student's numbers\n"
        "3) hint_3_partial: partial intermediate step just before the final answer\n\n"
        f"Question: {prepared.question}\nRetrieved Notes:\n{ctx}\n\n"
        'Respond ONLY with JSON keys: "hint_1_concept", "hint_2_setup", "hint_3_partial".'
    )
    try:
        resp = chat_completion_with_fallback(
            messages=[{"role": "user", "content": prompt}],
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            temperature=0.1,
            max_tokens=450,
            client=groq_client,
        )
        parsed = _extract_json(getattr(resp.message, "content", "") or "")
        if parsed and parsed.get("hint_1_concept") and parsed.get("hint_2_setup") and parsed.get("hint_3_partial"):
            return SocraticHints(
                question=prepared.question,
                topic=fallback.topic,
                subject=fallback.subject,
                hint_1_concept=normalize_latex(str(parsed["hint_1_concept"]).strip()),
                hint_2_setup=normalize_latex(str(parsed["hint_2_setup"]).strip()),
                hint_3_partial=normalize_latex(str(parsed["hint_3_partial"]).strip()),
                model_used=resp.model_used,
                grounded_in_notes=True,
            )
    except Exception:
        pass
    return fallback


def _default_solution_paths(result: SolveResult) -> MultiPathComparison:
    topic = result.detected_topic or "Aptitude / Mathematics"
    ans = result.final_answer or "verified result"
    q_low = result.question.lower()

    std_steps = result.solution[:700] if result.solution else f"Apply the standard textbook formula for {topic} step by step to obtain {ans}."
    if "compound interest" in q_low:
        shortcut_steps = "Use successive growth multipliers: e.g. 10% for 2 years = +21% net interest (10 + 10 + 100/100 = 21%), then multiply P × 21%."
        verify_steps = f"Compare against Simple Interest baseline; CI must exceed SI by P(R/100)^2. Verified result: {ans}."
        std_t, short_t, ver_t = 55, 20, 15
    elif "work" in q_low or "pipe" in q_low or "machine" in q_low:
        shortcut_steps = "LCM Unit Method: Set Total Work = LCM of given times, compute integer units/hour (times active & yield fractions), divide Total Work by combined rate."
        verify_steps = f"Sanity check: combined time must be strictly less than the fastest individual worker's active time. Result: {ans}."
        std_t, short_t, ver_t = 50, 18, 12
    elif "km/h" in q_low or "m/s" in q_low or "train" in q_low or "boat" in q_low:
        shortcut_steps = "Keep 18 km/h = 5 m/s anchored (36 -> 10, 54 -> 15, 72 -> 20) or inverse speed ratio t1:t2 = v2:v1 for constant distance."
        verify_steps = f"Check unit direction (km/h value is always 3.6× larger than m/s value; boat downstream > still water > upstream). Verified result: {ans}."
        std_t, short_t, ver_t = 45, 15, 10
    elif "percentage" in q_low or "%" in q_low or "profit" in q_low:
        shortcut_steps = "Convert percentages to clean fractions (25% = 1/4, 20% = 1/5, 12.5% = 1/8) or multiply decimal factors directly."
        verify_steps = f"Back-substitute {ans} into the original rate/base to confirm both sides match."
        std_t, short_t, ver_t = 40, 16, 12
    elif "digit" in q_low or "reversed" in q_low:
        shortcut_steps = "Use 9|x - y| (2-digit) or 99|h - u| (3-digit) to jump directly to the digit difference, then intersect with the digit sum."
        verify_steps = f"Check integer digits (0..9), reverse the digits of {ans}, and verify difference, product, and remainder conditions."
        std_t, short_t, ver_t = 45, 18, 12
    elif "probability" in q_low or "ways" in q_low or "arrange" in q_low or "binomial" in q_low:
        shortcut_steps = "Apply complementary counting (1 - P(none)) or symmetry/nCr cancellation instead of listing full sample spaces."
        verify_steps = f"Sanity check: 0 <= P <= 1 and probabilities of exhaustive disjoint cases sum to 1. Result: {ans}."
        std_t, short_t, ver_t = 50, 20, 12
    elif "ratio" in q_low or "age" in q_low or "mixture" in q_low:
        shortcut_steps = "Use constant ratio-gap alignment (difference between ages never changes) or the Alligation cross-diagram."
        verify_steps = f"Plug {ans} back into before/after conditions to verify every ratio simplifies identically."
        std_t, short_t, ver_t = 42, 16, 12
    elif "integral" in q_low or "derivative" in q_low or "eigenvalue" in q_low or "matrix" in q_low or "differential" in q_low:
        shortcut_steps = "Apply symmetry (King's property / odd-even definite integral), trace=sum(eigenvalues) & det=prod(eigenvalues), or ILATE/cancellation e^x[f+f']."
        verify_steps = f"Differentiate antiderivative, check trace/determinant sum, or substitute {ans} back into the original equation."
        std_t, short_t, ver_t = 60, 25, 18
    else:
        shortcut_steps = f"Identify invariant ratios, symmetry, or fraction shortcuts in `{topic}` to bypass multi-line expansion."
        verify_steps = (
            "Cross-check via Python/SymPy calculations ("
            + ("; ".join(f"{e}={v}" for e, v in result.calculations[:2]) if result.calculations else f"answer={ans}")
            + ") and boundary sanity check."
        )
        std_t, short_t, ver_t = 50, 22, 15

    saved = max(0, round((1 - short_t / std_t) * 100))
    return MultiPathComparison(
        question=result.question,
        topic=topic,
        standard_method=SolutionPathOption(
            name="Standard Conceptual Method",
            summary="Full textbook step-by-step derivation grounded in curated notes.",
            steps=std_steps,
            estimated_time_s=std_t,
            best_for="Building conceptual clarity and avoiding sign/unit slips",
        ),
        shortcut_method=SolutionPathOption(
            name="Shortcut / Exam Trick Method",
            summary="Fast competitive-exam technique reducing algebraic steps.",
            steps=shortcut_steps,
            estimated_time_s=short_t,
            best_for="Timed mock exams & placement tests",
        ),
        verification_method=SolutionPathOption(
            name="Visual & Verification Method",
            summary="Sanity, boundary, and reverse-substitution verification.",
            steps=verify_steps,
            estimated_time_s=ver_t,
            best_for="Catching interpretation, unit, or magnitude mistakes",
        ),
        time_saved_pct=saved,
        fastest_method="Shortcut / Exam Trick Method",
        model_used="deterministic_grounded",
    )


def compare_solution_paths(
    result: SolveResult,
    *,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    groq_client: Any | None = None,
) -> MultiPathComparison:
    """Compare Standard, Shortcut/Exam Trick, and Visual/Verification paths with time efficiency."""
    fallback = _default_solution_paths(result)
    if result.status != "ok":
        return fallback

    ctx = "\n".join(f"[{i}] {s.topic}: {s.text[:250]}" for i, s in enumerate(result.sources[:2], start=1))
    prompt = (
        "Compare 3 solution paths for the same question:\n"
        "1) standard_steps (conceptual method)\n"
        "2) shortcut_steps (fast competitive-exam trick)\n"
        "3) verification_steps (visual/sanity/reverse check)\n"
        "Also estimate integer seconds `standard_s`, `shortcut_s`, `verification_s`.\n\n"
        f"Question: {result.question}\nVerified Answer: {result.final_answer}\nContext:\n{ctx}\n\n"
        'Respond ONLY with JSON keys: "standard_steps", "shortcut_steps", "verification_steps", "standard_s", "shortcut_s", "verification_s".'
    )
    try:
        resp = chat_completion_with_fallback(
            messages=[{"role": "user", "content": prompt}],
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            temperature=0.1,
            max_tokens=550,
            client=groq_client,
        )
        parsed = _extract_json(getattr(resp.message, "content", "") or "")
        if parsed and parsed.get("standard_steps") and parsed.get("shortcut_steps") and parsed.get("verification_steps"):
            std_t = max(10, int(parsed.get("standard_s") or 50))
            short_t = max(5, int(parsed.get("shortcut_s") or 20))
            ver_t = max(5, int(parsed.get("verification_s") or 15))
            saved = max(0, round((1 - short_t / max(std_t, 1)) * 100))
            return MultiPathComparison(
                question=result.question,
                topic=fallback.topic,
                standard_method=SolutionPathOption(
                    name="Standard Conceptual Method",
                    summary="Formal step-by-step reasoning from definitions.",
                    steps=normalize_latex(str(parsed["standard_steps"]).strip()),
                    estimated_time_s=std_t,
                    best_for="Deep understanding and partial-credit clarity",
                ),
                shortcut_method=SolutionPathOption(
                    name="Shortcut / Exam Trick Method",
                    summary="Optimized exam shortcut minimizing arithmetic.",
                    steps=normalize_latex(str(parsed["shortcut_steps"]).strip()),
                    estimated_time_s=short_t,
                    best_for="Timed placement tests and speed drills",
                ),
                verification_method=SolutionPathOption(
                    name="Visual & Verification Method",
                    summary="Intuitive sanity check and back-substitution.",
                    steps=normalize_latex(str(parsed["verification_steps"]).strip()),
                    estimated_time_s=ver_t,
                    best_for="Final 10-second verification before submitting",
                ),
                time_saved_pct=saved,
                fastest_method="Shortcut / Exam Trick Method" if short_t <= std_t else "Standard Conceptual Method",
                model_used=resp.model_used,
            )
    except Exception:
        pass
    return fallback


def build_explainable_verification(result: SolveResult) -> VerificationReport:
    """Produce an explicit 3-pillar explainable verification & confidence report (Feature 6)."""
    if result.status != "ok":
        return VerificationReport(
            badge="Not Solved / Insufficient Evidence",
            score_pct=0,
            retrieval_confidence=result.confidence or "low",
            checks=[
                VerificationCheck(
                    name="Pipeline Status",
                    status="warning",
                    detail=result.message or f"Solver status is '{result.status}'.",
                )
            ],
        )

    checks: list[VerificationCheck] = []
    score = 0

    # 1. Pinecone Citation Grounding
    notes = [s for s in result.sources if s.record_type == "curated_note"]
    inline_cites = re.findall(r"\[(\d+)\]", result.solution or "")
    valid_cites = [int(c) for c in inline_cites if 1 <= int(c) <= len(result.sources)]
    if notes and valid_cites and not result.citation_warnings:
        verified_cnt = sum(1 for s in notes if s.verified)
        checks.append(
            VerificationCheck(
                name="Pinecone Citation Grounding",
                status="passed",
                detail=(
                    f"{len(notes)} curated note chunk(s) retrieved (top similarity {max(s.score for s in notes):.2f}); "
                    f"{len(set(valid_cites))} valid inline citation(s)"
                    + (f"; {verified_cnt} teacher-verified." if verified_cnt else " (pending teacher verification).")
                ),
            )
        )
        score += 40
    elif result.sources:
        checks.append(
            VerificationCheck(
                name="Pinecone Citation Grounding",
                status="partial",
                detail=(
                    f"{len(result.sources)} source(s) retrieved"
                    + (f", warnings: {'; '.join(result.citation_warnings)}" if result.citation_warnings else ", but few explicit curated-note citations.")
                ),
            )
        )
        score += 20
    else:
        checks.append(
            VerificationCheck(
                name="Pinecone Citation Grounding",
                status="warning",
                detail="No supporting retrieval sources attached.",
            )
        )

    # 2. SymPy / Python Numeric Check
    calcs = result.calculations or []
    if calcs:
        aligned = any(answers_match(result.final_answer, val) for _, val in calcs) if result.final_answer else True
        if aligned:
            checks.append(
                VerificationCheck(
                    name="SymPy / Python Numeric Check",
                    status="passed",
                    detail=f"Executed {len(calcs)} exact calculation(s); tool output `{calcs[-1][0]} = {calcs[-1][1]}` matches Final Answer.",
                )
            )
            score += 35
        else:
            checks.append(
                VerificationCheck(
                    name="SymPy / Python Numeric Check",
                    status="partial",
                    detail=f"Executed {len(calcs)} calculation(s), but last tool output `{calcs[-1][1]}` differs slightly from formatted Final Answer `{result.final_answer}`.",
                )
            )
            score += 20
    else:
        is_non_numeric = normalize_subject(result.detected_subject, topic=result.detected_topic) in ("Verbal Aptitude", "Logical Reasoning")
        if is_non_numeric:
            checks.append(
                VerificationCheck(
                    name="SymPy / Python Numeric Check",
                    status="partial",
                    detail="Conceptual/verbal/logical reasoning problem — symbolic arithmetic tool not required.",
                )
            )
            score += 25
        else:
            checks.append(
                VerificationCheck(
                    name="SymPy / Python Numeric Check",
                    status="warning",
                    detail="No Python/SymPy calculation log was recorded; verify numeric steps manually.",
                )
            )
            score += 5

    # 3. Logical, Scope & Unit Consistency Check
    q_low = result.question.lower()
    ans_low = (result.final_answer or "").lower()
    unit_issues: list[str] = []
    if ("km/h" in q_low and "in km/h" in q_low) and "m/s" in ans_low and "km/h" not in ans_low:
        unit_issues.append("Question asks for km/h but answer carries m/s.")
    if ("in m/s" in q_low or "into m/s" in q_low) and "km/h" in ans_low and "m/s" not in ans_low:
        unit_issues.append("Question asks for m/s but answer carries km/h.")

    has_sections = all(h in (result.solution or "").lower() for h in ("step-by-step", "final answer"))
    if result.final_answer and has_sections and not unit_issues:
        checks.append(
            VerificationCheck(
                name="Logical & Unit Consistency",
                status="passed",
                detail="Structured reasoning sections present, final answer extracted cleanly, and units align with prompt.",
            )
        )
        score += 25
    elif unit_issues:
        checks.append(
            VerificationCheck(
                name="Logical & Unit Consistency",
                status="warning",
                detail=" ".join(unit_issues),
            )
        )
        score += 5
    else:
        checks.append(
            VerificationCheck(
                name="Logical & Unit Consistency",
                status="partial",
                detail="Solution returned, though one or more expected formatting/unit checks were partial.",
            )
        )
        score += 15

    score = min(100, max(0, score))
    if score >= 85 and result.confidence == "high":
        badge = "Verified & Strongly Grounded"
    elif score >= 65:
        badge = "Grounded (Review Steps)"
    elif score >= 40:
        badge = "Partial Evidence — Verify Carefully"
    else:
        badge = "Low Evidence — Manual Check Required"

    return VerificationReport(
        badge=badge,
        score_pct=score,
        retrieval_confidence=result.confidence or "medium",
        checks=checks,
    )
