"""CLI tool to run Algorithm 3 evaluation and export CSV + JSON reports.

Usage:
    python scripts/evaluate_cli.py
    python scripts/evaluate_cli.py --no-judge
    python scripts/evaluate_cli.py --retrieval-only
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.evaluation import evaluate, evaluate_retrieval_only, save  # noqa: E402


def _print_progress(n: int, total: int, r) -> None:
    mark = "OK " if r.correct else "BAD"
    print(
        f"[{n:2d}/{total}] {mark} recall={r.recall_at_k:.2f} grounded={str(r.grounded):<5} "
        f"{r.latency_s:5.2f}s  expected={r.expected!r:<14} got={r.predicted[:48]!r}"
    )


def main() -> int:
    if "--retrieval-only" in sys.argv:
        res = evaluate_retrieval_only()
        print("\nRetrieval-Only Summary:")
        for k, v in res.items():
            print(f"  {k:<20} {v}")
        return 0

    results, summary = evaluate(
        judge="--no-judge" not in sys.argv,
        offtopic="--no-offtopic" not in sys.argv,
        progress=_print_progress,
    )
    csv_path, json_path = save(results, summary)
    print("\nSummary")
    for k, v in summary.items():
        if k == "topic_breakdown":
            continue
        print(f"  {k:<20} {v:.4f}" if isinstance(v, float) else f"  {k:<20} {v}")
    print(f"\nSaved CSV : {csv_path}")
    print(f"Saved JSON: {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
