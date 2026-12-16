"""Standalone, user-friendly Web UI server for AptitudeIQ.

Uses Python's built-in ThreadingHTTPServer (no extra packages required) to serve
a clean responsive web interface (`web/`) backed directly by `core/*`, SQLite
(`data/aptitudeiq.db`), Python/SymPy calculation tools, Groq, and Pinecone.

Run:
    python web_app.py --port 8000
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import mimetypes
import threading
import time
import urllib.parse
import urllib.request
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
import os
from http.cookies import SimpleCookie
from core.auth import (
    CURRENT_TERMS_VERSION,
    get_account_by_session,
    login_account,
    logout_session,
    register_account,
    reset_password_with_recovery_pin,
    update_account_preferences,
)
from core.clients import (
    clear_provider_cooldown,
    get_llm_providers_status,
    set_active_llm_provider,
    test_llm_provider_connection,
    verify_index_compatibility,
)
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
MAX_BODY_BYTES = 8 * 1024 * 1024  # 8 MB guard (supports base64 photo uploads)


def _extract_question_from_photo(image_base64: str, image_mime: str = "image/jpeg") -> str:
    """Extract problem text from a base64 photo via offline OCR, with optional Gemini Vision fallback."""
    if not image_base64:
        return ""
    raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
    try:
        img_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception:
        return ""
    if not img_bytes or len(img_bytes) > 5 * 1024 * 1024:
        return ""

    extracted = ""
    try:
        from core.ocr import extract_text_from_image

        ocr_res = extract_text_from_image(img_bytes)
        extracted = (ocr_res.text or "").strip()
    except Exception:
        extracted = ""

    if extracted:
        return extracted

    # Fallback to Gemini multimodal transcription if configured
    s = config.load_settings()
    if s.is_provider_configured("gemini"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(s.gemini_api_key)}"
            body = json.dumps(
                {
                    "contents": [
                        {
                            "parts": [
                                {"inline_data": {"mime_type": image_mime, "data": raw_b64}},
                                {
                                    "text": "Transcribe the aptitude or math question shown in this image verbatim as clean plain text. Include all numbers, equations, and options."
                                },
                            ]
                        }
                    ]
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=float(s.llm_timeout_s)) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                cands = data.get("candidates") or []
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    text_out = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
                    if text_out:
                        return text_out
        except Exception:
            pass
    return ""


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


def _serialize_solve_result(
    res: SolveResult,
    *,
    include_multipath: bool = False,
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "status": res.status,
        "message": res.message,
        "question": res.question,
        "solution": res.solution,
        "final_answer": res.final_answer,
        "confidence": res.confidence,
        "detected_topic": res.detected_topic,
        "detected_subject": res.detected_subject,
        "provider": res.provider,
        "model": res.model,
        "fallback_used": res.fallback_used,
        "failover_notice": res.failover_notice,
        "rate_limited_providers": list(res.rate_limited_providers or []),
        "rate_limited": bool(res.rate_limited),
        "failed_provider": res.failed_provider,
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
            payload["multipath"] = _to_jsonable(
                compare_solution_paths(
                    res,
                    preferred_provider=preferred_provider,
                    preferred_model=preferred_model,
                )
            )
    return payload


def handle_api_request(
    method: str,
    path: str,
    query: dict[str, list[str]],
    body: dict[str, Any] | None = None,
    *,
    db_path: Path | None = None,
    session_token: str = "",
) -> tuple[int, dict[str, Any]]:
    """Pure, testable router handling all /api/* requests."""
    payload = body or {}
    init_db(db_path=db_path)
    create_or_get_student("demo-student", "Demo Learner (Local Profile)", db_path=db_path)

    resolved_token = (session_token or str(payload.get("session_token") or "")).strip()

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
                "any_llm_configured": cfg["any_llm_configured"],
                "active_llm_provider": cfg["active_llm_provider"],
                "active_llm_model": cfg["active_llm_model"],
            }

        if method == "GET" and path == "/api/auth/session":
            acct = get_account_by_session(resolved_token, db_path=db_path)
            return 200, {
                "ok": True,
                "authenticated": acct is not None,
                "account": acct,
                "terms_version": CURRENT_TERMS_VERSION,
            }

        if method == "POST" and path == "/api/auth/register":
            res = register_account(
                email=str(payload.get("email") or ""),
                full_name=str(payload.get("full_name") or ""),
                password=str(payload.get("password") or ""),
                confirm_password=(
                    str(payload.get("confirm_password"))
                    if payload.get("confirm_password") is not None
                    else None
                ),
                target_exam=str(payload.get("target_exam") or "Placement Aptitude"),
                accepted_terms=bool(payload.get("accepted_terms")),
                accepted_privacy=bool(payload.get("accepted_privacy")),
                accepted_honor_code=bool(payload.get("accepted_honor_code")),
                marketing_opt_in=bool(payload.get("marketing_opt_in")),
                recovery_pin=str(payload.get("recovery_pin") or ""),
                remember_me=bool(payload.get("remember_me", True)),
                db_path=db_path,
            )
            return 200, {
                "ok": True,
                "account": res["account"],
                "session_token": res["session_token"],
                "expires_at": res["expires_at"],
                "_set_session_cookie": res["session_token"],
            }

        if method == "POST" and path == "/api/auth/login":
            res = login_account(
                email=str(payload.get("email") or ""),
                password=str(payload.get("password") or ""),
                remember_me=bool(payload.get("remember_me", True)),
                db_path=db_path,
            )
            return 200, {
                "ok": True,
                "account": res["account"],
                "session_token": res["session_token"],
                "expires_at": res["expires_at"],
                "_set_session_cookie": res["session_token"],
            }

        if method == "POST" and path == "/api/auth/logout":
            logout_session(resolved_token, db_path=db_path)
            return 200, {"ok": True, "_clear_session_cookie": True}

        if method == "POST" and path == "/api/auth/reset-password":
            reset_password_with_recovery_pin(
                email=str(payload.get("email") or ""),
                recovery_pin=str(payload.get("recovery_pin") or ""),
                new_password=str(payload.get("new_password") or ""),
                confirm_password=(
                    str(payload.get("confirm_password"))
                    if payload.get("confirm_password") is not None
                    else None
                ),
                db_path=db_path,
            )
            return 200, {"ok": True, "message": "Password updated. You can now sign in with your new password."}

        if method == "POST" and path == "/api/auth/preferences":
            acct = get_account_by_session(resolved_token, db_path=db_path)
            if acct is None:
                return 401, {"ok": False, "error": "Please sign in with your email account first."}
            updated = update_account_preferences(
                acct["account_id"],
                full_name=payload.get("full_name"),
                target_exam=payload.get("target_exam"),
                marketing_opt_in=payload.get("marketing_opt_in"),
                accepted_honor_code=payload.get("accepted_honor_code"),
                db_path=db_path,
            )
            return 200, {"ok": True, "account": updated}

        if method == "GET" and path == "/api/llm/providers":
            cfg = config.get_config_status()
            return 200, {
                "ok": True,
                "providers": get_llm_providers_status(),
                "active_provider": cfg["active_llm_provider"],
                "active_model": cfg["active_llm_model"],
                "auto_failover": cfg["auto_llm_failover"],
            }

        if method == "POST" and path == "/api/llm/select":
            raw_prov = str(payload.get("provider") or "").strip()
            if not raw_prov:
                return 400, {"ok": False, "error": "Please choose an LLM provider."}
            model_val = str(payload.get("model") or "").strip() or None
            api_key_val = payload.get("api_key")
            api_key_str = str(api_key_val).strip() if api_key_val is not None else None
            auto_failover = payload.get("auto_failover")
            sel = set_active_llm_provider(
                raw_prov,
                model=model_val,
                api_key=api_key_str,
                auto_failover=(bool(auto_failover) if auto_failover is not None else None),
            )
            return 200, {
                "ok": True,
                "selection": sel,
                "providers": get_llm_providers_status(),
            }

        if method == "POST" and path == "/api/llm/test":
            raw_prov = str(payload.get("provider") or "").strip()
            if not raw_prov:
                return 400, {"ok": False, "error": "Please choose an LLM provider to test."}
            pid = config.normalize_provider_name(raw_prov)
            model_val = str(payload.get("model") or "").strip() or None
            api_key_val = str(payload.get("api_key") or "").strip()
            if api_key_val:
                os.environ[config.PROVIDER_CATALOG[pid]["env_key"]] = api_key_val
                clear_provider_cooldown(pid)
            test_res = test_llm_provider_connection(pid, model=model_val)
            return 200, {
                "ok": True,
                "test": test_res,
                "providers": get_llm_providers_status(),
            }

        if method == "GET" and path == "/api/bootstrap":
            acct = get_account_by_session(resolved_token, db_path=db_path)
            sid = _qparam("student_id", "") or (acct["student_id"] if acct else "demo-student")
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
                "active_account": acct,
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
                "ai_ready": bool(cfg["any_llm_configured"] and (cfg["pinecone_configured"] or cfg.get("local_kb_ready"))),
                "pinecone_configured": bool(cfg["pinecone_configured"]),
                "retrieval_mode": "pinecone" if cfg["pinecone_configured"] else "local_kb",
                "llm_providers": get_llm_providers_status(),
                "active_llm_provider": cfg["active_llm_provider"],
                "active_llm_model": cfg["active_llm_model"],
                "auto_llm_failover": cfg["auto_llm_failover"],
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
            provider = str(payload.get("provider") or "").strip() or None
            model = str(payload.get("model") or "").strip() or None
            allow_failover = payload.get("allow_failover")
            allow_failover_flag = bool(allow_failover) if allow_failover is not None else None
            image_base64 = str(payload.get("image_base64") or "").strip()
            image_mime = str(payload.get("image_mime") or "image/jpeg").strip() or "image/jpeg"

            if image_base64:
                photo_text = _extract_question_from_photo(image_base64, image_mime)
                if not photo_text and (not question or question.lower() == "solve the attached problem"):
                    return 400, {
                        "ok": False,
                        "error": "Could not read text from the attached photo. Please try a clearer image or type the question.",
                    }
                if photo_text:
                    if not question or question.lower() == "solve the attached problem":
                        question = photo_text
                    else:
                        question = f"{question}\n\n[Extracted from uploaded photo:]\n{photo_text}"

            if not question:
                return 400, {"ok": False, "error": "Please enter an aptitude or mathematics question or attach a photo."}

            started = time.perf_counter()
            prep = prepare(question, scope=scope, subject_filter=subject_filter)
            if prep.status != "ok":
                return 200, {
                    "ok": True,
                    "mode": mode,
                    "result": _serialize_solve_result(prep),
                    "llm_providers": get_llm_providers_status(),
                }

            if mode == "socratic":
                hints = generate_socratic_hints(
                    prep,
                    preferred_provider=provider,
                    preferred_model=model,
                )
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
                    "provider": provider or config.load_settings().llm_provider,
                    "llm_providers": get_llm_providers_status(),
                }

            final_res = answer(
                prep,
                started_at=started,
                preferred_provider=provider,
                preferred_model=model,
                allow_provider_failover=allow_failover_flag,
            )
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
                            "provider": final_res.provider,
                        },
                        db_path=db_path,
                    )
                except Exception:
                    pass
            return 200, {
                "ok": True,
                "mode": mode,
                "result": _serialize_solve_result(
                    final_res,
                    include_multipath=(mode == "multipath"),
                    preferred_provider=final_res.provider or provider,
                    preferred_model=model,
                ),
                "llm_providers": get_llm_providers_status(),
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

    def _extract_session_token(self) -> str:
        hdr_tok = str(self.headers.get("X-Session-Token") or "").strip()
        if hdr_tok:
            return hdr_tok
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            c = SimpleCookie()
            try:
                c.load(cookie_hdr)
                if "aiq_session" in c:
                    return str(c["aiq_session"].value or "").strip()
            except Exception:
                pass
        return ""

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        clean_data = dict(data)
        set_tok = clean_data.pop("_set_session_cookie", None)
        clear_tok = clean_data.pop("_clear_session_cookie", False)
        raw = json.dumps(clean_data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if set_tok:
            self.send_header("Set-Cookie", f"aiq_session={set_tok}; Path=/; HttpOnly; SameSite=Lax")
        elif clear_tok:
            self.send_header("Set-Cookie", "aiq_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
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
            status, data = handle_api_request(
                "GET",
                parsed.path,
                q,
                session_token=self._extract_session_token(),
            )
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
        status, data = handle_api_request(
            "POST",
            parsed.path,
            q,
            body,
            session_token=self._extract_session_token(),
        )
        self._send_json(status, data)


def _detect_lan_ip() -> str:
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        return ip if ip and not ip.startswith("127.") else ""
    except Exception:
        return ""
    finally:
        s.close()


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
    local_url = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}"
    print(f"AptitudeIQ Web UI running at {local_url}")
    if host == "0.0.0.0":
        lan_ip = _detect_lan_ip()
        if lan_ip:
            print(f"Open on phone / other device (same Wi-Fi): http://{lan_ip}:{port}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(local_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down AptitudeIQ Web UI...")
    finally:
        server.server_close()


def main() -> None:
    default_port = int(os.environ.get("PORT", "8000"))
    default_host = os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
    parser = argparse.ArgumentParser(description="Run AptitudeIQ standalone Web UI")
    parser.add_argument("--host", default=default_host, help="Host interface (default: 127.0.0.1 locally, 0.0.0.0 in cloud)")
    parser.add_argument("--port", type=int, default=default_port, help="Port number (default: 8000 or $PORT)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, open_browser=not args.no_browser and "PORT" not in os.environ)


if __name__ == "__main__":
    main()

