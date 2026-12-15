"""Persistent local question history manager (JSONL storage + CSV/Markdown export).

Note on scope:
History is stored locally on the host filesystem (`data/history/history.jsonl`) as
single-user local session history. Multi-user account history would require user
authentication and per-user database partitioning. No API keys or secrets are stored.
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import load_settings
from core.solver import SolveResult, Source


def _result_from_dict(d: dict[str, Any]) -> SolveResult:
    data = dict(d)
    data["sources"] = [Source(**s) for s in data.get("sources", [])]
    data["calculations"] = [tuple(c) for c in data.get("calculations", [])]
    valid_fields = set(SolveResult.__dataclass_fields__.keys())
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return SolveResult(**filtered)


def load_history(history_file: Path | None = None) -> list[dict[str, Any]]:
    """Load persisted question history entries from JSONL."""
    target = history_file or load_settings().history_file
    if not target.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            out.append(
                {
                    "id": rec.get("id") or uuid.uuid4().hex[:10],
                    "question": rec["question"],
                    "time": rec.get("time", ""),
                    "result": _result_from_dict(rec["result"]),
                }
            )
        except Exception:
            continue
    return out


def save_history_item(
    question: str,
    result: SolveResult,
    history_file: Path | None = None,
) -> dict[str, Any]:
    """Append a solved question record to persistent JSONL storage."""
    target = history_file or load_settings().history_file
    target.parent.mkdir(parents=True, exist_ok=True)
    entry_id = uuid.uuid4().hex[:10]
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rec = {
        "id": entry_id,
        "question": question,
        "time": timestamp,
        "result": asdict(result),
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"id": entry_id, "question": question, "time": timestamp, "result": result}


def delete_history_item(entry_id: str, history_file: Path | None = None) -> bool:
    """Delete a single entry by ID from persistent history."""
    target = history_file or load_settings().history_file
    items = load_history(target)
    kept = [item for item in items if item.get("id") != entry_id]
    if len(kept) == len(items):
        return False

    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        for item in kept:
            rec = {
                "id": item["id"],
                "question": item["question"],
                "time": item["time"],
                "result": asdict(item["result"]),
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def clear_history(history_file: Path | None = None) -> None:
    """Remove all persisted history entries."""
    target = history_file or load_settings().history_file
    target.unlink(missing_ok=True)


def history_to_csv(items: list[dict[str, Any]]) -> str:
    """Serialize question history into CSV format."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "timestamp", "question", "final_answer", "status", "confidence", "detected_topic", "retrieved_topics", "latency_s", "model"]
    )
    for item in items:
        r: SolveResult = item["result"]
        topics = "; ".join(sorted({s.topic for s in r.sources}))
        writer.writerow(
            [
                item.get("id", ""),
                item.get("time", ""),
                item.get("question", ""),
                r.final_answer,
                r.status,
                r.confidence,
                r.detected_topic,
                topics,
                round(r.total_ms / 1000.0, 2),
                r.model,
            ]
        )
    return buf.getvalue()


def format_solution_markdown(question: str, result: SolveResult, timestamp: str = "") -> str:
    """Format an individual solution for download as a standalone Markdown report."""
    lines = [
        "# Aptitude RAG Solver — Solution Report",
        f"**Generated:** {timestamp or datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Detected Topic:** {result.detected_topic or 'N/A'}",
        f"**Confidence:** {result.confidence.upper() if result.confidence else 'N/A'} — {result.confidence_reason}",
        "",
        "## Question",
        question,
        "",
        "## Solution",
        result.solution or result.message,
        "",
    ]
    if result.final_answer:
        lines.extend(["## Final Answer", f"**{result.final_answer}**", ""])
    if result.calculations:
        lines.append("## Exact Calculator / SymPy Verification Log")
        for expr, val in result.calculations:
            lines.append(f"- `{expr}` = `{val}`")
        lines.append("")
    if result.sources:
        lines.append("## Sources Used")
        for idx, s in enumerate(result.sources, start=1):
            trust = "Verified" if s.verified else ("Unverified Notes" if s.record_type == "curated_note" else "Reference Question Bank")
            lines.append(f"- **[{idx}] {s.topic}** ({s.section}) — `{s.source}` · score `{s.score:.2f}` · {trust}")
        lines.append("")
    return "\n".join(lines)
