"""Home / Curriculum Overview page for AptitudeIQ."""
from __future__ import annotations

import streamlit as st

from core import config
from core.ingest import SUPPORTED
from core.topics import load_catalog, load_verification_registry
from core.ui_theme import render_subject_cards


def render(stats: dict, go_to_page) -> None:
    st.subheader("Core Curriculum (4 Approved Subjects)")
    st.caption(
        "Every lesson, practice item, mock exam, and AI-solved answer stays strictly inside these four areas."
    )
    render_subject_cards()

    col_left, col_right = st.columns([1.3, 1.0])
    with col_left:
        st.subheader("How AptitudeIQ Works")
        st.markdown(
            """
            1. **Ask or Upload** — Type any question, try **Socratic Hints** step by step, or scan a clear image/PDF.
            2. **Hybrid Knowledge Retrieval** — Matches your question with curated notes and verified formulas in Pinecone (`768-d cosine` + keyword re-ranking).
            3. **Verified Calculations** — Arithmetic and algebra/calculus steps are checked by Python's AST calculator and SymPy.
            4. **Adaptive Practice & Readiness** — Practice adjusts difficulty smoothly, classifies mistakes into 8 categories, and builds your Exam Readiness score.
            """
        )

    with col_right:
        st.subheader("Knowledge Base Status")
        note_files = list(config.KB_DIR.rglob("*"))
        curated_count = sum(1 for f in note_files if f.is_file() and f.suffix.lower() in SUPPORTED)
        registry = load_verification_registry()
        verified_count = sum(1 for v in registry.values() if v.get("verified"))

        m1, m2 = st.columns(2)
        m1.metric("Study Note Files", str(curated_count))
        m2.metric("Teacher-Verified", f"{verified_count} / {curated_count}")
        m3, m4 = st.columns(2)
        m3.metric("Indexed Vectors", f"{stats.get('namespace_vectors', 0):,}" if stats.get("ok") else "Offline")
        m4.metric("Vector Dimension", f"{stats.get('dimension', config.EMBED_DIM)}-d")

        if st.button("Open Topic Explorer & Study Notes", type="primary", use_container_width=True):
            go_to_page("Topic Explorer")

    catalog = load_catalog()
    if catalog:
        with st.expander("Knowledge Base Inventory Snapshot"):
            st.write(
                f"Last scanned: `{catalog.get('updated_at', 'N/A')}` · "
                f"Curated chunks: **{catalog.get('curated_chunks', 0):,}** · "
                f"Question-bank reference records: **{catalog.get('question_bank_records', 0):,}**"
            )
