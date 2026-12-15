"""Practice & Quiz page: Adaptive Practice Mode and Paired Pre-Test / Post-Test Assessments."""
from __future__ import annotations

import time
import streamlit as st

from core.assessment import (
    get_diagnostic_set,
    list_practice_topics,
    select_adaptive_question,
    submit_diagnostic_assessment,
    submit_practice_attempt,
)
from core.student_db import get_student_mastery_map
from core.ui_theme import render_empty_state, render_page_header, render_question_card


def _render_mistake_feedback(analysis, mastery) -> None:
    if analysis.is_correct:
        st.success(f"Correct! {analysis.why_it_went_wrong}")
    else:
        certainty_label = "CONFIRMED (from your working steps)" if analysis.diagnosis_certainty == "confirmed" else "PROBABLE (inferred without working steps)"
        st.error(f"Incorrect — Mistake Category: **{analysis.mistake_category}** ({certainty_label})")
        if analysis.disclaimer:
            st.caption(analysis.disclaimer)
        st.markdown(f"- **What went wrong:** {analysis.what_went_wrong}")
        st.markdown(f"- **Why it went wrong:** {analysis.why_it_went_wrong}")
        st.markdown(f"- **Correct method:** {analysis.correct_method}")
        st.markdown(
            f"- **Next practice:** `{analysis.next_practice_topic}` · `{analysis.next_practice_subtopic}` · Difficulty `{analysis.recommended_difficulty}`"
        )

    st.info(
        f"**Topic Mastery Update ({mastery.topic}):** **{mastery.mastery_score:.1f}/100** "
        f"({mastery.status}) · Next Adaptive Difficulty: **{mastery.recommended_difficulty}** — {mastery.difficulty_reason}"
    )


def render(student_id: str, navigate) -> None:
    render_page_header(
        "Practice & Diagnostic Quiz",
        "Adaptive practice adjusts difficulty smoothly to your mastery level and diagnoses mistakes into 8 actionable categories.",
        eyebrow="Adaptive Practice Engine",
    )

    tab_adaptive, tab_diag = st.tabs(["Adaptive Practice Mode", "Pre-Test & Post-Test Diagnostic"])

    with tab_adaptive:
        topics = list_practice_topics()
        if not topics:
            st.warning("No practice questions found in `data/practice_bank.json`.")
            return

        mastery_map = get_student_mastery_map(student_id)
        col_t, col_opt, col_ai = st.columns([2, 1.3, 1.2])
        chosen_topic = col_t.selectbox(
            "Select Topic",
            topics,
            key="practice_topic_select",
        )
        m_info = mastery_map.get(chosen_topic, {})
        adaptive_diff = m_info.get("current_difficulty") or "Easy"
        override_diff = col_opt.selectbox(
            "Difficulty Mode",
            [f"Adaptive ({adaptive_diff})", "Easy", "Medium", "Hard"],
            key="practice_diff_override",
        )
        req_diff = adaptive_diff if override_diff.startswith("Adaptive") else override_diff
        include_ai = col_ai.checkbox("Include Teacher-Approved AI Questions", value=True, key="practice_inc_ai")

        state_key = f"active_q_{student_id}_{chosen_topic}_{req_diff}_{include_ai}"
        seen_ids: set[str] = st.session_state.setdefault("practice_seen_ids", set())

        if state_key not in st.session_state or st.button("Load Another Question", key="practice_next_btn"):
            q = select_adaptive_question(
                student_id,
                chosen_topic,
                requested_difficulty=req_diff,
                exclude_ids=seen_ids,
                include_approved_ai=include_ai,
            )
            st.session_state[state_key] = q
            st.session_state["practice_q_start_ts"] = time.perf_counter()
            st.session_state["practice_hints_shown"] = False
            st.session_state.pop("practice_last_feedback", None)

        q_item = st.session_state.get(state_key)
        if not q_item:
            render_empty_state(
                f"No questions loaded for {chosen_topic}",
                "Switch topics or include teacher-approved AI questions to continue practicing.",
            )
            return

        meta = [
            f"Topic: {q_item['topic']}",
            f"Subtopic: {q_item.get('subtopic', 'Core')}",
            f"Difficulty: {q_item['difficulty']}",
        ]
        if q_item.get("source_kind") == "teacher_approved_ai":
            meta.append("Teacher-Approved AI Question")
        render_question_card(q_item["question"], meta)

        if q_item.get("hint"):
            if st.button("Show Hint", key=f"hint_btn_{q_item['id']}"):
                st.session_state["practice_hints_shown"] = True
            if st.session_state.get("practice_hints_shown"):
                st.info(f"**Hint:** {q_item['hint']}")

        with st.form(f"practice_submit_form_{q_item['id']}"):
            ans_input = st.text_input("Your Final Answer", placeholder="e.g. 25%, 1680, 12, Son")
            steps_input = st.text_area(
                "Optional: Show Your Working Steps (enables confirmed vs. probable mistake diagnosis)",
                height=90,
                placeholder="e.g. SI = 8000 * 10 * 2 / 100 = 1600",
            )
            submitted = st.form_submit_button("Check Answer & Analyze", type="primary")

        if submitted:
            if not ans_input.strip():
                st.warning("Please enter an answer before submitting.")
            else:
                started_ts = float(st.session_state.get("practice_q_start_ts") or time.perf_counter())
                elapsed = round(max(1.0, time.perf_counter() - started_ts), 1)
                hints_used = 1 if st.session_state.get("practice_hints_shown") else 0
                seen_ids.add(str(q_item.get("id") or ""))
                outcome = submit_practice_attempt(
                    student_id,
                    q_item,
                    student_answer=ans_input,
                    working_steps=steps_input,
                    time_taken_s=elapsed,
                    hints_used=hints_used,
                    session_type="practice",
                )
                st.session_state["practice_last_feedback"] = (q_item, outcome)

        last_fb = st.session_state.get("practice_last_feedback")
        if last_fb and last_fb[0].get("id") == q_item.get("id"):
            _render_mistake_feedback(last_fb[1]["analysis"], last_fb[1]["mastery"])
            with st.expander("View Reference Step-by-Step Solution"):
                st.markdown(q_item.get("step_by_step") or q_item.get("expected_method") or f"Answer: {q_item['answer']}")

    with tab_diag:
        st.subheader("Diagnostic Pre-Test & Comparable Post-Test")
        st.caption(
            "Take the Pre-Test first to identify weak topics and generate your Personalized Learning Path. "
            "After practicing, take the comparable Post-Test to measure actual score improvement."
        )
        mode = st.radio(
            "Select Assessment",
            ["Pre-Test (Baseline Diagnostic)", "Post-Test (Progress Re-Assessment)"],
            horizontal=True,
            key="diag_mode_radio",
        )
        atype = "pretest" if mode.startswith("Pre-Test") else "posttest"
        diag_items = get_diagnostic_set(atype)
        if not diag_items:
            st.warning(f"No `{atype}` items configured in `data/practice_bank.json`.")
            return

        start_key = f"diag_start_{atype}_{student_id}"
        if start_key not in st.session_state:
            st.session_state[start_key] = time.perf_counter()

        with st.form(f"diag_form_{atype}"):
            responses = []
            for idx, item in enumerate(diag_items, start=1):
                st.markdown(f"**Q{idx}. [{item['topic']} · {item['difficulty']}]** {item['question']}")
                c1, c2 = st.columns([1, 1.5])
                ans_val = c1.text_input("Answer", key=f"diag_{atype}_ans_{item['id']}")
                steps_val = c2.text_input("Optional working steps", key=f"diag_{atype}_steps_{item['id']}")
                responses.append(
                    {
                        "question_item": item,
                        "student_answer": ans_val,
                        "working_steps": steps_val,
                        "hints_used": 0,
                    }
                )
            sub_diag = st.form_submit_button(f"Submit {atype.upper()}", type="primary")

        if sub_diag:
            total_elapsed = max(1.0, time.perf_counter() - float(st.session_state[start_key]))
            per_q_time = round(total_elapsed / len(responses), 2)
            for r in responses:
                r["time_taken_s"] = per_q_time
            report = submit_diagnostic_assessment(student_id, atype, responses)
            st.session_state[f"diag_report_{atype}"] = report
            st.session_state[start_key] = time.perf_counter()

        rep = st.session_state.get(f"diag_report_{atype}")
        if rep:
            m1, m2, m3 = st.columns(3)
            m1.metric("Score", f"{rep['score_pct']:.1f}%")
            m2.metric("Correct", f"{rep['correct_count']} / {rep['total_questions']}")
            m3.metric("Avg Time / Question", f"{rep['avg_time_s']:.1f}s")

            if rep["weak_topics"]:
                st.warning("Weak topics identified (<65%): **" + ", ".join(rep["weak_topics"]) + "**")
            else:
                st.success("Strong diagnostic baseline across all tested topics!")

            st.dataframe(rep["item_feedback"], hide_index=True, use_container_width=True)
            c_nav1, c_nav2 = st.columns(2)
            if c_nav1.button("View Personalized Learning Path", use_container_width=True):
                navigate("Personalized Learning Path")
            if c_nav2.button("View Learning Analytics & Pre/Post Comparison", use_container_width=True):
                navigate("Learning Analytics")
