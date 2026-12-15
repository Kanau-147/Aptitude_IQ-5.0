"""Solve a Question page: Direct Solver, Socratic AI Hints, Multi-Path Comparison, and Explainable Verification."""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

import streamlit as st

from core.clients import get_llm_providers_status, set_active_llm_provider
from core.config import load_settings
from core.history import format_solution_markdown, save_history_item
from core.ingest import extract_document
from core.ocr import OCR_LIMITATION_NOTICE, extract_text_from_image
from core.security import validate_uploaded_file
from core.solver import SolveResult, answer, prepare
from core.solver_modes import (
    MultiPathComparison,
    SocraticHints,
    build_explainable_verification,
    compare_solution_paths,
    generate_socratic_hints,
)
from core.student_db import record_socratic_hint_event, save_solver_history
from core.ui_theme import render_answer_card, render_question_card

EXAMPLES = [
    "A can do a piece of work in 15 days and B in 10 days. How long will they take together?",
    "A train 240 m long passes a pole in 12 seconds. Find its speed in km/h.",
    "An article is sold for Rs. 1,170 at a loss of 10%. Find its cost price.",
    "Evaluate the definite integral of (3x^2 + 2x) from x = 1 to x = 3.",
]

CONFIDENCE_BANNER = {
    "high": ("High confidence (retrieval-based)", "Strong matching curated formula notes were retrieved. Confidence is not a guarantee—review all steps."),
    "medium": ("Medium confidence (retrieval-based)", "Partial matching notes were retrieved. Please verify formulas and intermediate steps."),
    "low": ("Low confidence (retrieval-based)", "Weak or incomplete educational context (or reference-only questions). Verify carefully or add notes for this topic."),
}


def render_sources(result: SolveResult) -> None:
    if not result.sources:
        return
    topics = ", ".join(dict.fromkeys(s.topic for s in result.sources))
    with st.expander(f"Retrieved Sources ({len(result.sources)} chunks · {topics})"):
        for i, src in enumerate(result.sources, start=1):
            if src.record_type == "curated_note":
                badge = "Teacher-Verified Notes" if src.verified else "Unverified Curated Notes"
            else:
                badge = "Question Bank (Reference Only — No Verified Answer)"
            st.markdown(
                f"**[{i}] {src.topic}**"
                + (f" — {src.section}" if src.section else "")
                + f"  \n`{src.source}` · {badge} · vector similarity `{src.score:.2f}` · hybrid `{src.hybrid_score:.2f}`"
            )
            st.text(src.text[:1200])


def render_explainable_verification(result: SolveResult) -> None:
    """Feature 6: Render confidence badge & 3-pillar verification breakdown."""
    if result.status != "ok":
        return
    report = build_explainable_verification(result)
    status_icon = {"passed": "✅", "partial": "🟡", "warning": "⚠️"}
    with st.expander(f"Explainable Verification: {report.badge} ({report.score_pct}/100)", expanded=False):
        v1, v2 = st.columns(2)
        v1.metric("Verification Score", f"{report.score_pct}/100")
        v2.metric("Retrieval Confidence", report.retrieval_confidence.title())
        for chk in report.checks:
            icon = status_icon.get(chk.status, "•")
            st.markdown(f"{icon} **{chk.name}** (`{chk.status}`): {chk.detail}")
        st.caption(report.disclaimer)


def render_multi_path_comparison(
    result: SolveResult,
    *,
    key_prefix: str,
    auto_expand: bool = False,
) -> None:
    """Feature 2: Compare Standard vs Shortcut vs Visual/Verification methods."""
    if result.status != "ok":
        return
    cache_key = f"multipath_{abs(hash(result.question + result.final_answer)) % 10**9}"
    active_prov = st.session_state.get("active_llm_provider") or load_settings().llm_provider
    if auto_expand and cache_key not in st.session_state:
        st.session_state[cache_key] = compare_solution_paths(result, preferred_provider=active_prov)

    with st.expander("Solution Path Comparison (Standard vs Shortcut vs Verification)", expanded=auto_expand):
        comp: MultiPathComparison | None = st.session_state.get(cache_key)
        if comp is None:
            if st.button("Compare 3 Solution Methods & Time Efficiency", key=f"cmp_btn_{key_prefix}_{cache_key}"):
                with st.spinner("Generating Standard, Shortcut, and Verification methods..."):
                    comp = compare_solution_paths(result, preferred_provider=active_prov)
                    st.session_state[cache_key] = comp
                    st.rerun()
            return

        c1, c2, c3 = st.columns(3)
        c1.metric("Standard Method", f"~{comp.standard_method.estimated_time_s}s")
        c2.metric("Shortcut / Exam Trick", f"~{comp.shortcut_method.estimated_time_s}s", delta=f"-{comp.time_saved_pct}% time")
        c3.metric("Verification Check", f"~{comp.verification_method.estimated_time_s}s")

        m1, m2, m3 = st.columns(3)
        with m1:
            st.markdown(f"**{comp.standard_method.name}**")
            st.caption(comp.standard_method.best_for)
            st.write(comp.standard_method.steps)
        with m2:
            st.markdown(f"**{comp.shortcut_method.name}**")
            st.caption(comp.shortcut_method.best_for)
            st.write(comp.shortcut_method.steps)
        with m3:
            st.markdown(f"**{comp.verification_method.name}**")
            st.caption(comp.verification_method.best_for)
            st.write(comp.verification_method.steps)


def _render_llm_recovery_bar(result: SolveResult, key_prefix: str) -> None:
    providers = get_llm_providers_status()
    failed = result.failed_provider or result.provider or load_settings().llm_provider
    others = [p for p in providers if p["configured"] and p["id"] != failed]

    st.markdown("**Switch LLM & Continue Same Question**")
    if others:
        cols = st.columns(min(4, len(others)))
        for idx, p in enumerate(others):
            if cols[idx % len(cols)].button(
                f"Switch to {p['label']} & Continue",
                key=f"rec_{key_prefix}_{p['id']}",
                use_container_width=True,
                type="primary" if idx == 0 else "secondary",
            ):
                set_active_llm_provider(p["id"], model=p["active_model"])
                st.session_state["active_llm_provider"] = p["id"]
                st.session_state.pending_question = result.question
                st.rerun()
    else:
        st.caption("No other backup free LLM keys are configured yet. Add one below to continue immediately:")

    with st.expander("Add a Free Backup LLM Key (Gemini / OpenRouter / Mistral) & Continue"):
        unconf = [p for p in providers if p["id"] != failed] or providers
        pick_id = st.selectbox(
            "Provider",
            [p["id"] for p in unconf],
            format_func=lambda pid: next((p["label"] for p in unconf if p["id"] == pid), pid),
            key=f"rec_sel_{key_prefix}",
        )
        pick_meta = next(p for p in providers if p["id"] == pick_id)
        st.caption(f"Get a free API key at: {pick_meta['signup_url']}")
        new_key = st.text_input(
            f"Session API key ({pick_meta['env_key']})",
            type="password",
            key=f"rec_key_{key_prefix}",
        )
        if st.button("Save Key, Switch & Continue Work", key=f"rec_go_{key_prefix}", type="primary"):
            if new_key.strip():
                set_active_llm_provider(pick_id, api_key=new_key.strip())
                st.session_state["active_llm_provider"] = pick_id
                st.session_state.pending_question = result.question
                st.rerun()
            else:
                st.warning("Please paste a valid API key first.")


def render_result(
    result: SolveResult,
    key_prefix: str = "res",
    *,
    show_multipath_expanded: bool = False,
) -> None:
    if result.status == "invalid":
        st.warning(result.message)
        return
    if result.status == "error":
        st.error(result.message)
        _render_llm_recovery_bar(result, key_prefix=key_prefix)
        render_sources(result)
        return
    if result.status == "insufficient":
        st.info(result.message)
        render_sources(result)
        return

    if result.confidence in CONFIDENCE_BANNER:
        title, desc = CONFIDENCE_BANNER[result.confidence]
        if result.confidence == "low":
            st.warning(f"**{title}** — {desc}")
        elif result.confidence == "medium":
            st.info(f"**{title}** — {desc}")
        else:
            st.caption(f"**{title}** — {desc}")

    if result.citation_warnings:
        for w in result.citation_warnings:
            st.caption(f"Note: {w}")

    st.markdown(result.solution)

    prov_label = f"Provider {result.provider}" if result.provider else "LLM"
    meta_parts = [
        f"Total {result.total_ms / 1000:.2f}s",
        f"Retrieval {result.retrieval_ms:.0f} ms",
        f"{prov_label} · {result.model}" + (" (auto-switched)" if result.fallback_used else ""),
    ]
    if result.detected_topic:
        meta_parts.append(f"Topic {result.detected_topic}")

    if result.final_answer:
        render_answer_card(result.final_answer, meta_parts)
    else:
        st.caption(" · ".join(meta_parts))

    # Feature 6: Explainable Answer Verification
    render_explainable_verification(result)

    # Feature 2: Multi-Path Comparison
    render_multi_path_comparison(result, key_prefix=key_prefix, auto_expand=show_multipath_expanded)

    if result.calculations:
        with st.expander(f"Calculator & SymPy Verification Log ({len(result.calculations)} operations)"):
            st.caption(
                "Each operation below was computed directly by Python or SymPy (this verifies the executed calculations, not an entire logical proof)."
            )
            for expr, val in result.calculations:
                st.code(f"{expr}  =  {val}", language=None)

    render_sources(result)

    md_report = format_solution_markdown(result.question, result)
    st.download_button(
        "Download Solution (.md)",
        data=md_report.encode("utf-8"),
        file_name="aptitude_solution.md",
        mime="text/markdown",
        key=f"dl_{key_prefix}_{abs(hash(result.question)) % 100000}",
    )


def _persist_solved_result(student_id: str, question: str, final_res: SolveResult) -> None:
    if final_res.status == "invalid":
        return
    saved = save_history_item(question, final_res)
    st.session_state.history.append(saved)
    try:
        save_solver_history(
            student_id,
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
        )
    except Exception:
        pass


def _render_socratic_workspace(student_id: str) -> None:
    """Feature 1: Progressive Hint 1 -> Hint 2 -> Hint 3 -> Full Solution interactive workspace."""
    soc = st.session_state.get("socratic_session")
    if not soc:
        return

    hints: SocraticHints = soc["hints"]
    prep: SolveResult = soc["prep"]
    stage: int = int(soc.get("stage", 1))

    st.subheader("Socratic Guided Tutor")
    render_question_card(
        hints.question,
        [hints.subject, hints.topic, f"Hints revealed: {min(stage, 3)} / 3"],
    )

    if stage >= 1:
        st.info(f"**Hint 1 — Core Concept / Formula:** {hints.hint_1_concept}")
    if stage >= 2:
        st.info(f"**Hint 2 — Equation Setup:** {hints.hint_2_setup}")
    if stage >= 3:
        st.info(f"**Hint 3 — Partial Calculation Check:** {hints.hint_3_partial}")

    b1, b2, b3 = st.columns([1.2, 1.4, 1.0])
    if stage < 3:
        if b1.button(f"Reveal Hint {stage + 1}", type="primary", key="soc_next_hint"):
            soc["stage"] = stage + 1
            record_socratic_hint_event(
                student_id,
                question=hints.question,
                topic=hints.topic,
                subject=hints.subject,
                hints_revealed=soc["stage"],
                revealed_full=False,
            )
            st.rerun()
    if not soc.get("full_result"):
        if b2.button("Reveal Full Verified Solution", key="soc_reveal_full"):
            active_prov = st.session_state.get("active_llm_provider") or load_settings().llm_provider
            with st.spinner("Generating full verified solution..."):
                full_res = answer(
                    prep,
                    soc.get("chat_hist", []),
                    started_at=time.perf_counter(),
                    preferred_provider=active_prov,
                )
            soc["full_result"] = full_res
            record_socratic_hint_event(
                student_id,
                question=hints.question,
                topic=hints.topic,
                subject=hints.subject,
                hints_revealed=min(stage, 3),
                revealed_full=True,
            )
            _persist_solved_result(student_id, hints.question, full_res)
            st.rerun()

    if b3.button("Clear Socratic Session", key="soc_clear"):
        st.session_state.pop("socratic_session", None)
        st.rerun()

    if soc.get("full_result"):
        st.divider()
        render_result(soc["full_result"], key_prefix="soc_full")


def render(student_id: str = "demo-student") -> None:
    st.subheader("Ask an Aptitude or Mathematics Question")
    st.caption(
        "Choose Direct Step-by-Step solving, Socratic Guided Hints, or 3-Method Shortcut Comparison."
    )

    providers = get_llm_providers_status()
    prov_ids = [p["id"] for p in providers]
    default_prov = st.session_state.get("active_llm_provider") or load_settings().llm_provider
    if default_prov not in prov_ids and prov_ids:
        default_prov = prov_ids[0]

    col_mode, col_subj, col_scope, col_llm = st.columns([1.3, 1.0, 0.9, 1.1])
    with col_mode:
        solve_mode = st.selectbox(
            "Tutoring Mode",
            [
                "Direct Step-by-Step Solver",
                "Socratic AI Mode (Guided Hints)",
                "Compare Multiple Solution Paths",
            ],
            index=0,
            key="solve_tutor_mode",
        )
    with col_subj:
        subject_opt = st.selectbox(
            "Subject Filter",
            ["all", "Quantitative Aptitude", "Logical Reasoning", "Verbal Aptitude", "Mathematics"],
            index=0,
            format_func=lambda s: "All 4 Subjects" if s == "all" else s,
        )
    with col_scope:
        scope_choice = st.selectbox(
            "Knowledge Scope",
            ["All subjects", "Aptitude, reasoning & verbal only"],
            index=0 if st.session_state.get("scope", "all") == "all" else 1,
        )
        st.session_state.scope = "all" if scope_choice == "All subjects" else "core"
    with col_llm:
        def _fmt_prov(pid: str) -> str:
            p = next((x for x in providers if x["id"] == pid), None)
            if not p:
                return pid
            tag = "Ready" if p["configured"] and p["status"] != "rate_limited" else ("Limited" if p["status"] == "rate_limited" else "No Key")
            return f"{p['label']} ({tag})"

        chosen_provider = st.selectbox(
            "Free LLM Provider",
            prov_ids,
            index=prov_ids.index(default_prov) if default_prov in prov_ids else 0,
            format_func=_fmt_prov,
            key="solve_llm_provider_sel",
        )
        if chosen_provider != st.session_state.get("active_llm_provider"):
            set_active_llm_provider(chosen_provider)
            st.session_state["active_llm_provider"] = chosen_provider

    # Quick question form right at the top for zero-scroll usability
    with st.form("quick_solve_form", clear_on_submit=True):
        typed_box = st.text_area(
            "Enter your question",
            placeholder="e.g. A train 240 m long passes a pole in 12 seconds. Find its speed in km/h.",
            height=90,
            label_visibility="collapsed",
        )
        f_col1, f_col2 = st.columns([1, 3])
        submit_box = f_col1.form_submit_button("Solve Question", type="primary", use_container_width=True)
        f_col2.caption("Supports arithmetic, algebra, calculus, reasoning puzzles, and verbal ability.")
    if submit_box and typed_box.strip():
        st.session_state.pending_question = typed_box.strip()

    # Display active Socratic AI Mode progressive workspace if present
    if st.session_state.get("socratic_session"):
        _render_socratic_workspace(student_id)
        st.divider()

    # Display recent conversation turns
    for idx, item in enumerate(st.session_state.history[-8:]):
        with st.chat_message("user"):
            st.markdown(item["question"])
        with st.chat_message("assistant"):
            render_result(item["result"], key_prefix=f"hist_{idx}")

    # Collapsible OCR Image / PDF uploaders so main workspace stays clean
    with st.expander("Upload Question Image (OCR) or PDF Question Sheet", expanded=False):
        tab_img, tab_pdf = st.tabs(["Upload Question Image (OCR)", "Upload Question PDF"])

        with tab_img:
            st.caption(OCR_LIMITATION_NOTICE)
            img_file = st.file_uploader(
                "Upload JPG, JPEG, or PNG screenshot/photo",
                type=["png", "jpg", "jpeg"],
                key="question_image_uploader",
            )
            if img_file is not None:
                raw_bytes = img_file.getvalue()
                ok, safe_name, err = validate_uploaded_file(
                    img_file.name, raw_bytes, {".png", ".jpg", ".jpeg"}
                )
                if not ok:
                    st.error(err)
                else:
                    cache_key = f"ocr_img_{safe_name}_{len(raw_bytes)}"
                    if cache_key not in st.session_state:
                        with st.spinner("Running offline RapidOCR on uploaded image..."):
                            try:
                                ocr_res = extract_text_from_image(raw_bytes)
                                st.session_state[cache_key] = ocr_res
                            except Exception as exc:
                                st.error(f"Image OCR failed: {exc}")
                                st.session_state[cache_key] = None
                    ocr_res = st.session_state.get(cache_key)
                    if ocr_res is not None:
                        c_img, c_txt = st.columns([1, 1.3])
                        with c_img:
                            st.image(raw_bytes, caption=safe_name, use_container_width=True)
                        with c_txt:
                            for w in ocr_res.warnings:
                                st.warning(w)
                            edited_img_text = st.text_area(
                                "Extracted text (edit any OCR errors before solving)",
                                value=ocr_res.text,
                                height=150,
                                key=f"edit_{cache_key}",
                            )
                            if st.button("Solve Extracted Question", type="primary", key=f"solve_{cache_key}", disabled=not edited_img_text.strip()):
                                st.session_state.pending_question = edited_img_text.strip()
                                st.rerun()

        with tab_pdf:
            st.caption("Upload a PDF containing a question (supports typed and scanned PDFs). Review the extracted text before solving.")
            q_pdf = st.file_uploader("Upload PDF containing question", type=["pdf"], key="question_pdf_uploader")
            if q_pdf is not None:
                pdf_bytes = q_pdf.getvalue()
                ok, safe_name, err = validate_uploaded_file(q_pdf.name, pdf_bytes, {".pdf"})
                if not ok:
                    st.error(err)
                else:
                    pdf_key = f"ocr_pdf_{safe_name}_{len(pdf_bytes)}"
                    if pdf_key not in st.session_state:
                        with st.spinner("Extracting text from PDF (using OCR if scanned)..."):
                            try:
                                with tempfile.TemporaryDirectory() as tmp:
                                    tmp_path = Path(tmp) / safe_name
                                    tmp_path.write_bytes(pdf_bytes)
                                    pages, ocr_cnt, warns = extract_document(tmp_path)
                                    st.session_state[pdf_key] = ("\n\n".join(pages)[:3000], ocr_cnt, warns)
                            except Exception as exc:
                                st.error(f"Could not extract text from PDF: {exc}")
                                st.session_state[pdf_key] = None
                    pdf_res = st.session_state.get(pdf_key)
                    if pdf_res is not None:
                        extracted_pdf_text, _, warns = pdf_res
                        for w in warns:
                            st.info(w)
                        edited_pdf_text = st.text_area(
                            "Extracted PDF question text (edit or trim to a single question)",
                            value=extracted_pdf_text,
                            height=150,
                            key=f"edit_{pdf_key}",
                        )
                        if st.button("Solve PDF Question", type="primary", key=f"solve_{pdf_key}", disabled=not edited_pdf_text.strip()):
                            st.session_state.pending_question = edited_pdf_text.strip()
                            st.rerun()

    if not st.session_state.history and not st.session_state.get("socratic_session"):
        st.markdown("**Example questions:**")
        cols = st.columns(2)
        for i, ex in enumerate(EXAMPLES):
            if cols[i % 2].button(ex, key=f"example_{i}", use_container_width=True):
                st.session_state.pending_question = ex
                st.rerun()

    typed = st.chat_input("Type or paste an aptitude or mathematics question (or a follow-up)...")
    question = typed or st.session_state.pop("pending_question", None)
    if not question:
        return

    started = time.perf_counter()
    chat_hist: list[dict[str, str]] = []
    for h in st.session_state.history[-2:]:
        chat_hist.append({"role": "user", "content": h["question"]})
        chat_hist.append({"role": "assistant", "content": h["result"].final_answer or h["result"].solution[:300]})

    with st.spinner("Searching curated notes & reference examples..."):
        prep = prepare(
            question,
            chat_hist,
            scope=st.session_state.get("scope", "all"),
            subject_filter=subject_opt,
        )

    if solve_mode == "Socratic AI Mode (Guided Hints)" and prep.status == "ok":
        with st.spinner("Preparing Socratic Hint 1 -> Hint 2 -> Hint 3..."):
            hints = generate_socratic_hints(prep, preferred_provider=chosen_provider)
        record_socratic_hint_event(
            student_id,
            question=question,
            topic=hints.topic,
            subject=hints.subject,
            hints_revealed=1,
            revealed_full=False,
        )
        st.session_state["socratic_session"] = {
            "prep": prep,
            "hints": hints,
            "stage": 1,
            "chat_hist": chat_hist,
            "full_result": None,
        }
        st.rerun()

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        if prep.status == "ok":
            with st.spinner("Solving step by step with exact calculator & SymPy tools..."):
                final_res = answer(
                    prep,
                    chat_hist,
                    started_at=started,
                    preferred_provider=chosen_provider,
                )
        else:
            final_res = prep

        render_result(
            final_res,
            key_prefix="latest",
            show_multipath_expanded=(solve_mode == "Compare Multiple Solution Paths"),
        )

    _persist_solved_result(student_id, question, final_res)
