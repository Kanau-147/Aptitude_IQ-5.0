"""Timed Mock Exam Simulator page (Feature 3)."""
from __future__ import annotations

import streamlit as st

from core.assessment import list_practice_topics
from core.exam_engine import (
    check_and_autosubmit_mock_exam,
    create_mock_exam,
    get_mock_exam_bundle,
    get_student_mock_history,
    grade_and_submit_mock_exam,
    save_mock_exam_progress,
)
from core.topics import APPROVED_SUBJECTS
from core.ui_theme import render_empty_state, render_page_header, render_question_card


def _render_exam_summary(summary: dict, navigate) -> None:
    if summary.get("auto_submitted"):
        st.warning("Time expired — your mock exam was automatically submitted and graded.")
    else:
        st.success(f"Mock Exam Submitted: **{summary.get('title', 'Timed Mock Exam')}**")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Score %", f"{summary['score_pct']:.1f}%")
    m2.metric("Net Marks", f"{summary['raw_marks']} / {summary['max_marks']}")
    m3.metric("Correct", str(summary["correct_count"]))
    m4.metric("Wrong (Penalty)", f"{summary['incorrect_count']} (-{summary['negative_deductions']})")
    m5.metric("Skipped", str(summary["skipped_count"]))

    st.subheader("Section-Wise Analytics (By Subject)")
    if summary.get("section_by_subject"):
        st.dataframe(summary["section_by_subject"], hide_index=True, use_container_width=True)

    st.subheader("Topic-Wise Breakdown")
    if summary.get("section_by_topic"):
        st.dataframe(summary["section_by_topic"], hide_index=True, use_container_width=True)

    with st.expander("Question-by-Question Review & Mistake Diagnosis", expanded=False):
        for idx, item in enumerate(summary.get("item_results", []), start=1):
            badge = {"correct": "✅", "incorrect": "❌", "skipped": "⏭️"}.get(item["status"], "•")
            st.markdown(
                f"{badge} **Q{idx} ({item['subject']} · {item['topic']})** — "
                f"Your answer: `{item['student_answer'] or 'Skipped'}` · "
                f"Verified: `{item['verified_answer']}` · Marks: `{item['marks_awarded']:+.2f}`"
            )
            if item.get("mistake_category"):
                st.caption(f"Mistake: {item['mistake_category']} — {item.get('why_it_went_wrong', '')}")

    c_new, c_readiness = st.columns(2)
    if c_new.button("Start Another Mock Exam", type="primary", use_container_width=True):
        st.session_state.pop("active_mock_exam_id", None)
        st.session_state.pop("last_mock_summary", None)
        st.rerun()
    if c_readiness.button("View Exam Readiness Dashboard", use_container_width=True):
        navigate("My Learning Dashboard")


def render(student_id: str, navigate) -> None:
    render_page_header(
        "Timed Mock Exam Simulator",
        "Practice under real exam timing with a live countdown, review palette, optional negative marking, and section-wise analytics.",
        eyebrow="Exam Simulation",
    )

    active_exam_id = st.session_state.get("active_mock_exam_id")
    if active_exam_id:
        auto_check = check_and_autosubmit_mock_exam(active_exam_id)
        if auto_check.get("auto_submitted"):
            st.session_state["last_mock_summary"] = auto_check["summary"]
            st.session_state.pop("active_mock_exam_id", None)
            st.rerun()

        bundle = get_mock_exam_bundle(active_exam_id)
        if bundle is None or bundle["session"]["status"] != "in_progress":
            st.session_state.pop("active_mock_exam_id", None)
            if bundle and bundle["session"].get("summary"):
                st.session_state["last_mock_summary"] = bundle["session"]["summary"]
            st.rerun()

        session = bundle["session"]
        questions = bundle["questions"]
        timer = bundle["timer"]
        palette = bundle["palette"]

        answers: dict[str, str] = dict(session.get("answers") or {})
        marked_ids: list[str] = list(session.get("marked_ids") or [])

        # Top Timer & Controls Bar
        t1, t2, t3, t4 = st.columns([1.6, 1.0, 1.0, 1.1])
        t1.markdown(f"### {session['title']}")
        t2.metric("Time Remaining", timer["remaining_mmss"])
        if t3.button("Refresh Timer", use_container_width=True):
            st.rerun()
        if t4.button("Submit Exam Now", type="primary", use_container_width=True):
            res = grade_and_submit_mock_exam(
                active_exam_id,
                answers=answers,
                marked_ids=marked_ids,
                auto_submitted=False,
            )
            st.session_state["last_mock_summary"] = res["summary"]
            st.session_state.pop("active_mock_exam_id", None)
            st.rerun()

        progress_ratio = min(1.0, max(0.0, timer["remaining_s"] / max(1.0, timer["total_s"])))
        st.progress(progress_ratio, text=f"Elapsed {int(timer['elapsed_s'])}s / {int(timer['total_s'])}s")

        q_idx = int(st.session_state.get("mock_q_idx", 0))
        q_idx = max(0, min(q_idx, len(questions) - 1))
        st.session_state["mock_q_idx"] = q_idx

        col_q, col_pal = st.columns([2.2, 1.1])

        with col_q:
            q = questions[q_idx]
            qid = q["id"]
            render_question_card(
                q["question"],
                [
                    f"Question {q_idx + 1} of {len(questions)}",
                    q["subject"],
                    q["topic"],
                    q["difficulty"],
                ],
            )

            current_val = answers.get(qid, "")
            if q.get("question_type") == "mcq" and q.get("options"):
                opts = list(q["options"])
                idx_opt = opts.index(current_val) if current_val in opts else None
                picked = st.radio(
                    "Choose one option:",
                    opts,
                    index=idx_opt,
                    key=f"mock_ans_{active_exam_id}_{qid}",
                )
                typed_ans = picked or ""
            else:
                typed_ans = st.text_input(
                    "Your Answer (leave blank to skip without penalty)",
                    value=current_val,
                    key=f"mock_ans_{active_exam_id}_{qid}",
                )

            b_save, b_mark, b_clear = st.columns(3)
            if b_save.button("Save Response", type="primary", use_container_width=True):
                answers[qid] = typed_ans.strip()
                save_mock_exam_progress(active_exam_id, answers=answers, marked_ids=marked_ids)
                st.success("Response saved.")
                st.rerun()

            is_marked = qid in marked_ids
            mark_label = "Unmark Review" if is_marked else "Mark for Review"
            if b_mark.button(mark_label, use_container_width=True):
                answers[qid] = typed_ans.strip()
                if is_marked:
                    marked_ids = [m for m in marked_ids if m != qid]
                else:
                    marked_ids.append(qid)
                save_mock_exam_progress(active_exam_id, answers=answers, marked_ids=marked_ids)
                st.rerun()

            if b_clear.button("Clear Response", use_container_width=True):
                answers.pop(qid, None)
                save_mock_exam_progress(active_exam_id, answers=answers, marked_ids=marked_ids)
                st.rerun()

            n1, n2 = st.columns(2)
            if n1.button("⬅ Previous", disabled=(q_idx == 0), use_container_width=True):
                answers[qid] = typed_ans.strip()
                save_mock_exam_progress(active_exam_id, answers=answers, marked_ids=marked_ids)
                st.session_state["mock_q_idx"] = q_idx - 1
                st.rerun()
            if n2.button("Save & Next ➡", disabled=(q_idx >= len(questions) - 1), use_container_width=True):
                answers[qid] = typed_ans.strip()
                save_mock_exam_progress(active_exam_id, answers=answers, marked_ids=marked_ids)
                st.session_state["mock_q_idx"] = q_idx + 1
                st.rerun()

        with col_pal:
            st.subheader("Question Palette")
            answered_cnt = sum(1 for p in palette if p["answered"])
            marked_cnt = sum(1 for p in palette if p["marked"])
            unanswered_cnt = sum(1 for p in palette if not p["answered"] and not p["marked"])
            st.caption(f"🟢 Answered: {answered_cnt} · 🟣 Marked: {marked_cnt} · ⚪ Unanswered: {unanswered_cnt}")

            p_cols = st.columns(4)
            state_badge = {
                "answered": "🟢",
                "marked_review": "🟣",
                "answered_and_marked": "🔵",
                "unanswered": "⚪",
            }
            for i, p in enumerate(palette):
                label = f"{state_badge[p['state']]} {p['index']}"
                if p_cols[i % 4].button(label, key=f"pal_{active_exam_id}_{p['index']}", use_container_width=True):
                    st.session_state["mock_q_idx"] = i
                    st.rerun()
        return

    # Show last submitted exam summary if present
    if st.session_state.get("last_mock_summary"):
        _render_exam_summary(st.session_state["last_mock_summary"], navigate)
        st.divider()

    # Setup new exam + history tabs
    tab_new, tab_hist = st.tabs(["Configure New Mock Exam", "Past Mock Exam Sessions"])
    with tab_new:
        c1, c2 = st.columns(2)
        with c1:
            exam_title = st.text_input("Exam Title", value="Placement Aptitude Timed Mock")
            subj_choice = st.selectbox(
                "Subject Mix",
                ["all", *APPROVED_SUBJECTS],
                index=0,
            )
            available_topics = list_practice_topics(subject_filter=subj_choice)
            selected_topics = st.multiselect(
                "Optional Topic Filter (leave blank for balanced mix)",
                available_topics,
            )
        with c2:
            q_count = st.slider("Number of Questions", min_value=5, max_value=25, value=10, step=1)
            duration_min = st.slider("Duration (minutes)", min_value=5, max_value=60, value=15, step=5)
            neg_mark = st.selectbox(
                "Negative Marking per Wrong Answer",
                [0.0, 0.25, 0.33, 0.5],
                index=1,
                format_func=lambda v: "No negative marking (0)" if v == 0 else f"-{v:.2f} mark(s)",
            )

        if st.button("Launch Timed Mock Exam", type="primary"):
            try:
                created = create_mock_exam(
                    student_id,
                    title=exam_title,
                    subject_filter=subj_choice,
                    topics_filter=selected_topics or None,
                    question_count=q_count,
                    duration_minutes=duration_min,
                    negative_marking=float(neg_mark),
                )
                st.session_state["active_mock_exam_id"] = created["session"]["exam_id"]
                st.session_state["mock_q_idx"] = 0
                st.session_state.pop("last_mock_summary", None)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    with tab_hist:
        history = get_student_mock_history(student_id)
        if not history:
            render_empty_state(
                "No Mock Exams Taken Yet",
                "Configure your first timed mock test in the tab to the left to measure your speed and accuracy under exam pressure.",
            )
        else:
            st.dataframe(
                [
                    {
                        "Exam ID": h["exam_id"],
                        "Title": h["title"],
                        "Subject": h["subject_filter"],
                        "Status": h["status"],
                        "Score %": h["score_pct"],
                        "Correct / Wrong": f"{h['correct_count']} / {h['incorrect_count']}",
                        "Duration (min)": h["duration_minutes"],
                        "Started": h["started_at"],
                    }
                    for h in history
                ],
                hide_index=True,
                use_container_width=True,
            )
            completed = [h for h in history if h["status"] in ("completed", "auto_submitted") and h.get("summary")]
            if completed:
                chosen_id = st.selectbox(
                    "Inspect Completed Exam Report",
                    [h["exam_id"] for h in completed],
                    format_func=lambda eid: next(f"{h['title']} ({h['score_pct']:.1f}% · {h['started_at']})" for h in completed if h["exam_id"] == eid),
                )
                if st.button("Load Report"):
                    chosen = next(h for h in completed if h["exam_id"] == chosen_id)
                    st.session_state["last_mock_summary"] = chosen["summary"]
                    st.rerun()
