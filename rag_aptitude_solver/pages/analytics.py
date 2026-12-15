"""Learning Analytics page: Readiness Intelligence, Plotly charts, mastery progression, mistake stats, and Pre/Post-Test comparison."""
from __future__ import annotations

from collections import Counter, defaultdict

import streamlit as st

from core.assessment import (
    compare_pre_post_tests,
    export_comparison_csv,
    export_comparison_json,
)
from core.readiness import compute_exam_readiness
from core.student_db import get_student_attempts, get_student_mastery_map, list_exam_sessions
from core.ui_theme import render_empty_state, render_page_header


def render(student_id: str) -> None:
    render_page_header(
        "Learning Analytics & Exam Readiness",
        "Track accuracy trends, 0–100 Exam Readiness Intelligence, difficulty breakdown, mistake patterns, and Pre/Post-Test improvements.",
        eyebrow="Performance Insights",
    )

    attempts = get_student_attempts(student_id)
    mastery_map = get_student_mastery_map(student_id)
    comparison = compare_pre_post_tests(student_id)
    readiness = compute_exam_readiness(student_id)
    mock_history = list_exam_sessions(student_id)

    if not attempts and not mock_history:
        render_empty_state(
            "No Analytics Data Recorded Yet",
            "Complete an Adaptive Practice session, a Timed Mock Exam, or a Pre-Test Diagnostic to populate your performance charts.",
        )
        return

    try:
        import plotly.express as px  # type: ignore
        has_plotly = True
    except ImportError:
        has_plotly = False

    total = len(attempts)
    correct = sum(1 for a in attempts if a["is_correct"])
    avg_time = (sum(float(a["time_taken_s"]) for a in attempts) / total) if total else 0.0
    overall_acc = (correct / total) * 100.0 if total else 0.0

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Exam Readiness", f"{readiness['readiness_score']:.1f}/100", help=readiness["readiness_tier"])
    m2.metric("Overall Accuracy", f"{overall_acc:.1f}%" if total else "—")
    m3.metric("Total Attempts", str(total))
    m4.metric("Avg Solving Time", f"{avg_time:.1f}s")
    weakest = min(mastery_map.items(), key=lambda kv: kv[1]["mastery_score"])[0] if mastery_map else "—"
    m5.metric("Lowest Mastery Topic", weakest)

    # Feature 5: Exam Readiness Intelligence Charts
    st.subheader(f"Exam Readiness Intelligence — {readiness['readiness_tier']}")
    r_left, r_right = st.columns(2)
    with r_left:
        comp_rows = [
            {"Component": c["name"], "Score (0-100)": c["score"], "Weight (%)": c["weight_pct"], "Detail": c["detail"]}
            for c in readiness["components"]
        ]
        if has_plotly:
            fig_r = px.bar(comp_rows, x="Score (0-100)", y="Component", orientation="h", height=300, range_x=[0, 100])
            st.plotly_chart(fig_r, use_container_width=True)
        else:
            st.dataframe(comp_rows, hide_index=True, use_container_width=True)

    with r_right:
        st.markdown("**Curriculum Subject Coverage (4 Core Subjects)**")
        st.dataframe(readiness["subject_breakdown"], hide_index=True, use_container_width=True)

    if not attempts:
        return

    # Topic-wise accuracy & mastery
    topic_tot: dict[str, int] = defaultdict(int)
    topic_ok: dict[str, int] = defaultdict(int)
    for a in attempts:
        topic_tot[a["topic"]] += 1
        topic_ok[a["topic"]] += int(bool(a["is_correct"]))

    topic_rows = [
        {
            "Topic": t,
            "Accuracy (%)": round((topic_ok[t] / cnt) * 100.0, 1),
            "Mastery Score": float(mastery_map.get(t, {}).get("mastery_score", 0.0)),
            "Attempts": cnt,
        }
        for t, cnt in sorted(topic_tot.items())
    ]

    # Difficulty breakdown
    diff_tot: dict[str, int] = defaultdict(int)
    diff_ok: dict[str, int] = defaultdict(int)
    for a in attempts:
        diff_tot[a["difficulty"]] += 1
        diff_ok[a["difficulty"]] += int(bool(a["is_correct"]))
    diff_rows = [
        {
            "Difficulty": d,
            "Accuracy (%)": round((diff_ok[d] / diff_tot[d]) * 100.0, 1) if diff_tot[d] else 0.0,
            "Attempts": diff_tot[d],
        }
        for d in ("Easy", "Medium", "Hard")
        if diff_tot.get(d, 0) > 0
    ]

    # Mistake frequency
    mistakes = Counter(a["mistake_category"] for a in attempts if not a["is_correct"] and a["mistake_category"])
    mistake_rows = [{"Category": k, "Count": v} for k, v in mistakes.most_common()]

    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Topic-Wise Accuracy & Mastery")
        if has_plotly and topic_rows:
            fig = px.bar(
                topic_rows,
                x="Topic",
                y=["Accuracy (%)", "Mastery Score"],
                barmode="group",
                height=340,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.dataframe(topic_rows, hide_index=True, use_container_width=True)

    with c_right:
        st.subheader("Difficulty-Wise Accuracy")
        if has_plotly and diff_rows:
            fig_d = px.bar(diff_rows, x="Difficulty", y="Accuracy (%)", text="Attempts", height=340)
            st.plotly_chart(fig_d, use_container_width=True)
        else:
            st.dataframe(diff_rows, hide_index=True, use_container_width=True)

    c_m, c_trend = st.columns(2)
    with c_m:
        st.subheader("Mistake Category Distribution")
        if mistake_rows:
            if has_plotly:
                fig_m = px.bar(mistake_rows, x="Count", y="Category", orientation="h", height=320)
                st.plotly_chart(fig_m, use_container_width=True)
            else:
                st.dataframe(mistake_rows, hide_index=True, use_container_width=True)
        else:
            st.caption("No mistakes recorded yet.")

    with c_trend:
        st.subheader("Cumulative Accuracy Trend")
        chrono = list(reversed(attempts))
        cum_rows = []
        running_ok = 0
        for idx, a in enumerate(chrono, start=1):
            running_ok += int(bool(a["is_correct"]))
            cum_rows.append(
                {
                    "Attempt #": idx,
                    "Cumulative Accuracy (%)": round((running_ok / idx) * 100.0, 1),
                    "Solving Time (s)": float(a["time_taken_s"]),
                }
            )
        if has_plotly and cum_rows:
            fig_t = px.line(cum_rows, x="Attempt #", y="Cumulative Accuracy (%)", markers=True, height=320)
            st.plotly_chart(fig_t, use_container_width=True)
        else:
            st.dataframe(cum_rows, hide_index=True, use_container_width=True)

    st.divider()
    st.subheader("Measured Pre-Test vs Post-Test Comparison")
    if not comparison.get("has_both"):
        st.info(comparison.get("message", "Complete both a Pre-Test and Post-Test to compare scores."))
    else:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Pre-Test Score", f"{comparison['pre_score_pct']:.1f}%")
        k2.metric(
            "Post-Test Score",
            f"{comparison['post_score_pct']:.1f}%",
            delta=f"{comparison['score_delta_pct']:+.1f}%",
        )
        k3.metric(
            "Avg Time / Q (Post)",
            f"{comparison['avg_time_post_s']:.1f}s",
            delta=f"{comparison['time_delta_s']:+.1f}s",
            delta_color="inverse",
        )
        k4.metric(
            "Errors (Pre -> Post)",
            f"{comparison['mistakes_pre']} -> {comparison['mistakes_post']}",
            delta=f"{-comparison['mistake_reduction']:+d}",
            delta_color="inverse",
        )

        st.dataframe(comparison["topic_comparison"], hide_index=True, use_container_width=True)
        d1, d2 = st.columns(2)
        d1.download_button(
            "Download Pre/Post Comparison (CSV)",
            data=export_comparison_csv(comparison).encode("utf-8"),
            file_name=f"{student_id}_pre_post_comparison.csv",
            mime="text/csv",
            use_container_width=True,
        )
        d2.download_button(
            "Download Pre/Post Comparison (JSON)",
            data=export_comparison_json(comparison).encode("utf-8"),
            file_name=f"{student_id}_pre_post_comparison.json",
            mime="application/json",
            use_container_width=True,
        )
