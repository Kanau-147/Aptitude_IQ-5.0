"""Independent evaluation module (Algorithm 3).

Measures:
1. Answer accuracy (normalized exact & numerical matching)
2. Recall@K (against labelled relevant knowledge-base sections)
3. Groundedness (judged by a DIFFERENT LLM model when available to reduce self-evaluation bias)
4. Off-topic refusal rate
5. Mean and median response latency
6. Retrieval-only performance
7. Failure rate & topic-wise breakdown

HONEST REPORTING:
Every test item carries a `provenance` field (`prepared_with_kb` vs `independent`) so
results clearly distinguish notes-aligned test sets from independent benchmark sets.
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
from dataclasses import asdict, dataclass, field
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

from core.clients import chat_completion_with_fallback
from core.config import load_settings
from core.retrieval import retrieve
from core.solver import SolveResult, solve

EvalProgressCB = Callable[[int, int, "ItemResult"], None]


@dataclass
class ItemResult:
    id: int | str
    topic: str
    question: str
    expected: str
    predicted: str
    correct: bool
    recall_at_k: float
    grounded: bool | None
    latency_s: float
    top_score: float
    status: str
    model: str
    judge_model: str = ""
    provenance: str = "prepared_with_kb"
    retrieved_sections: list[str] = field(default_factory=list)
    error: str = ""


def load_test_set(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or (load_settings().eval_dir / "test_set.json")
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data.get("questions", [])


def load_offtopic_set(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or (load_settings().eval_dir / "offtopic_set.json")
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data.get("questions", [])


def _latex_frac_to_slash(text: str) -> str:
    return re.sub(r"\\d?frac\s*\{([^}]+)\}\s*\{([^}]+)\}", r"(\1)/(\2)", text)


def normalize_answer_text(text: str) -> str:
    """Normalize units, currency, Indian commas, LaTeX fractions, and spacing for comparison."""
    s = (text or "").strip()
    s = _latex_frac_to_slash(s)
    s = s.replace("$", "").replace("\\circ", "deg").replace("°", "deg")
    s = re.sub(r"\b(rs\.?|inr|rupees)\b", "", s, flags=re.IGNORECASE)
    # Remove commas inside numbers (including Indian grouping like 24,750 or 1,20,000)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    s = re.sub(r"\s+", " ", s).strip().rstrip(".")
    return s.lower()


def _extract_numeric_value(text: str) -> float | None:
    s = normalize_answer_text(text)
    # Handle ratios like 2 : 1 -> don't treat as division
    if ":" in s:
        return None
    frac_m = re.search(r"\(?(-?\d+(?:\.\d+)?)\)?\s*/\s*\(?(-?\d+(?:\.\d+)?)\)?", s)
    if frac_m:
        try:
            f = Fraction(float(frac_m.group(1))).limit_denominator(10**6) / Fraction(float(frac_m.group(2))).limit_denominator(10**6)
            return float(f)
        except Exception:
            pass
    nums = re.findall(r"-?\d+(?:\.\d+)?", s)
    if len(nums) == 1:
        try:
            return float(nums[0])
        except ValueError:
            return None
    return None


def answers_match(expected: str, predicted: str) -> bool:
    """Compare verified answer and predicted final answer robustly."""
    if not expected or not predicted:
        return False
    exp_norm = normalize_answer_text(expected)
    pred_norm = normalize_answer_text(predicted)

    if exp_norm == pred_norm:
        return True

    # Ratio comparison (e.g. "2:1" vs "2 : 1")
    exp_ratio = re.search(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", exp_norm)
    pred_ratio = re.search(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", pred_norm)
    if exp_ratio and pred_ratio:
        return (
            math.isclose(float(exp_ratio.group(1)), float(pred_ratio.group(1)), rel_tol=1e-4)
            and math.isclose(float(exp_ratio.group(2)), float(pred_ratio.group(2)), rel_tol=1e-4)
        )

    # Numeric comparison when single quantity is unambiguous
    exp_num = _extract_numeric_value(expected)
    pred_num = _extract_numeric_value(predicted)
    if exp_num is not None and pred_num is not None:
        return math.isclose(exp_num, pred_num, rel_tol=1e-3, abs_tol=1e-4)

    # Multi-root comparison (e.g., "4 and 5" vs "x=5 and x=4")
    exp_nums = sorted(float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", exp_norm))
    pred_nums = sorted(float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", pred_norm))
    if len(exp_nums) >= 2 and exp_nums == pred_nums:
        return True

    # Substring containment for concise word answers ("Son" in "Son.")
    if len(exp_norm) >= 2 and re.search(rf"\b{re.escape(exp_norm)}\b", pred_norm):
        return True

    return False


def compute_recall_at_k(relevant_sections: list[str], retrieved_chunks: list[Any]) -> float:
    """Fraction of labelled relevant sections found within retrieved top-k chunks."""
    if not relevant_sections:
        return 1.0
    retrieved_labels = [
        f"{getattr(c, 'topic', '')} {getattr(c, 'section', '')} {getattr(c, 'source', '')}".lower()
        for c in retrieved_chunks
    ]
    hits = 0
    for target in relevant_sections:
        t_low = target.lower().strip()
        if any(t_low in lbl for lbl in retrieved_labels):
            hits += 1
    return round(hits / len(relevant_sections), 4)


def judge_groundedness(
    question: str,
    result: SolveResult,
    *,
    groq_client: Any | None = None,
) -> tuple[bool | None, str]:
    """Judge whether every formula/method used in the solution is supported by retrieved context.

    Uses JUDGE_MODEL (configured to differ from the answering model) to minimize self-judging bias.
    """
    if result.status != "ok" or not result.sources:
        return None, ""

    s = load_settings()
    judge_model = s.judge_model
    if judge_model == result.model:
        # Pick an alternative fallback model if primary judge happens to match answer model
        for cand in s.all_candidate_models():
            if cand != result.model:
                judge_model = cand
                break

    context_text = "\n\n".join(
        f"[{i}] {src.topic} - {src.section}: {src.text[:500]}"
        for i, src in enumerate(result.sources, start=1)
    )
    prompt = (
        "You are an impartial evaluator checking RAG faithfulness.\n"
        "Given the Question, Retrieved Context, and Proposed Solution, determine whether the formulas "
        "and reasoning method in the Proposed Solution are grounded in the Retrieved Context.\n"
        "Respond with ONLY JSON: {\"grounded\": true} or {\"grounded\": false}.\n\n"
        f"Question: {question}\n\nRetrieved Context:\n{context_text}\n\n"
        f"Proposed Solution:\n{result.solution[:1500]}"
    )
    try:
        resp = chat_completion_with_fallback(
            messages=[{"role": "user", "content": prompt}],
            preferred_model=judge_model,
            temperature=0.0,
            max_tokens=40,
            client=groq_client,
        )
        raw = (getattr(resp.message, "content", "") or "").lower()
        if "false" in raw:
            return False, resp.model_used
        if "true" in raw:
            return True, resp.model_used
        return None, resp.model_used
    except Exception:
        return None, ""


def evaluate_retrieval_only(
    items: list[dict[str, Any]] | None = None,
    *,
    index: Any | None = None,
) -> dict[str, Any]:
    """Run retrieval-only benchmark (Recall@K & score distribution) without LLM calls."""
    dataset = items if items is not None else load_test_set()
    recalls: list[float] = []
    top_scores: list[float] = []
    sufficient_count = 0

    for item in dataset:
        ret = retrieve(item["question"], index=index)
        recalls.append(compute_recall_at_k(item.get("relevant_sections", []), ret.chunks))
        top_scores.append(ret.best_vector_score)
        if ret.sufficient:
            sufficient_count += 1

    return {
        "questions": len(dataset),
        "mean_recall_at_k": round(sum(recalls) / len(recalls), 4) if recalls else 0.0,
        "min_top_score": round(min(top_scores), 4) if top_scores else 0.0,
        "mean_top_score": round(sum(top_scores) / len(top_scores), 4) if top_scores else 0.0,
        "sufficient_rate": round(sufficient_count / len(dataset), 4) if dataset else 0.0,
    }


def evaluate(
    items: list[dict[str, Any]] | None = None,
    *,
    judge: bool = True,
    offtopic: bool = True,
    progress: EvalProgressCB | None = None,
    index: Any | None = None,
    groq_client: Any | None = None,
) -> tuple[list[ItemResult], dict[str, Any]]:
    """Run full end-to-end evaluation (Algorithm 3) across verified and off-topic sets."""
    s = load_settings()
    dataset = items if items is not None else load_test_set()
    results: list[ItemResult] = []
    total = len(dataset)

    for idx, item in enumerate(dataset, start=1):
        res = solve(item["question"], index=index, groq_client=groq_client)
        predicted = res.final_answer or res.solution[:120] or res.message
        is_correct = res.status == "ok" and answers_match(item["answer"], predicted)
        recall = compute_recall_at_k(item.get("relevant_sections", []), res.sources)

        grounded_val: bool | None = None
        judge_used = ""
        if judge and res.status == "ok":
            grounded_val, judge_used = judge_groundedness(item["question"], res, groq_client=groq_client)

        ir = ItemResult(
            id=item.get("id", idx),
            topic=item.get("topic", "General"),
            question=item["question"],
            expected=item["answer"],
            predicted=predicted,
            correct=is_correct,
            recall_at_k=recall,
            grounded=grounded_val,
            latency_s=round(res.total_ms / 1000.0, 2),
            top_score=round(max((src.score for src in res.sources), default=0.0), 4),
            status=res.status,
            model=res.model,
            judge_model=judge_used,
            provenance=item.get("provenance", "prepared_with_kb"),
            retrieved_sections=[f"{src.topic}: {src.section}" for src in res.sources],
            error=res.message if res.status in ("error", "insufficient") else "",
        )
        results.append(ir)
        if progress:
            progress(idx, total, ir)

    refusal_rate: float | None = None
    offtopic_total = 0
    offtopic_refused = 0
    if offtopic:
        off_items = load_offtopic_set()
        offtopic_total = len(off_items)
        for o in off_items:
            ores = solve(o["question"], index=index, groq_client=groq_client)
            if ores.status in ("insufficient", "invalid"):
                offtopic_refused += 1
        if offtopic_total:
            refusal_rate = round(offtopic_refused / offtopic_total, 4)

    latencies = [r.latency_s for r in results]
    grounded_vals = [r.grounded for r in results if r.grounded is not None]
    failures = [r for r in results if not r.correct]
    provenances = sorted({r.provenance for r in results})

    topic_breakdown: dict[str, dict[str, Any]] = {}
    for r in results:
        tb = topic_breakdown.setdefault(r.topic, {"total": 0, "correct": 0, "recall_sum": 0.0})
        tb["total"] += 1
        tb["correct"] += int(r.correct)
        tb["recall_sum"] += r.recall_at_k
    for tb in topic_breakdown.values():
        tb["accuracy"] = round(tb["correct"] / tb["total"], 4)
        tb["mean_recall"] = round(tb["recall_sum"] / tb["total"], 4)
        del tb["recall_sum"]

    summary: dict[str, Any] = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "questions": len(results),
        "answer_accuracy": round(sum(1 for r in results if r.correct) / len(results), 4) if results else 0.0,
        "recall_at_k": round(sum(r.recall_at_k for r in results) / len(results), 4) if results else 0.0,
        "groundedness": round(sum(1 for g in grounded_vals if g) / len(grounded_vals), 4) if grounded_vals else None,
        "refusal_rate": refusal_rate,
        "offtopic_tested": offtopic_total,
        "offtopic_refused": offtopic_refused,
        "failure_rate": round(len(failures) / len(results), 4) if results else 0.0,
        "mean_latency_s": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "median_latency_s": round(statistics.median(latencies), 2) if latencies else 0.0,
        "top_k": s.top_k,
        "min_score": s.min_score,
        "models_used": sorted({r.model for r in results if r.model}),
        "judge_models": sorted({r.judge_model for r in results if r.judge_model}),
        "provenance": provenances,
        "topic_breakdown": topic_breakdown,
    }
    return results, summary


def save(
    results: list[ItemResult],
    summary: dict[str, Any],
    results_dir: Path | None = None,
) -> tuple[Path, Path]:
    """Save evaluation item results and summary to both CSV and JSON files."""
    out_dir = results_dir or load_settings().eval_results_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = out_dir / f"eval_{stamp}.csv"
    json_path = out_dir / f"eval_{stamp}.json"

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "id", "topic", "question", "expected", "predicted", "correct",
                "recall_at_k", "grounded", "latency_s", "top_score", "status",
                "model", "judge_model", "provenance", "error",
            ]
        )
        for r in results:
            writer.writerow(
                [
                    r.id, r.topic, r.question, r.expected, r.predicted, r.correct,
                    r.recall_at_k, r.grounded, r.latency_s, r.top_score, r.status,
                    r.model, r.judge_model, r.provenance, r.error,
                ]
            )

    payload = {
        "summary": summary,
        "results": [asdict(r) for r in results],
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return csv_path, json_path
