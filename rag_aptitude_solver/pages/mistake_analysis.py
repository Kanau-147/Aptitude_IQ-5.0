"""Mistake Analysis page: Mistake history breakdown + interactive step/answer analyzer."""
from __future__ import annotations

from collections import Counter

import streamlit as st

from core.mistakes import MISTAKE_CATEGORIES, analyze_mistake
from core.student_db import get_student_attempts
from core.ui_theme import render_empty_state, render_page_header


def render(student_id: str) -> None:
    render_page_header(
        "Mistake Analysis & Step Diagnostics",
        "Classifies mistakes into 8 diagnostic categories and separates confirmed step errors from probable inferences.",
        eyebrow="Error Intelligence",
    )

    tab_hist, tab_tool = st.tabs(["My Mistake History", "Analyze Any Attempt"])

    with tab_hist:
        attempts = get_student_attempts(student_id)
        errors = [a for a in attempts if not a["is_correct"]]

        if not errors:
            render_empty_state(
                "No Incorrect Attempts Recorded",
                "Every incorrect answer in Practice or Mock Exams is automatically diagnosed here—or test any custom attempt in the Analyze Any Attempt tab.",
            )
        else:
            cat_counts = Counter(e["mistake_category"] or "Uncategorized" for e in errors)
            c1, c2 = st.columns([1.2, 1.8])
            with c1:
                st.subheader("Mistake Frequency")
                st.dataframe(
                    [{"Category": k, "Count": v} for k, v in cat_counts.most_common()],
                    hide_index=True,
                    use_container_width=True,
                )
            with c2:
                st.subheader("Filter Recorded Mistakes")
                cat_filter = st.selectbox(
                    "Category filter",
                    ["All"] + list(MISTAKE_CATEGORIES),
                    key="mistake_cat_filter",
                )
                filtered = [e for e in errors if cat_filter == "All" or e["mistake_category"] == cat_filter]
                for e in filtered[:15]:
                    cert = (e.get("mistake_confidence") or "probable").upper()
                    with st.expander(f"[{cert}] {e['topic']} — {e['mistake_category']} ({e['created_at']})"):
                        st.markdown(f"**Question:** {e['question_text']}")
                        st.markdown(f"**Your Answer:** `{e['selected_answer']}` · **Verified Answer:** `{e['verified_answer']}`")
                        if e.get("working_steps"):
                            st.markdown(f"**Working Steps Submitted:** `{e['working_steps']}`")
                        st.markdown(f"**Diagnosis:** {e.get('mistake_reason') or 'See correct method in practice bank.'}")

    with tab_tool:
        st.subheader("Interactive Mistake Analyzer")
        with st.form("standalone_mistake_form"):
            q_text = st.text_area("Question", placeholder="e.g. Find compound interest on Rs. 8,000 at 10% for 2 years compounded annually.")
            c1, c2, c3 = st.columns(3)
            verified_ans = c1.text_input("Verified / Correct Answer", placeholder="e.g. 1680")
            stud_ans = c2.text_input("Student's Answer", placeholder="e.g. 1600")
            topic_opt = c3.text_input("Topic (optional)", placeholder="Auto-detected if blank")
            steps_text = st.text_area(
                "Student's Working Steps (recommended for confirmed diagnosis)",
                placeholder="e.g. SI = 8000 * 10 * 2 / 100 = 1600",
                height=90,
            )
            use_llm = st.checkbox("Refine diagnosis using Groq LLM (when online)", value=False)
            run_btn = st.form_submit_button("Diagnose Mistake", type="primary")

        if run_btn:
            if not q_text.strip() or not verified_ans.strip() or not stud_ans.strip():
                st.warning("Please fill in Question, Verified Answer, and Student's Answer.")
            else:
                res = analyze_mistake(
                    question=q_text,
                    student_answer=stud_ans,
                    verified_answer=verified_ans,
                    topic=topic_opt,
                    working_steps=steps_text,
                    use_llm=use_llm,
                )
                if res.is_correct:
                    st.success("The submitted answer matches the verified answer — no mistake detected.")
                else:
                    badge = "CONFIRMED (from working steps)" if res.diagnosis_certainty == "confirmed" else "PROBABLE (working steps not provided)"
                    st.error(f"**Category:** {res.mistake_category} · **{badge}**")
                    st.caption(res.disclaimer)
                    st.markdown(f"- **What went wrong:** {res.what_went_wrong}")
                    st.markdown(f"- **Why it went wrong:** {res.why_it_went_wrong}")
                    st.markdown(f"- **Correct method:** {res.correct_method}")
                    st.markdown(f"- **Recommended next practice:** `{res.next_practice_topic}` ({res.recommended_difficulty})")
