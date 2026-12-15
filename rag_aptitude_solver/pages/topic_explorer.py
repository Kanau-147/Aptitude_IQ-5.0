"""Topic Explorer page: Concept Dependency Graph visualization, prerequisite inspector, and KB study notes."""
from __future__ import annotations

import streamlit as st

from core import config
from core.concept_graph import (
    build_concept_graph,
    build_concept_graph_dot,
    get_subskill_roadmap,
)
from core.student_db import get_student_mastery_map, list_concept_edges
from core.ui_theme import render_page_header


def _render_plotly_dag(graph, mastery_map: dict) -> bool:
    try:
        import plotly.graph_objects as go  # type: ignore
    except ImportError:
        return False

    topo = graph.topological_order()
    if not topo:
        return False

    # Assign horizontal layer (longest path from roots)
    layer: dict[str, int] = {}
    for n in topo:
        preds = graph.direct_prerequisites(n)
        layer[n] = (max((layer.get(p, 0) for p in preds), default=-1) + 1)

    by_layer: dict[int, list[str]] = {}
    for n in topo:
        by_layer.setdefault(layer[n], []).append(n)

    pos: dict[str, tuple[float, float]] = {}
    for lx, nodes in by_layer.items():
        count = len(nodes)
        for idx, n in enumerate(nodes):
            y = (idx - (count - 1) / 2.0) * 1.4
            pos[n] = (float(lx) * 2.2, y)

    edge_x: list[float | None] = []
    edge_y: list[float | None] = []
    for e in graph.edges:
        s, t = e["source_topic"], e["target_topic"]
        if s in pos and t in pos:
            x0, y0 = pos[s]
            x1, y1 = pos[t]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=edge_x,
            y=edge_y,
            mode="lines",
            line=dict(width=1.5, color="#94A3B8"),
            hoverinfo="none",
            showlegend=False,
        )
    )

    node_x = [pos[n][0] for n in topo]
    node_y = [pos[n][1] for n in topo]
    colors = []
    hover = []
    for n in topo:
        m = mastery_map.get(n)
        score = float(m["mastery_score"]) if m else 0.0
        status = m["status"] if m else "Not started"
        if status == "Proficient":
            colors.append("#059669")
        elif status == "Improving":
            colors.append("#2563EB")
        elif status == "Learning":
            colors.append("#D97706")
        else:
            colors.append("#64748B")
        hover.append(f"{n}<br>Mastery: {score:.1f}/100 ({status})")

    fig.add_trace(
        go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers+text",
            text=topo,
            textposition="top center",
            hovertext=hover,
            hoverinfo="text",
            marker=dict(size=18, color=colors, line=dict(width=1.5, color="#FFFFFF")),
            showlegend=False,
        )
    )
    fig.update_layout(
        title="Concept Dependency Graph (Foundations -> Advanced Topics)",
        height=440,
        margin=dict(l=20, r=20, t=45, b=20),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    st.plotly_chart(fig, use_container_width=True)
    return True


def render(student_id: str) -> None:
    render_page_header(
        "Topic Explorer & Study Notes",
        "Explore prerequisite relationships across Aptitude, Reasoning, Verbal, and Mathematics and browse curated study notes.",
        eyebrow="Concept Map & Notes",
    )

    graph = build_concept_graph()
    mastery_map = get_student_mastery_map(student_id)
    edges = list_concept_edges()

    rendered_plotly = _render_plotly_dag(graph, mastery_map)
    if not rendered_plotly:
        st.graphviz_chart(build_concept_graph_dot(), use_container_width=True)

    all_topics = graph.topological_order()
    if all_topics:
        selected_topic = st.selectbox("Inspect Topic Dependencies & Sub-Skills", all_topics)
        c1, c2, c3 = st.columns(3)
        prereqs = graph.ancestors(selected_topic)
        unlocks = graph.descendants(selected_topic)
        m = mastery_map.get(selected_topic, {})
        c1.metric("Current Mastery", f"{m.get('mastery_score', 0.0):.1f}/100" if m else "Not started")
        c2.metric("Prerequisites", str(len(prereqs)))
        c3.metric("Unlocked Topics", str(len(unlocks)))

        col_p, col_u, col_s = st.columns(3)
        with col_p:
            st.markdown("**Prerequisites (Study First)**")
            if prereqs:
                for p in prereqs:
                    pm = mastery_map.get(p)
                    tag = f" ({pm['mastery_score']:.0f}/100)" if pm else " (Not started)"
                    st.write(f"- {p}{tag}")
            else:
                st.caption("Root foundation topic.")
        with col_u:
            st.markdown("**Unlocks / Dependent Topics**")
            if unlocks:
                for u in unlocks:
                    st.write(f"- {u}")
            else:
                st.caption("Terminal topic in current graph.")
        with col_s:
            st.markdown("**Sub-Skill Progression**")
            for step in get_subskill_roadmap(selected_topic):
                st.write(step)

    with st.expander(f"All Concept Edges ({len(edges)})"):
        st.dataframe(
            [
                {
                    "Prerequisite": e["source_topic"],
                    "Dependent Topic": e["target_topic"],
                    "Explanation": e["relationship_note"],
                }
                for e in edges
            ],
            hide_index=True,
            use_container_width=True,
        )

    st.subheader("Browse Local Curated Knowledge Base Notes")
    md_files = sorted(config.KB_DIR.rglob("*.md"))
    if md_files:
        chosen_file = st.selectbox(
            "Select study note file",
            md_files,
            format_func=lambda p: f"{p.parent.name} / {p.name}",
        )
        if chosen_file:
            with st.expander(f"Preview: {chosen_file.name}", expanded=True):
                st.markdown(chosen_file.read_text(encoding="utf-8")[:6000])
