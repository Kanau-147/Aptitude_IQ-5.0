"""Admin / Teacher Dashboard page: Class insights, AI question review, Concept Graph editor,
Knowledge Base management, RAG Evaluation, and System Settings."""
from __future__ import annotations

import streamlit as st

from core.assessment import list_practice_topics
from core.concept_graph import add_prerequisite_edge, remove_prerequisite_edge
from core.question_gen import generate_practice_question
from core.student_db import (
    delete_generated_question,
    get_aggregate_class_analytics,
    list_concept_edges,
    list_generated_questions,
    set_generated_question_approval,
)
from pages import evaluation as page_evaluation
from pages import knowledge_base as page_kb
from pages import settings as page_settings
from core.ui_theme import render_page_header


def render(stats: dict, clear_stats_cache) -> None:
    render_page_header(
        "Teacher & System Admin Console",
        "Review anonymized class metrics, approve quarantined AI practice questions, manage prerequisite links, update the Knowledge Base, and inspect system health.",
        eyebrow="Instructor Tools",
    )

    tabs = st.tabs(
        [
            "Class Insights",
            "AI Question Review Queue",
            "Topic & Prerequisite Graph",
            "Knowledge Base",
            "RAG Evaluation",
            "Settings & Health",
        ]
    )

    # 1. Aggregate Anonymized Class Analytics
    with tabs[0]:
        st.subheader("Anonymized Aggregate Learning Metrics")
        st.caption(
            "Local multi-profile demo scope: displays aggregate metrics across profiles without exposing individual students' private logs."
        )
        agg = get_aggregate_class_analytics()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Local Learner Profiles", str(agg["student_profiles_count"]))
        c2.metric("Total Recorded Attempts", str(agg["total_attempts"]))
        c3.metric("Aggregate Accuracy", f"{agg['overall_accuracy_pct']:.1f}%" if agg["total_attempts"] else "—")
        c4.metric("Pending AI Questions", str(agg["generated_questions_pending"]))

        col_t, col_m = st.columns(2)
        with col_t:
            st.markdown("**Topic Performance Across Class**")
            if agg["topic_stats"]:
                st.dataframe(agg["topic_stats"], hide_index=True, use_container_width=True)
            else:
                st.caption("No practice attempts recorded yet.")
        with col_m:
            st.markdown("**Common Mistake Categories**")
            if agg["mistake_distribution"]:
                st.dataframe(agg["mistake_distribution"], hide_index=True, use_container_width=True)
            else:
                st.caption("No mistakes recorded yet.")

    # 2. AI-Generated Practice Questions (Quarantine & Review)
    with tabs[1]:
        st.subheader("Generate & Review AI Practice Questions")
        st.info(
            "Quarantine Policy: Generated questions are validated mathematically and stored separately in SQLite "
            "(`approved_by_teacher = False`) until reviewed and approved by a teacher. They are NEVER auto-inserted into Pinecone KB."
        )
        unlocked = page_kb._admin_gate()

        topics = list_practice_topics() or ["Percentages", "Compound Interest", "Time and Work", "Quadratic Equations"]
        with st.form("generate_ai_q_form"):
            g1, g2, g3 = st.columns([2, 1.2, 1.5])
            gen_topic = g1.selectbox("Topic", topics, key="gen_q_topic")
            gen_diff = g2.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1, key="gen_q_diff")
            gen_sub = g3.text_input("Subtopic focus (optional)", placeholder="e.g. Successive discounts")
            gen_btn = st.form_submit_button("Generate & Math-Check Question", type="primary")

        if gen_btn:
            with st.spinner("Retrieving context and generating verified practice question..."):
                res = generate_practice_question(topic=gen_topic, difficulty=gen_diff, subtopic=gen_sub)
            if res.ok:
                st.success(f"Generated & quarantined `{res.question_id}` — Status: `{res.validation_status}`. {res.validation_notes}")
            elif res.status == "rejected":
                st.warning(res.message)
            else:
                st.error(res.message)

        all_gen = list_generated_questions()
        if not all_gen:
            st.caption("No AI-generated questions in quarantine yet.")
        else:
            for gq in all_gen:
                badge = "APPROVED" if gq["approved_by_teacher"] else "PENDING REVIEW"
                with st.expander(f"[{badge}] {gq['topic']} ({gq['difficulty']}) — {gq['question_text'][:80]}"):
                    st.markdown(f"**Question:** {gq['question_text']}")
                    st.markdown(f"**Answer:** `{gq['correct_answer']}` · **Validation:** `{gq['validation_status']}`")
                    if gq["math_verification_expr"]:
                        st.caption(f"Math verification expression: `{gq['math_verification_expr']}` · {gq['validation_notes']}")
                    st.markdown(f"**Step-by-Step Solution:**\n{gq['step_by_step_solution']}")

                    if unlocked:
                        b1, b2, b3 = st.columns(3)
                        if not gq["approved_by_teacher"]:
                            if b1.button("Approve for Student Practice", key=f"app_{gq['id']}", type="primary"):
                                set_generated_question_approval(gq["id"], True, reviewer="teacher-admin")
                                st.success("Approved for student Practice & Quiz.")
                                st.rerun()
                        else:
                            if b1.button("Revoke Approval", key=f"rev_{gq['id']}"):
                                set_generated_question_approval(gq["id"], False)
                                st.rerun()
                        if b3.button("Delete Question", key=f"del_{gq['id']}"):
                            delete_generated_question(gq["id"])
                            st.rerun()

    # 3. Topic & Prerequisite Dependency Editor
    with tabs[2]:
        st.subheader("Concept Dependency Graph Management")
        unlocked_graph = page_kb._admin_gate()
        edges = list_concept_edges()
        st.dataframe(edges, hide_index=True, use_container_width=True)

        if unlocked_graph:
            col_add, col_del = st.columns(2)
            with col_add:
                with st.form("add_concept_edge_form"):
                    st.markdown("**Add Prerequisite Link**")
                    src = st.text_input("Prerequisite Topic (Source)", placeholder="e.g. Percentages")
                    tgt = st.text_input("Dependent Topic (Target)", placeholder="e.g. Data Interpretation")
                    note = st.text_input("Relationship Explanation", placeholder="Why prerequisite is needed")
                    if st.form_submit_button("Add Link (Cycle-Checked)"):
                        ok, msg = add_prerequisite_edge(src, tgt, note)
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
            with col_del:
                if edges:
                    with st.form("del_concept_edge_form"):
                        st.markdown("**Remove Prerequisite Link**")
                        options = [f"{e['source_topic']} -> {e['target_topic']}" for e in edges]
                        pick = st.selectbox("Select edge to remove", options)
                        if st.form_submit_button("Remove Selected Link"):
                            s, t = pick.split(" -> ", 1)
                            remove_prerequisite_edge(s, t)
                            st.success(f"Removed `{pick}`.")
                            st.rerun()

    # 4. Preserved Knowledge Base Page
    with tabs[3]:
        page_kb.render(stats, clear_stats_cache)

    # 5. Preserved RAG Evaluation Page
    with tabs[4]:
        page_evaluation.render()

    # 6. Preserved Settings Page
    with tabs[5]:
        page_settings.render()
