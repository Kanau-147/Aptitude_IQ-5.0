"""Personalized Learning Path & Intelligent Spaced-Repetition Revision Scheduler (Feature 4)."""
from __future__ import annotations

import streamlit as st

from core.concept_graph import generate_learning_path
from core.revision_scheduler import (
    build_revision_drill,
    submit_revision_drill,
    sync_revision_schedule,
)
from core.student_db import log_learning_activity
from core.ui_theme import render_page_header


def _render_revision_tab(student_id: str) -> None:
    st.subheader("Forgetting-Curve Revision Queue & 5-Question Drills")
    st.caption(
        "Prioritizes topics with decaying memory retention, repeated mistakes, or low mastery scores. "
        "Completing 5-question drills updates your spaced-repetition intervals in SQLite."
    )

    queue = sync_revision_schedule(student_id)
    due_cnt = sum(1 for item in queue if item["revision_status"] == "due")
    upcoming_cnt = sum(1 for item in queue if item["revision_status"] == "upcoming")
    avg_ret = round(sum(item["retention_pct"] for item in queue) / len(queue), 1) if queue else 0.0

    r1, r2, r3 = st.columns(3)
    r1.metric("Due for Revision Now", str(due_cnt))
    r2.metric("Upcoming Topics", str(upcoming_cnt))
    r3.metric("Avg Est. Retention", f"{avg_ret:.1f}%")

    if queue:
        st.dataframe(
            [
                {
                    "Status": item["revision_status"].upper(),
                    "Topic": item["topic"],
                    "Subject": item["subject"],
                    "Est. Retention (%)": item["retention_pct"],
                    "Urgency (0-100)": item["urgency_score"],
                    "Mastery": item["mastery_score"],
                    "Mistakes": item["mistake_count"],
                    "Interval (days)": item["interval_days"],
                    "Scheduled": item["scheduled_date"],
                }
                for item in queue
            ],
            hide_index=True,
            use_container_width=True,
        )

    st.divider()
    st.subheader("Quick 5-Question Revision Drill")
    topic_choices = ["Prioritized Weak/Due Mix"] + [item["topic"] for item in queue]
    chosen_topic = st.selectbox("Focus Topic for Drill", topic_choices, key="rev_drill_topic")

    if st.button("Start 5-Question Revision Drill", type="primary", key="start_rev_drill"):
        target_t = None if chosen_topic == "Prioritized Weak/Due Mix" else chosen_topic
        drill_qs = build_revision_drill(student_id, topic=target_t, count=5)
        st.session_state["active_rev_drill"] = drill_qs
        st.session_state.pop("last_rev_drill_result", None)
        st.rerun()

    drill_qs = st.session_state.get("active_rev_drill")
    if drill_qs:
        with st.form("revision_drill_form"):
            responses = []
            for idx, q in enumerate(drill_qs, start=1):
                st.markdown(f"**Q{idx} ({q['topic']} · {q['difficulty']})**: {q['question']}")
                if q.get("question_type") == "mcq" and q.get("options"):
                    ans = st.radio(
                        f"Select answer for Q{idx}",
                        q["options"],
                        index=None,
                        key=f"rev_q_{q['id']}_{idx}",
                    ) or ""
                else:
                    ans = st.text_input(f"Answer for Q{idx}", key=f"rev_q_{q['id']}_{idx}")
                responses.append({"question_item": q, "student_answer": ans, "time_taken_s": 30.0})

            if st.form_submit_button("Submit 5-Question Revision Drill", type="primary"):
                result = submit_revision_drill(student_id, responses)
                st.session_state["last_rev_drill_result"] = result
                st.session_state.pop("active_rev_drill", None)
                st.rerun()

    last_res = st.session_state.get("last_rev_drill_result")
    if last_res:
        st.success(
            f"Revision Drill Completed: **{last_res['correct_count']}/{last_res['total_questions']}** "
            f"({last_res['score_pct']:.1f}%)"
        )
        if last_res.get("topic_updates"):
            st.markdown("**Updated Spaced-Repetition Intervals:**")
            st.dataframe(last_res["topic_updates"], hide_index=True, use_container_width=True)
        for idx, fb in enumerate(last_res.get("item_feedback", []), start=1):
            icon = "✅" if fb["is_correct"] else "❌"
            st.markdown(
                f"{icon} **Q{idx} ({fb['topic']})** — Your answer: `{fb['student_answer'] or 'Blank'}` · "
                f"Verified: `{fb['verified_answer']}`"
            )
            if not fb["is_correct"] and fb.get("mistake_category"):
                st.caption(f"{fb['mistake_category']}: {fb.get('why_it_went_wrong', '')}")


def render(student_id: str, navigate) -> None:
    render_page_header(
        "Personalized Learning Path & Revision Scheduler",
        "Prerequisite-ordered study roadmap combined with a forgetting-curve revision queue and 5-question recall drills.",
        eyebrow="Adaptive Study Plan",
    )

    tab_path, tab_rev = st.tabs(["Adaptive Concept Roadmap", "Revision Scheduler & 5-Question Drill"])

    with tab_path:
        plan = generate_learning_path(student_id)
        weak = plan["weak_topics"]
        steps = plan["steps"]

        c1, c2, c3 = st.columns(3)
        c1.metric("Weak Topics Detected", str(len(weak)))
        c2.metric("Planned Learning Steps", str(len(steps)))
        c3.metric("Completed Sub-Skill Activities", str(plan["completed_activities_count"]))

        if weak:
            st.warning("Priority Weak Topics: **" + ", ".join(weak) + "**")
        else:
            st.success("No weak topics flagged yet — showing foundational progression from the Concept Dependency Graph.")

        if not steps:
            st.info("You have mastered all currently tracked topics in the dependency graph!")
        else:
            for step in steps:
                kind_label = {
                    "prerequisite_foundation": "Prerequisite Foundation First",
                    "weak_topic_remediation": "Weak Topic Remediation",
                    "advancement": "Next Recommended Topic",
                }.get(step.step_kind, "Recommended Step")

                with st.expander(
                    f"Step {step.step_order}: {step.topic} — {kind_label} "
                    f"(Mastery {step.current_mastery:.1f}/100 · {step.current_status})",
                    expanded=(step.step_order <= 3),
                ):
                    st.markdown(f"**Why recommended:** {step.reason}")
                    st.markdown(
                        f"**Recommended Difficulty:** `{step.recommended_difficulty}` · "
                        f"**Sub-skills completed:** {step.completed_subskills} / {len(step.subskills)}"
                    )
                    if step.dominant_mistake:
                        st.caption(f"Most frequent mistake in this topic: {step.dominant_mistake}")

                    st.markdown("**Sub-Skill Progression Checklist:**")
                    for idx, sub in enumerate(step.subskills):
                        col_txt, col_btn = st.columns([4, 1.2])
                        col_txt.write(sub)
                        if col_btn.button("Mark Done", key=f"done_{step.step_order}_{idx}_{step.topic}"):
                            log_learning_activity(
                                student_id,
                                topic=step.topic,
                                subtopic=sub,
                                activity_type="subskill_practice",
                                title=sub,
                                status="completed",
                            )
                            st.success(f"Logged completion: {sub}")
                            st.rerun()

                    if st.button(f"Practice {step.topic} Now", key=f"go_prac_{step.step_order}_{step.topic}", type="primary"):
                        st.session_state["practice_topic_select"] = step.topic
                        navigate("Practice & Quiz")

    with tab_rev:
        _render_revision_tab(student_id)
