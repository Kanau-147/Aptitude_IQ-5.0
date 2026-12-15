"""Question History page: persistent local single-user history with search, export, and deletion."""
from __future__ import annotations

import streamlit as st

from core.history import (
    clear_history,
    delete_history_item,
    format_solution_markdown,
    history_to_csv,
    load_history,
)
from core.ui_theme import render_empty_state


def render() -> None:
    st.header("Question History")
    st.caption(
        "Scope notice: This stores local single-user history on this computer (`data/history/history.jsonl`) "
        "and survives browser refreshes and server restarts. Multi-user account history is not enabled in local mode."
    )

    items = load_history()
    st.session_state.history = items

    if not items:
        render_empty_state(
            "No Saved Questions Yet",
            "Questions solved in the AI Tutor tab are saved automatically to your local history so you can review or export them anytime.",
        )
        return

    col_q, col_dl, col_clr = st.columns([2.2, 1, 1])
    search_term = col_q.text_input("Filter history by question or topic", placeholder="e.g. train, integral, profit")
    col_dl.download_button(
        "Export History (CSV)",
        data=history_to_csv(items).encode("utf-8"),
        file_name="question_history.csv",
        mime="text/csv",
        use_container_width=True,
    )
    if col_clr.button("Clear All History", use_container_width=True):
        clear_history()
        st.session_state.history = []
        st.success("All local question history cleared.")
        st.rerun()

    filtered = [
        item
        for item in reversed(items)
        if not search_term.strip()
        or search_term.lower() in item["question"].lower()
        or search_term.lower() in (item["result"].detected_topic or "").lower()
    ]

    st.caption(f"Showing {len(filtered)} of {len(items)} saved entries.")
    for item in filtered:
        r = item["result"]
        topics = ", ".join(sorted({s.topic for s in r.sources})) or r.detected_topic or "General"
        title = f"{item.get('time', '')} · {item['question'][:90]}"
        with st.expander(title):
            st.markdown(
                f"**Final Answer:** {r.final_answer or r.status}  \n"
                f"**Confidence:** {r.confidence or 'N/A'} · **Topics:** {topics} · **Time:** {r.total_ms / 1000:.2f}s"
            )
            if r.solution:
                st.markdown(r.solution)
            elif r.message:
                st.info(r.message)

            c_dl, c_del = st.columns([1, 1])
            c_dl.download_button(
                "Download Solution (.md)",
                data=format_solution_markdown(item["question"], r, item.get("time", "")).encode("utf-8"),
                file_name=f"solution_{item['id']}.md",
                mime="text/markdown",
                key=f"dl_hist_{item['id']}",
            )
            if c_del.button("Delete Entry", key=f"del_hist_{item['id']}"):
                delete_history_item(item["id"])
                st.session_state.history = load_history()
                st.rerun()
