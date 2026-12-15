"""Standalone, user-friendly Web UI server for AptitudeIQ.

Uses Python's built-in ThreadingHTTPServer (no extra packages required) to serve
a clean responsive web interface (`web/`) backed directly by `core/*`, SQLite
(`data/aptitudeiq.db`), Python/SymPy calculation tools, Groq, and Pinecone.

Run:
    python web_app.py --port 8000
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import mimetypes
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from core import config
from core.assessment import (
    list_practice_topics,
    select_adaptive_question,
    submit_practice_attempt,
)
from core.clients import verify_index_compatibility
from core.concept_graph import generate_learning_path
from core.exam_engine import (
    create_mock_exam,
    grade_and_submit_mock_exam,
)
from core.history import load_history, save_history_item
from core.logging_utils import get_logger, redact_secrets
from core.readiness import compute_exam_readiness
from core.revision_scheduler import (
    build_revision_drill,
    submit_revision_drill,
    sync_revision_schedule,
)
from core.solver import SolveResult, answer, prepare
from core.solver_modes import (
    build_explainable_verification,
    compare_solution_paths,
    generate_socratic_hints,
)
from core.student_db import (
    create_or_get_student,
    get_student_attempts,
    get_student_mastery_map,
    init_db,
    list_exam_sessions,
    list_students,
    record_socratic_hint_event,
    save_solver_history,
)
from core.topics import APPROVED_SUBJECTS

logger = get_logger("web_app")

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 1_048_576  # 1 MB guard


def _to_jsonable(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj):
        return _to_jsonable(dataclasses.asdict(obj))
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    return obj


def _list_kb_notes() -> list[dict[str, str]]:
    kb_dir = config.KB_DIR.resolve()
    if not kb_dir.exists():
        return []
    items: list[dict[str, str]] = []
    for p in sorted(kb_dir.rglob("*.md")):
        if p.is_file():
            rel = p.relative_to(kb_dir).as_posix()
            items.append(
                {
                    "path": rel,
                    "folder": p.parent.name,
                    "title": p.stem.replace("_", " ").title(),
                }
            )
    return items


def _read_kb_note(rel_path: str) -> tuple[bool, str, str]:
    kb_dir = config.KB_DIR.resolve()
    if not rel_path or "\x00" in rel_path:
        return False, "", "Invalid note path."
    candidate = (kb_dir / rel_path).resolve()
    try:
        if not candidate.is_relative_to(kb_dir) or not candidate.is_file() or candidate.suffix.lower() != ".md":
            return False, "", "Study note not found."
    except ValueError:
        return False, "", "Invalid study note path."
    return True, candidate.read_text(encoding="utf-8"), ""


def _serialize_solve_result(res: SolveResult, *, include_multipath: bool = False) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": res.status,
        "message": res.message,
        "question": res.question,
        "solution": res.solution,
        "final_answer": res.final_answer,
        "confidence": res.confidence,
        "detected_topic": res.detected_topic,
        "detected_subject": res.detected_subject,
        "model": res.model,
        "fallback_used": res.fallback_used,
        "retrieval_ms": round(res.retrieval_ms, 1),
        "total_ms": round(res.total_ms, 1),
        "calculations": [[str(e), str(v)] for e, v in (res.calculations or [])],
        "citation_warnings": list(res.citation_warnings or []),
        "sources": [
            {
                "topic": s.topic,
                "section": s.section,
                "source": s.source,
                "record_type": s.record_type,
                "verified": bool(s.verified),
                "score": round(float(s.score), 3),
                "hybrid_score": round(float(s.hybrid_score), 3),
                "excerpt": s.text[:450],
            }
            for s in (res.sources or [])
        ],
    }
    if res.status == "ok":
        payload["verification"] = _to_jsonable(build_explainable_verification(res))
        if include_multipath:
            payload["multipath"] = _to_jsonable(compare_solution_paths(res))
    return payload


def handle_api_request(
    method: str,
    path: str,
    query: dict[str, list[str]],
    body: dict[str, Any] | None = None,
    *,
    db_path: Path | None = None,
) -> tuple[int, dict[str, Any]]:
    """Pure, testable router handling all /api/* requests."""
    payload = body or {}
    init_db(db_path=db_path)
    create_or_get_student("demo-student", "Demo Learner (Local Profile)", db_path=db_path)

    def _qparam(key: str, default: str = "") -> str:
        vals = query.get(key)
        return str(vals[0]).strip() if vals else default

    try:
        if method == "GET" and path == "/api/health":
            cfg = config.get_config_status()
            return 200, {
                "ok": True,
                "pinecone_configured": cfg["pinecone_configured"],
                "groq_configured": cfg["groq_configured"],
            }

        if method == "GET" and path == "/api/bootstrap":
            sid = _qparam("student_id", "demo-student")
            profile = create_or_get_student(sid, db_path=db_path)
            profiles = list_students(db_path=db_path)
            readiness = compute_exam_readiness(profile["student_id"], db_path=db_path)
            mastery_map = get_student_mastery_map(profile["student_id"], db_path=db_path)
            attempts = get_student_attempts(profile["student_id"], limit=30, db_path=db_path)
            exams = list_exam_sessions(profile["student_id"], limit=15, db_path=db_path)
            topics = list_practice_topics()
            recent_hist = []
            for item in reversed(load_history()[-6:]):
                res = item.get("result")
                recent_hist.append(
                    {
                        "id": item.get("id", ""),
                        "time": item.get("time", ""),
                        "question": item.get("question", ""),
                        "final_answer": getattr(res, "final_answer", "") or getattr(res, "status", ""),
                        "topic": getattr(res, "detected_topic", "") or "Aptitude",
                    }
                )
            cfg = config.get_config_status()
            return 200, {
                "ok": True,
                "active_student": profile,
                "profiles": profiles,
                "approved_subjects": list(APPROVED_SUBJECTS),
                "practice_topics": topics,
                "readiness": _to_jsonable(readiness),
                "mastery": list(mastery_map.values()),
                "attempts": attempts,
                "exams": exams,
                "recent_history": recent_hist,
                "notes": _list_kb_notes(),
                "ai_ready": bool(cfg["pinecone_configured"] and cfg["groq_configured"]),
            }

        if method == "POST" and path == "/api/student":
            sid = str(payload.get("student_id") or "").strip()
            name = str(payload.get("display_name") or "").strip()
            goal = str(payload.get("current_goal") or "Placement Aptitude Readiness").strip()
            if not sid:
                return 400, {"ok": False, "error": "Please enter a non-PII Learner ID (e.g. learner-02)."}
            profile = create_or_get_student(sid, name, goal, db_path=db_path)
            return 200, {"ok": True, "student": profile, "profiles": list_students(db_path=db_path)}

        if method == "POST" and path == "/api/solve":
            sid = str(payload.get("student_id") or "demo-student").strip()
            question = str(payload.get("question") or "").strip()
            mode = str(payload.get("mode") or "direct").strip().lower()
            subject_filter = str(payload.get("subject_filter") or "all").strip()
            scope = str(payload.get("scope") or config.SEARCH_SCOPE).strip()
            if not question:
                return 400, {"ok": False, "error": "Please enter an aptitude or mathematics question."}

            started = time.perf_counter()
            prep = prepare(question, scope=scope, subject_filter=subject_filter)
            if prep.status != "ok":
                return 200, {"ok": True, "mode": mode, "result": _serialize_solve_result(prep)}

            if mode == "socratic":
                hints = generate_socratic_hints(prep)
                record_socratic_hint_event(
                    sid,
                    question=question,
                    topic=hints.topic,
                    subject=hints.subject,
                    hints_revealed=1,
                    revealed_full=False,
                    db_path=db_path,
                )
                return 200, {
                    "ok": True,
                    "mode": "socratic",
                    "hints": _to_jsonable(hints),
                    "subject": prep.detected_subject,
                    "topic": prep.detected_topic,
                }

            final_res = answer(prep, started_at=started)
            if final_res.status != "invalid":
                save_history_item(question, final_res)
                try:
                    save_solver_history(
                        sid,
                        question=question,
                        subject=final_res.detected_subject,
                        topic=final_res.detected_topic,
                        final_answer=final_res.final_answer,
                        status=final_res.status,
                        confidence=final_res.confidence,
                        solution_payload={
                            "solution": final_res.solution,
                            "calculations": final_res.calculations,
                            "model": final_res.model,
                        },
                        db_path=db_path,
                    )
                except Exception:
                    pass
            return 200, {
                "ok": True,
                "mode": mode,
                "result": _serialize_solve_result(final_res, include_multipath=(mode == "multipath")),
            }

        if method == "POST" and path == "/api/practice/question":
            sid = str(payload.get("student_id") or "demo-student").strip()
            topic = str(payload.get("topic") or "").strip()
            difficulty = payload.get("difficulty")
            req_diff = None if not difficulty or str(difficulty).lower() == "adaptive" else str(difficulty)
            exclude = set(payload.get("exclude_ids") or [])
            if not topic:
                topics = list_practice_topics()
                if not topics:
                    return 404, {"ok": False, "error": "Practice bank is empty."}
                topic = topics[0]
            q = select_adaptive_question(
                sid,
                topic,
                requested_difficulty=req_diff,
                exclude_ids=exclude,
                include_approved_ai=True,
                db_path=db_path,
            )
            if not q:
                return 404, {"ok": False, "error": f"No practice questions available for '{topic}'."}
            safe_q = {
                "id": q.get("id", ""),
                "subject": q.get("subject", ""),
                "topic": q.get("topic", topic),
                "subtopic": q.get("subtopic", "Core"),
                "difficulty": q.get("difficulty", "Medium"),
                "question_type": q.get("question_type", "numeric"),
                "options": list(q.get("options") or []),
                "question": q.get("question", ""),
                "hint": q.get("hint", ""),
            }
            return 200, {"ok": True, "question": safe_q}

        if method == "POST" and path == "/api/practice/submit":
            sid = str(payload.get("student_id") or "demo-student").strip()
            qid = str(payload.get("question_id") or "").strip()
            topic = str(payload.get("topic") or "").strip()
            student_ans = str(payload.get("student_answer") or "").strip()
            steps = str(payload.get("working_steps") or "").strip()
            time_s = max(1.0, float(payload.get("time_taken_s") or 10.0))
            hints_used = int(payload.get("hints_used") or 0)
            if not student_ans:
                return 400, {"ok": False, "error": "Please enter an answer before submitting."}

            from core.assessment import load_practice_bank
            from core.student_db import list_generated_questions

            q_item = next((q for q in load_practice_bank() if q.get("id") == qid), None)
            if q_item is None:
                for gq in list_generated_questions(approved_only=True, db_path=db_path):
                    if gq["id"] == qid:
                        q_item = {
                            "id": gq["id"],
                            "subject": gq.get("subject") or "",
                            "topic": gq["topic"],
                            "subtopic": gq["subtopic"],
                            "difficulty": gq["difficulty"],
                            "question": gq["question_text"],
                            "answer": gq["correct_answer"],
                            "expected_method": gq["expected_method"],
                            "step_by_step": gq["step_by_step_solution"],
                        }
                        break
            if q_item is None:
                return 404, {"ok": False, "error": f"Question '{qid}' not found."}

            res = submit_practice_attempt(
                sid,
                q_item,
                student_answer=student_ans,
                working_steps=steps,
                time_taken_s=time_s,
                hints_used=hints_used,
                db_path=db_path,
            )
            return 200, {
                "ok": True,
                "analysis": _to_jsonable(res["analysis"]),
                "mastery": _to_jsonable(res["mastery"]),
                "verified_answer": q_item.get("answer", ""),
                "step_by_step": q_item.get("step_by_step") or q_item.get("expected_method") or "",
            }

        if method == "POST" and path == "/api/exam/start":
            sid = str(payload.get("student_id") or "demo-student").strip()
            title = str(payload.get("title") or "Placement Aptitude Timed Mock").strip()
            subject_filter = str(payload.get("subject_filter") or "all").strip()
            q_count = int(payload.get("question_count") or 10)
            duration_min = int(payload.get("duration_minutes") or 15)
            neg_mark = float(payload.get("negative_marking") or 0.25)

            bundle = create_mock_exam(
                sid,
                title=title,
                subject_filter=subject_filter,
                question_count=q_count,
                duration_minutes=duration_min,
                negative_marking=neg_mark,
                db_path=db_path,
            )
            safe_questions = [
                {
                    "id": q["id"],
                    "subject": q["subject"],
                    "topic": q["topic"],
                    "difficulty": q["difficulty"],
                    "question_type": q["question_type"],
                    "options": q["options"],
                    "question": q["question"],
                }
                for q in bundle["questions"]
            ]
            return 200, {
                "ok": True,
                "exam_id": bundle["session"]["exam_id"],
                "title": bundle["session"]["title"],
                "duration_minutes": bundle["session"]["duration_minutes"],
                "negative_marking": neg_mark,
                "questions": safe_questions,
            }

        if method == "POST" and path == "/api/exam/submit":
            exam_id = str(payload.get("exam_id") or "").strip()
            answers = dict(payload.get("answers") or {})
            marked_ids = list(payload.get("marked_ids") or [])
            auto_submitted = bool(payload.get("auto_submitted") or False)
            if not exam_id:
                return 400, {"ok": False, "error": "Missing exam_id."}
            res = grade_and_submit_mock_exam(
                exam_id,
                answers=answers,
                marked_ids=marked_ids,
                auto_submitted=auto_submitted,
                db_path=db_path,
            )
            return 200, {"ok": True, "summary": _to_jsonable(res["summary"])}

        if method == "GET" and path == "/api/path":
            sid = _qparam("student_id", "demo-student")
            plan = generate_learning_path(sid, db_path=db_path)
            queue = sync_revision_schedule(sid, db_path=db_path)
            return 200, {
                "ok": True,
                "weak_topics": plan["weak_topics"],
                "completed_activities_count": plan["completed_activities_count"],
                "steps": [_to_jsonable(s) for s in plan["steps"]],
                "revision_queue": queue,
            }

        if method == "POST" and path == "/api/revision/start":
            sid = str(payload.get("student_id") or "demo-student").strip()
            topic = payload.get("topic")
            drill_qs = build_revision_drill(sid, topic=topic or None, count=5, db_path=db_path)
            safe_qs = [
                {
                    "id": q["id"],
                    "subject": q["subject"],
                    "topic": q["topic"],
                    "difficulty": q["difficulty"],
                    "question_type": q["question_type"],
                    "options": q["options"],
                    "question": q["question"],
                }
                for q in drill_qs
            ]
            return 200, {"ok": True, "questions": safe_qs}

        if method == "POST" and path == "/api/revision/submit":
            sid = str(payload.get("student_id") or "demo-student").strip()
            raw_responses = list(payload.get("responses") or [])
            if not raw_responses:
                return 400, {"ok": False, "error": "No responses provided."}
            from core.exam_engine import load_exam_question_pool

            pool = {q["id"]: q for q in load_exam_question_pool(subject_filter="all", db_path=db_path)}
            responses = []
            for r in raw_responses:
                qid = str(r.get("question_id") or "")
                if qid in pool:
                    responses.append(
                        {
                            "question_item": pool[qid],
                            "student_answer": str(r.get("student_answer") or ""),
                            "time_taken_s": float(r.get("time_taken_s") or 25.0),
                        }
                    )
            if not responses:
                return 400, {"ok": False, "error": "Submitted question IDs could not be matched."}
            out = submit_revision_drill(sid, responses, db_path=db_path)
            return 200, {"ok": True, "result": out}

        if method == "GET" and path == "/api/notes":
            rel = _qparam("file", "")
            if not rel:
                return 200, {"ok": True, "notes": _list_kb_notes()}
            ok, content, err = _read_kb_note(rel)
            if not ok:
                return 404, {"ok": False, "error": err}
            return 200, {"ok": True, "file": rel, "content": content}

        return 404, {"ok": False, "error": f"Unknown API endpoint: {method} {path}"}
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:
        logger.warning("Web API error on %s %s: %s", method, path, redact_secrets(str(exc)))
        return 500, {"ok": False, "error": "An internal error occurred while processing that request."}


class AptitudeIQHandler(BaseHTTPRequestHandler):
    server_version = "AptitudeIQWeb/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _serve_static(self, req_path: str) -> None:
        clean = req_path.split("?", 1)[0].lstrip("/")
        if not clean:
            clean = "index.html"
        web_root = WEB_DIR.resolve()
        target = (web_root / clean).resolve()
        try:
            if not target.is_relative_to(web_root) or not target.is_file():
                target = (web_root / "index.html").resolve()
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        ctype, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            q = urllib.parse.parse_qs(parsed.query)
            status, data = handle_api_request("GET", parsed.path, q)
            self._send_json(status, data)
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.startswith("/api/"):
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Invalid Content-Length."})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._send_json(413, {"ok": False, "error": "Payload too large."})
            return
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("JSON body must be an object.")
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON request body."})
            return
        q = urllib.parse.parse_qs(parsed.query)
        status, data = handle_api_request("POST", parsed.path, q, body)
        self._send_json(status, data)


def run_server(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> None:
    init_db()
    create_or_get_student("demo-student", "Demo Learner (Local Profile)")
    # Warm up index status quietly in background log
    try:
        stats = verify_index_compatibility()
        if stats.get("ok"):
            logger.info("Pinecone connected: %s vectors (%s-d)", stats.get("namespace_vectors"), stats.get("dimension"))
    except Exception:
        pass

    server = ThreadingHTTPServer((host, port), AptitudeIQHandler)
    url = f"http://{host}:{port}"
    print(f"AptitudeIQ Web UI running at {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AptitudeIQ Web UI...")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AptitudeIQ standalone Web UI")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port number (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
