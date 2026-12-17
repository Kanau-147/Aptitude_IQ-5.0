"""Grounded RAG question-solving pipeline (Algorithm 2).

Flow:
1. Validate student question (empty, length, unsafe input).
2. Incorporate short follow-up context into retrieval query when needed.
3. Run hybrid retrieval (Pinecone semantic + keyword + metadata filter).
4. Check sufficiency threshold before calling the LLM.
5. Build strictly grounded prompt distinguishing curated notes vs reference-only bank items.
6. Execute Groq LLM with exact Python/SymPy calculator tool calling + model fallback.
7. Validate citations, parse structured sections, and attach sources + calculation logs.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from core.calculator import CalculationLogger, calculate, symbolic_math
from core.clients import (
    PermanentAPIError,
    RateLimitExceededError,
    TransientAPIError,
    chat_completion_with_fallback,
)
from core.config import load_settings
from core.logging_utils import get_logger
from core.retrieval import RetrievalOutput, RetrievedChunk, retrieve
from core.security import safe_user_error, validate_question
from core.topics import check_subject_scope

logger = get_logger(__name__)

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": (
                "Evaluate an exact arithmetic or numerical expression using Python. "
                "Supports +, -, *, /, //, %, **, sqrt, log, ln, log10, sin, cos, tan, factorial, nCr, nPr, gcd, lcm."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Mathematical expression to compute, e.g. '8000 * (1 + 10/100)**2 - 8000'",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "symbolic_math",
            "description": (
                "Run SymPy symbolic algebra or calculus. Supports operations: "
                "solve, simplify, expand, factor, diff, integrate, limit."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {
                        "type": "string",
                        "enum": ["solve", "simplify", "expand", "factor", "diff", "integrate", "limit"],
                    },
                    "expression": {
                        "type": "string",
                        "description": "Algebraic expression or equation, e.g. '3*x^2 + 2*x' or 'x^2 - 9*x + 20 = 0'",
                    },
                    "variable": {"type": "string", "default": "x"},
                    "lower": {"type": "string", "description": "Optional lower bound for definite integration"},
                    "upper": {"type": "string", "description": "Optional upper bound for definite integration"},
                    "point": {"type": "string", "description": "Optional limit target point, e.g. '0' or 'oo'"},
                },
                "required": ["operation", "expression"],
            },
        },
    },
]

_SYSTEM_PROMPT = """You are an academic aptitude and mathematics tutor operating inside a grounded Retrieval-Augmented Generation (RAG) system.

NON-NEGOTIABLE RULES:
1. Solve ONLY the student's question using the exact numbers and conditions given in the student's question.
2. Anchor your concepts and formulas to the numbered Retrieved Context below and cite them inline as [1], [2], etc. Combine retrieved principles seamlessly with standard algebraic manipulation (such as solving simultaneous equations, division algorithm, case elimination, ratio scaling, or factorizations) and Python/SymPy tools whenever needed to reach a complete solution.
3. Context entries labelled "QUESTION BANK (REFERENCE ONLY)" do NOT have verified answers—never copy numbers or answers from them, and never solve a reference question instead of the student's question.
4. Never copy intermediate or final numbers from solved examples; recompute everything from the student's numbers.
5. Only reply with the exact token `INSUFFICIENT_CONTEXT` if the Retrieved Context is completely unrelated to the question's domain/subject (for example, a cubic discriminant question when only unrelated notes exist). Never return `INSUFFICIENT_CONTEXT` on a solvable aptitude, reasoning, verbal, or mathematics problem whose domain notes appear in context. If a specific sub-part omits a numeric input (such as unspecified production rates) or has contradictory constraints with no valid integer/real solution, solve every solvable part completely and state the exact missing variable or contradiction cleanly.
6. ALWAYS use the `calculate` or `symbolic_math` tool for every numeric, algebraic, or calculus computation. Copy tool outputs verbatim. Do not claim to verify an entire proof beyond the logged calculations.
7. Whenever practical, verify the computed value using a second calculation check (or alternate shortcut/back-substitution) and include a brief `Check:` line. If the student asks for multiple or all possible ways to solve, provide Standard Method, Shortcut/Trick Method, and Verification Method clearly.
8. Never invent citations or source names. Only cite chunk numbers `[1]` through `[N]` that actually appear in the Retrieved Context.

REQUIRED OUTPUT FORMAT (use these exact headings):
### Concept Used
Explain the relevant formula/concept from the retrieved notes with citations [1].

### Step-by-Step Solution
Show each reasoning step and calculation clearly using standard Markdown and clean LaTeX (`$...$` on a single line for inline math, or `$$...$$` for display formulas; never insert line breaks inside `$...$`).

### Calculator Verification
Summarize the exact calculations performed by Python/SymPy (do not fabricate unexecuted tool results).

### Final Answer
State ONLY the concise, unambiguous final result with units on a single plain line (e.g., `72 km/h`, `Rs. 1,680`, or `x = 3, 6`). Do NOT wrap the final answer in `$$...$$` or `\boxed{}`.
"""


@dataclass
class Source:
    topic: str
    section: str
    source: str
    score: float
    text: str
    record_type: str = "curated_note"
    verified: bool = False
    hybrid_score: float = 0.0


@dataclass
class SolveResult:
    status: str  # "ok" | "invalid" | "insufficient" | "error"
    question: str
    detected_topic: str = ""
    solution: str = ""
    final_answer: str = ""
    confidence: str = ""
    confidence_reason: str = ""
    sources: list[Source] = field(default_factory=list)
    calculations: list[tuple[str, str]] = field(default_factory=list)
    model: str = ""
    fallback_used: bool = False
    retrieval_ms: float = 0.0
    total_ms: float = 0.0
    message: str = ""
    citation_warnings: list[str] = field(default_factory=list)
    detected_subject: str = ""
    provider: str = ""
    rate_limited: bool = False
    failed_provider: str = ""
    failover_notice: str = ""
    rate_limited_providers: list[str] = field(default_factory=list)


def _chunk_to_source(chunk: RetrievedChunk) -> Source:
    return Source(
        topic=chunk.topic,
        section=chunk.section,
        source=chunk.source,
        score=chunk.vector_score,
        text=chunk.text,
        record_type=chunk.record_type,
        verified=chunk.verified,
        hybrid_score=chunk.hybrid_score,
    )


def _expand_followup_query(question: str, chat_history: list[dict[str, str]] | None) -> str:
    """Combine very short follow-up prompts with the preceding user question for retrieval."""
    if not chat_history:
        return question
    words = question.split()
    followup_markers = ("why", "how", "explain", "what if", "instead", "step", "recheck", "verify", "another way")
    lowered = question.lower()
    if len(words) <= 8 or any(lowered.startswith(m) for m in followup_markers):
        prev_users = [m.get("content", "") for m in chat_history if m.get("role") == "user" and m.get("content")]
        if prev_users:
            return f"{prev_users[-1]} Follow-up: {question}"
    return question


def _collapse_inline_math_newlines(text: str) -> str:
    """Protect $$...$$ blocks and collapse accidental single newlines inside inline $...$ spans."""
    placeholders: list[str] = []

    def _stash_block(m: re.Match[str]) -> str:
        placeholders.append(m.group(0))
        return f"\x00MBLK{len(placeholders) - 1}\x00"

    protected = re.sub(r"\$\$[\s\S]+?\$\$", _stash_block, text)

    def _fix_inline(m: re.Match[str]) -> str:
        inner = m.group(1)
        if "\n" not in inner:
            return m.group(0)
        if re.search(r"[\\=^_{}]", inner):
            collapsed = re.sub(r"\s*\n\s*", " ", inner).strip()
            return f"${collapsed}$"
        return m.group(0)

    fixed = re.sub(r"(?<!\$)\$(?!\$)([^\n$]*(?:\n[^\n$]+)*?)\$(?!\$)", _fix_inline, protected)
    for idx, block in enumerate(placeholders):
        fixed = fixed.replace(f"\x00MBLK{idx}\x00", block)
    return fixed


def normalize_latex(text: str) -> str:
    """Convert \\[...\\] and \\(...\\) delimiters into $$...$$ and $...$ and fix broken inline wraps."""
    text = re.sub(
        r"\\\[([\s\S]+?)\\\]",
        lambda m: f"\n$$\n{m.group(1).strip()}\n$$\n",
        text,
    )
    text = re.sub(
        r"\\\(([\s\S]+?)\\\)",
        lambda m: "$" + re.sub(r"\s*\n\s*", " ", m.group(1)).strip() + "$",
        text,
    )
    return _collapse_inline_math_newlines(text)


def _clean_final_answer_text(raw: str) -> str:
    """Normalize extracted Final Answer text by stripping stray LaTeX fences and wrappers."""
    ans = (raw or "").strip()
    ans = re.sub(r"^\*\*Final Answer\s*:?\*\*\s*", "", ans, flags=re.IGNORECASE).strip()
    ans = re.sub(r"^(?:Final\s+)?Answer\s*:\s*", "", ans, flags=re.IGNORECASE).strip()

    # Strip outer $$...$$ or $...$ wrappers
    if ans.startswith("$$") and ans.endswith("$$") and len(ans) > 4:
        ans = ans[2:-2].strip()
    elif ans.startswith("$") and ans.endswith("$") and len(ans) > 2 and ans.count("$") == 2:
        ans = ans[1:-1].strip()

    # Unwrap \boxed{...} cleanly
    boxed_m = re.fullmatch(r"\\boxed\{([\s\S]+)\}", ans)
    if boxed_m:
        ans = boxed_m.group(1).strip()

    # Convert simple \text{...} tokens and \, / \ spaces to readable text
    ans = re.sub(r"\\text\{([^{}]+)\}", r"\1", ans)
    ans = re.sub(r"\\mathrm\{([^{}]+)\}", r"\1", ans)
    ans = ans.replace(r"\ ", " ").replace(r"\,", " ").replace(r"\;", " ")
    ans = re.sub(r"\s{2,}", " ", ans).strip()

    # If simple expression still contains raw LaTeX like \frac{a}{b}, keep $...$ only if needed
    if "\\" in ans and not (ans.startswith("$") and ans.endswith("$")):
        # Convert simple numeric/text \frac{a}{b} -> a/b when no nested braces remain
        simple_frac = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", ans)
        if "\\" not in simple_frac:
            ans = simple_frac.strip()
        else:
            ans = f"${ans}$"
    return ans


def validate_citations(text: str, num_sources: int) -> tuple[str, list[str]]:
    """Verify that inline citations [k] only reference actual retrieved chunk numbers 1..num_sources."""
    warnings: list[str] = []
    found_nums = [int(m) for m in re.findall(r"\[(\d+)\]", text)]
    invalid = sorted({n for n in found_nums if n < 1 or n > num_sources})
    if invalid:
        warnings.append(
            f"Removed out-of-range citation reference(s) {invalid}; only {num_sources} context chunk(s) were retrieved."
        )
        for n in invalid:
            text = text.replace(f"[{n}]", "")
    return text, warnings


def parse_response(raw_text: str, num_sources: int = 0) -> tuple[str, str, list[str]]:
    """Parse LLM response into (formatted_solution, final_answer, citation_warnings)."""
    cleaned = normalize_latex((raw_text or "").strip())
    citation_warnings: list[str] = []
    if num_sources > 0:
        cleaned, citation_warnings = validate_citations(cleaned, num_sources)

    final_answer = ""
    m = re.search(
        r"(?:###|\*\*)\s*Final\s*Answer\s*\**\s*:?\s*\n+(.+?)(?:\n###|\Z)",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m:
        block = m.group(1).strip()
        lines = [
            ln.strip()
            for ln in block.splitlines()
            if ln.strip() and ln.strip() not in ("$$", "$", r"\[", r"\]", "---")
        ]
        if lines:
            final_answer = _clean_final_answer_text(lines[0])
    else:
        m2 = re.search(r"(?:^|\n)\s*\**Final Answer\**\s*:\s*(.+)", cleaned, flags=re.IGNORECASE)
        if m2:
            final_answer = _clean_final_answer_text(m2.group(1))
        else:
            m3 = re.search(r"\\boxed\{([^{}]+)\}", cleaned)
            if m3:
                final_answer = _clean_final_answer_text(m3.group(1))

    return cleaned, final_answer, citation_warnings


def build_messages(
    question: str,
    chunks: list[RetrievedChunk],
    chat_history: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Construct the grounded prompt placing the student's question before and after the context."""
    context_lines: list[str] = []
    for idx, c in enumerate(chunks, start=1):
        if c.is_curated_note:
            trust = "TEACHER-VERIFIED NOTES" if c.verified else "CURATED STUDY NOTES (unverified draft)"
        else:
            trust = "QUESTION BANK (REFERENCE ONLY - NO VERIFIED SOLUTION)"
        header = f"[{idx}] {trust} | Topic: {c.topic}"
        if c.section:
            header += f" | Section: {c.section}"
        header += f" | Similarity: {c.vector_score:.2f}"
        context_lines.append(f"{header}\n{c.text}")

    context_block = "\n\n---\n\n".join(context_lines)
    user_prompt = (
        f"Student Question:\n{question}\n\n"
        f"Retrieved Context ({len(chunks)} chunks):\n{context_block}\n\n"
        f"Reminder: Solve ONLY the Student Question above using the Retrieved Context and exact calculator tools:\n{question}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    if chat_history:
        for turn in chat_history[-4:]:
            role = turn.get("role", "")
            content = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[:600]})
    messages.append({"role": "user", "content": user_prompt})
    return messages


def _execute_tool_call(name: str, raw_args: str, calc_logger: CalculationLogger) -> str:
    try:
        args = json.loads(raw_args or "{}")
    except json.JSONDecodeError as exc:
        return json.dumps({"ok": False, "error": f"Invalid tool JSON arguments: {exc}"})

    if name == "calculate":
        res = calculate(str(args.get("expression", "")), logger=calc_logger)
        return json.dumps(
            {
                "ok": res.ok,
                "expression": res.expression,
                "result": res.result,
                "exact_value": res.exact_value,
                "error": res.error,
            }
        )

    if name == "symbolic_math":
        res = symbolic_math(
            operation=str(args.get("operation", "")),
            expression=str(args.get("expression", "")),
            variable=str(args.get("variable", "x")),
            lower=args.get("lower"),
            upper=args.get("upper"),
            point=args.get("point"),
            logger=calc_logger,
        )
        return json.dumps(
            {
                "ok": res.ok,
                "expression": res.expression,
                "result": res.result,
                "error": res.error,
            }
        )

    return json.dumps({"ok": False, "error": f"Unknown tool '{name}'."})


def prepare(
    question: str,
    chat_history: list[dict[str, str]] | None = None,
    *,
    scope: str | None = None,
    subject_filter: str | None = None,
    index: Any | None = None,
    query_vector: list[float] | None = None,
) -> SolveResult:
    """Step 1–4: Validate input, retrieve context, and verify retrieval sufficiency."""
    started = time.perf_counter()
    validation = validate_question(question)
    if not validation.ok:
        return SolveResult(
            status="invalid",
            question=question or "",
            message=validation.error,
            total_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    scope_check = check_subject_scope(
        validation.cleaned,
        explicit_subject=subject_filter if subject_filter and subject_filter != "all" else "",
    )
    if not scope_check.allowed:
        return SolveResult(
            status="insufficient",
            question=validation.cleaned,
            detected_topic=scope_check.topic,
            detected_subject="",
            confidence="low",
            confidence_reason=scope_check.reason,
            total_ms=round((time.perf_counter() - started) * 1000, 1),
            message=scope_check.reason,
        )

    retrieval_query = _expand_followup_query(validation.cleaned, chat_history)
    try:
        ret: RetrievalOutput = retrieve(
            retrieval_query,
            scope=scope,
            subject_filter=subject_filter,
            index=index,
            query_vector=query_vector,
        )
    except (PermanentAPIError, TransientAPIError) as exc:
        return SolveResult(
            status="error",
            question=validation.cleaned,
            message=safe_user_error(exc, "Knowledge base retrieval failed"),
            total_ms=round((time.perf_counter() - started) * 1000, 1),
        )
    except Exception as exc:
        logger.exception("Unexpected error during retrieval")
        return SolveResult(
            status="error",
            question=validation.cleaned,
            message=safe_user_error(exc, "Knowledge base retrieval error"),
            total_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    sources = [_chunk_to_source(c) for c in ret.chunks]
    if not ret.sufficient:
        return SolveResult(
            status="insufficient",
            question=validation.cleaned,
            detected_topic=ret.detected_topic,
            confidence=ret.confidence,
            confidence_reason=ret.confidence_reason,
            sources=sources,
            retrieval_ms=ret.retrieval_ms,
            total_ms=round((time.perf_counter() - started) * 1000, 1),
            message=(
                "Insufficient relevant knowledge-base material was found for this question "
                f"(best similarity {ret.best_vector_score:.2f} < threshold {load_settings().min_score:.2f}). "
                "Rather than guessing an ungrounded answer, please upload notes for this topic on the Knowledge Base page "
                "or rephrase the question."
            ),
        )

    # Carry retrieved chunks in a lightweight private attribute via SolveResult?
    # Keep SolveResult clean & serializable; pass retrieved chunks when needed or reconstruct.
    res = SolveResult(
        status="ok",
        question=validation.cleaned,
        detected_topic=ret.detected_topic,
        detected_subject=ret.detected_subject,
        confidence=ret.confidence,
        confidence_reason=ret.confidence_reason,
        sources=sources,
        retrieval_ms=ret.retrieval_ms,
        total_ms=round((time.perf_counter() - started) * 1000, 1),
    )
    return res


def answer(
    prepared: SolveResult,
    chat_history: list[dict[str, str]] | None = None,
    started_at: float | None = None,
    *,
    preferred_model: str | None = None,
    preferred_provider: str | None = None,
    allow_provider_failover: bool | None = None,
    groq_client: Any | None = None,
) -> SolveResult:
    """Step 5–7: Generate grounded step-by-step solution with tool calling and citation checks."""
    if prepared.status != "ok":
        return prepared

    start_ts = started_at or time.perf_counter()
    chunks = [
        RetrievedChunk(
            chunk_id=f"src-{i}",
            topic=s.topic,
            section=s.section,
            source=s.source,
            subject="",
            text=s.text,
            vector_score=s.score,
            keyword_score=0.0,
            hybrid_score=s.hybrid_score or s.score,
            record_type=s.record_type,
            verified=s.verified,
        )
        for i, s in enumerate(prepared.sources, start=1)
    ]

    messages = build_messages(prepared.question, chunks, chat_history)
    calc_logger = CalculationLogger()
    model_used = ""
    provider_used = ""
    fallback_used = False
    failover_notice = ""
    rate_limited_providers: list[str] = []

    try:
        for _round in range(6):
            llm_resp = chat_completion_with_fallback(
                messages,
                tools=TOOL_DEFINITIONS,
                preferred_model=preferred_model,
                preferred_provider=preferred_provider,
                allow_provider_failover=allow_provider_failover,
                temperature=0.1,
                client=groq_client,
            )
            model_used = llm_resp.model_used
            provider_used = llm_resp.provider_used
            fallback_used = fallback_used or llm_resp.fallback_triggered
            if llm_resp.failover_notice and not failover_notice:
                failover_notice = llm_resp.failover_notice
            for rlp in llm_resp.rate_limited_providers or []:
                if rlp not in rate_limited_providers:
                    rate_limited_providers.append(rlp)
            msg = llm_resp.message
            tool_calls = getattr(msg, "tool_calls", None) or []

            if not tool_calls:
                raw_content = getattr(msg, "content", "") or ""
                if "INSUFFICIENT_CONTEXT" in raw_content:
                    return SolveResult(
                        status="insufficient",
                        question=prepared.question,
                        detected_topic=prepared.detected_topic,
                        detected_subject=prepared.detected_subject,
                        confidence="low",
                        confidence_reason="Retrieved context did not cover the required method.",
                        sources=prepared.sources,
                        calculations=calc_logger.entries,
                        model=model_used,
                        provider=provider_used,
                        fallback_used=fallback_used,
                        failover_notice=failover_notice,
                        rate_limited_providers=rate_limited_providers,
                        retrieval_ms=prepared.retrieval_ms,
                        total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
                        message=(
                            "The retrieved study notes do not cover the formula or method needed for this question. "
                            "No answer was fabricated. Upload relevant notes on the Knowledge Base page to enable solving."
                        ),
                    )

                solution_text, final_ans, cit_warnings = parse_response(raw_content, len(prepared.sources))
                return SolveResult(
                    status="ok",
                    question=prepared.question,
                    detected_topic=prepared.detected_topic,
                    detected_subject=prepared.detected_subject,
                    solution=solution_text,
                    final_answer=final_ans,
                    confidence=prepared.confidence,
                    confidence_reason=prepared.confidence_reason,
                    sources=prepared.sources,
                    calculations=calc_logger.entries,
                    model=model_used,
                    provider=provider_used,
                    fallback_used=fallback_used,
                    failover_notice=failover_notice,
                    rate_limited_providers=rate_limited_providers,
                    retrieval_ms=prepared.retrieval_ms,
                    total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
                    citation_warnings=cit_warnings,
                )

            # Append assistant tool request and execute each tool locally
            messages.append(
                {
                    "role": "assistant",
                    "content": getattr(msg, "content", None) or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in tool_calls
                    ],
                }
            )
            for tc in tool_calls:
                tool_out = _execute_tool_call(tc.function.name, tc.function.arguments, calc_logger)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_out,
                    }
                )

        return SolveResult(
            status="error",
            question=prepared.question,
            detected_topic=prepared.detected_topic,
            detected_subject=prepared.detected_subject,
            sources=prepared.sources,
            calculations=calc_logger.entries,
            model=model_used,
            provider=provider_used,
            fallback_used=fallback_used,
            retrieval_ms=prepared.retrieval_ms,
            total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
            message="The model exceeded the maximum number of calculator tool steps without finalizing an answer.",
        )
    except RateLimitExceededError as exc:
        return SolveResult(
            status="error",
            question=prepared.question,
            detected_topic=prepared.detected_topic,
            detected_subject=prepared.detected_subject,
            sources=prepared.sources,
            calculations=calc_logger.entries,
            retrieval_ms=prepared.retrieval_ms,
            total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
            message=safe_user_error(exc, "LLM rate limit reached"),
            rate_limited=True,
            failed_provider=exc.provider,
        )
    except (PermanentAPIError, TransientAPIError) as exc:
        return SolveResult(
            status="error",
            question=prepared.question,
            detected_topic=prepared.detected_topic,
            detected_subject=prepared.detected_subject,
            sources=prepared.sources,
            calculations=calc_logger.entries,
            retrieval_ms=prepared.retrieval_ms,
            total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
            message=safe_user_error(exc, "LLM answer generation failed"),
        )
    except Exception as exc:
        logger.exception("Unexpected error during solve")
        return SolveResult(
            status="error",
            question=prepared.question,
            detected_topic=prepared.detected_topic,
            detected_subject=prepared.detected_subject,
            sources=prepared.sources,
            calculations=calc_logger.entries,
            retrieval_ms=prepared.retrieval_ms,
            total_ms=round((time.perf_counter() - start_ts) * 1000, 1),
            message=safe_user_error(exc, "Unexpected solver error"),
        )


def solve(
    question: str,
    chat_history: list[dict[str, str]] | None = None,
    *,
    scope: str | None = None,
    subject_filter: str | None = None,
    preferred_model: str | None = None,
    preferred_provider: str | None = None,
    allow_provider_failover: bool | None = None,
    index: Any | None = None,
    groq_client: Any | None = None,
    query_vector: list[float] | None = None,
) -> SolveResult:
    """Convenience single-call grounded solver combining prepare() and answer()."""
    started = time.perf_counter()
    prep = prepare(
        question,
        chat_history,
        scope=scope,
        subject_filter=subject_filter,
        index=index,
        query_vector=query_vector,
    )
    if prep.status != "ok":
        return prep
    return answer(
        prep,
        chat_history,
        started_at=started,
        preferred_model=preferred_model,
        preferred_provider=preferred_provider,
        allow_provider_failover=allow_provider_failover,
        groq_client=groq_client,
    )
