"""My Learning Dashboard page: Student Profile, Exam Readiness Intelligence, Topic Mastery, and Activity Log."""
from __future__ import annotations

import streamlit as st

from core.adaptive import MASTERY_DISCLAIMER
from core.readiness import compute_exam_readiness
from core.student_db import (
    create_or_get_student,
    get_learning_activities,
    get_student,
    get_student_assessments,
    get_student_attempts,
    get_student_mastery_map,
    list_students,
    update_student_goal,
)
from core.ui_theme import render_empty_state, render_page_header, render_readiness_hero


def render(student_id: str, navigate) -> None:
    render_page_header(
        "My Learning Dashboard",
        "Private learner workspace showing your Exam Readiness score, topic mastery progress, weak-area plan, and completed activities.",
        eyebrow="Student Workspace",
    )

    profile = get_student(student_id) or create_or_get_student(student_id)
    profiles = list_students()

    col_prof, col_goal = st.columns([1.2, 1.8])
    with col_prof:
        st.subheader("Active Learner Profile")
        st.write(f"**ID:** `{profile['student_id']}` · **Label:** {profile['display_name']}")
        with st.expander("Switch or Create Local Profile"):
            labels = {p["student_id"]: f"{p['display_name']} ({p['student_id']})" for p in profiles}
            chosen = st.selectbox(
                "Existing profiles",
                list(labels.keys()),
                index=list(labels.keys()).index(profile["student_id"]) if profile["student_id"] in labels else 0,
                format_func=lambda k: labels[k],
            )
            if chosen != st.session_state.get("student_id") and st.button("Switch Profile"):
                st.session_state.student_id = chosen
                st.rerun()

            with st.form("create_student_form"):
                new_id = st.text_input("New Learner ID (non-PII, e.g. learner-02)")
                new_name = st.text_input("Display Label (e.g. Semester 7 Student)")
                new_goal = st.text_input("Learning Goal", value="Placement Aptitude Readiness")
                if st.form_submit_button("Create & Switch"):
                    try:
                        created = create_or_get_student(new_id, new_name, new_goal)
                        st.session_state.student_id = created["student_id"]
                        st.success(f"Switched to profile `{created['student_id']}`.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with col_goal:
        st.subheader("Learning Goal")
        with st.form("goal_update_form"):
            goal_val = st.text_input("Current Focus Goal", value=profile.get("current_goal", ""))
            if st.form_submit_button("Update Goal"):
                update_student_goal(student_id, goal_val)
                st.success("Learning goal updated.")
                st.rerun()

    attempts = get_student_attempts(student_id)
    mastery_map = get_student_mastery_map(student_id)
    assessments = get_student_assessments(student_id)
    activities = get_learning_activities(student_id)
    readiness = compute_exam_readiness(student_id)

    st.divider()
    total_q = len(attempts)
    correct_q = sum(1 for a in attempts if a["is_correct"])
    acc_pct = (correct_q / total_q * 100.0) if total_q else 0.0
    proficient_cnt = sum(1 for m in mastery_map.values() if m["status"] == "Proficient")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Exam Readiness", f"{readiness['readiness_score']:.1f}/100", help=readiness["readiness_tier"])
    m2.metric("Questions Attempted", str(total_q))
    m3.metric("Overall Accuracy", f"{acc_pct:.1f}%" if total_q else "—")
    m4.metric("Topics Practiced", str(len(mastery_map)))
    m5.metric("Proficient Topics", str(proficient_cnt))

    # Feature 5: Exam Readiness Intelligence Panel
    render_readiness_hero(
        readiness["readiness_score"],
        readiness["readiness_tier"],
        readiness["disclaimer"],
    )
    with st.expander(
        "View Readiness Breakdown & Weak-Area Action Plan",
        expanded=True,
    ):
        c_comp, c_plan = st.columns([1.2, 1.3])
        with c_comp:
            st.markdown("**5-Pillar Readiness Breakdown**")
            st.dataframe(
                [
                    {
                        "Component": c["name"],
                        "Weight": f"{c['weight_pct']}%",
                        "Score": f"{c['score']:.1f}",
                        "Evidence": c["detail"],
                    }
                    for c in readiness["components"]
                ],
                hide_index=True,
                use_container_width=True,
            )
        with c_plan:
            st.markdown("**Weak-Area Action Plan**")
            for idx, item in enumerate(readiness["weak_area_action_plan"]):
                st.markdown(f"- **[{item['priority']}] {item['area']}:** {item['recommendation']}")
                if item.get("topic") and st.button(
                    f"Practice {item['topic']}",
                    key=f"act_plan_{idx}_{item['topic']}",
                ):
                    st.session_state["practice_topic_select"] = item["topic"]
                    navigate("Practice & Quiz")

        nav1, nav2, nav3 = st.columns(3)
        if nav1.button("Practice & Quiz", use_container_width=True):
            navigate("Practice & Quiz")
        if nav2.button("Take Timed Mock Exam", use_container_width=True):
            navigate("Timed Mock Exam")
        if nav3.button("Open Revision Scheduler", use_container_width=True):
            navigate("Personalized Learning Path")

    st.subheader("Topic Mastery Breakdown")
    st.caption(MASTERY_DISCLAIMER)
    if not mastery_map:
        render_empty_state(
            "No Topic Mastery Recorded Yet",
            "Complete a few questions in Practice & Quiz or take a Timed Mock Exam to unlock topic-by-topic mastery tracking.",
            hint="Use the quick action buttons above to start practicing.",
        )
    else:
        rows = []
        for t, m in mastery_map.items():
            rows.append(
                {
                    "Topic": t,
                    "Mastery (0-100)": m["mastery_score"],
                    "Status": m["status"],
                    "Adaptive Difficulty": m["current_difficulty"],
                    "Correct / Attempts": f"{m['correct_count']} / {m['attempts_count']}",
                    "Current Streak": m["recent_streak"],
                }
            )
        st.dataframe(rows, hide_index=True, use_container_width=True)

    c_act, c_assess = st.columns(2)
    with c_act:
        st.subheader("Completed Learning Activities")
        if activities:
            st.dataframe(
                [
                    {
                        "Topic": a["topic"],
                        "Activity": a["subtopic"] or a["title"],
                        "Status": a["status"],
                        "Completed": a["completed_at"] or "—",
                    }
                    for a in activities[:15]
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.caption("Mark sub-skills complete or run revision drills on **Personalized Learning Path** to log progress here.")

    with c_assess:
        st.subheader("Pre-Test & Post-Test Snapshots")
        if assessments:
            st.dataframe(
                [
                    {
                        "Type": a["assessment_type"].upper(),
                        "Score": f"{a['score_pct']:.1f}%",
                        "Correct": f"{a['correct_count']}/{a['total_questions']}",
                        "Weak Topics": ", ".join(a["weak_topics"]) or "None",
                        "Date": a["created_at"],
                    }
                    for a in assessments[:10]
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.caption("No diagnostic Pre-Test or Post-Test submitted yet.")

    if attempts:
        with st.expander(f"Recent Attempts ({min(20, len(attempts))} of {len(attempts)})"):
            st.dataframe(
                [
                    {
                        "Topic": a["topic"],
                        "Difficulty": a["difficulty"],
                        "Your Answer": a["selected_answer"],
                        "Verified": a["verified_answer"],
                        "Correct": "Yes" if a["is_correct"] else "No",
                        "Mistake": a["mistake_category"] or "—",
                        "Certainty": a["mistake_confidence"] or "—",
                        "Time (s)": a["time_taken_s"],
                        "When": a["created_at"],
                    }
                    for a in attempts[:20]
                ],
                hide_index=True,
                use_container_width=True,
            )
