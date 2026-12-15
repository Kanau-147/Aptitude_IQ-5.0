"""Knowledge Base Management & Admin page."""
from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from core import config
from core.ingest import SUPPORTED, ingest_file, ingest_folder
from core.security import validate_uploaded_file, verify_admin_password
from core.topics import (
    build_catalog,
    categories,
    delete_source,
    load_catalog,
    load_verification_registry,
    set_note_verification,
)


def _admin_gate() -> bool:
    """Protect KB modifications behind ADMIN_PASSWORD; fail closed when unset."""
    s = config.load_settings()
    if not s.admin_password:
        st.warning(
            "Administrative modifications (upload, re-index, delete, verification changes) are DISABLED "
            "because `ADMIN_PASSWORD` is not configured in `.env`. Set `ADMIN_PASSWORD` and restart to enable."
        )
        return False

    if st.session_state.get("admin_authenticated"):
        col_msg, col_btn = st.columns([4, 1])
        col_msg.success("Administrator session unlocked.")
        if col_btn.button("Log out", use_container_width=True):
            st.session_state.admin_authenticated = False
            st.rerun()
        return True

    with st.form("admin_login_form"):
        pw = st.text_input("Administrator password", type="password")
        submitted = st.form_submit_button("Unlock Admin Controls")
        if submitted:
            ok, msg = verify_admin_password(pw, s.admin_password)
            if ok:
                st.session_state.admin_authenticated = True
                st.rerun()
            else:
                st.error(msg)
    return False


def render(stats: dict, clear_stats_cache) -> None:
    st.header("Knowledge Base Management")
    st.caption(
        "Pipeline: Extract (pypdf + RapidOCR for scanned PDFs) → Clean & Normalize → Chunk → Embed (all-mpnet-base-v2) → Index in Pinecone."
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Connection", "Connected" if stats.get("ok") else "Unavailable")
    c2.metric("Vectors in Namespace", f"{stats.get('namespace_vectors', 0):,}" if stats.get("ok") else "—")
    c3.metric("Embedding Dimension", f"{stats.get('dimension', config.EMBED_DIM)}-d")
    c4.metric("Chunk Size / Overlap", f"{config.CHUNK_SIZE} / {config.CHUNK_OVERLAP}")
    st.caption(f"Index: `{config.PINECONE_INDEX}` · Namespace: `{config.PINECONE_NAMESPACE}`")

    catalog = load_catalog()
    with st.expander(
        f"Database Catalogue & Topic Counts ({catalog['total']:,} vectors at last scan)"
        if catalog
        else "Database Catalogue (click Rescan to inspect Pinecone)",
        expanded=False,
    ):
        if catalog:
            cats = categories(catalog)
            st.dataframe(
                [{"Topic / Category": k, "Vector Count": v} for k, v in cats.items()],
                hide_index=True,
                use_container_width=True,
                height=300,
            )
        if st.button("Rescan Database Catalogue"):
            with st.spinner("Scanning Pinecone metadata..."):
                try:
                    build_catalog()
                    st.success("Catalogue updated.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Catalogue scan failed: {exc}")

    st.divider()
    unlocked = _admin_gate()

    st.subheader("1. Curated Markdown Knowledge Base & Teacher Verification")
    files = sorted(f for f in config.KB_DIR.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED)
    registry = load_verification_registry()

    rows = []
    for f in files:
        reg = registry.get(f.name, {})
        rows.append(
            {
                "Subject Folder": f.parent.name,
                "File": f.name,
                "Status": "Teacher-Verified" if reg.get("verified") else "Unverified Draft",
                "Reviewer": reg.get("reviewer") or "—",
                "Reviewed At": reg.get("reviewed_at") or "—",
            }
        )
    st.dataframe(rows, hide_index=True, use_container_width=True, height=260)

    if unlocked:
        col_reidx, col_ver = st.columns(2)
        with col_reidx:
            if st.button(f"Re-index All {len(files)} Knowledge-Base Files", type="primary", use_container_width=True):
                bar = st.progress(0.0, text="Starting indexing...")
                try:
                    res_list = ingest_folder(
                        config.KB_DIR,
                        progress=lambda msg, frac: bar.progress(min(frac, 1.0), text=msg),
                    )
                    clear_stats_cache()
                    st.success(f"Indexed {len(res_list)} files ({sum(r.upserted for r in res_list)} vectors).")
                except Exception as exc:
                    st.error(f"Indexing failed: {exc}")

        with col_ver:
            if files:
                target_file = st.selectbox("Select file to update teacher verification", [f.name for f in files])
                reviewer_name = st.text_input("Reviewer / Teacher name", key="reviewer_name_input")
                c_v1, c_v2 = st.columns(2)
                if c_v1.button("Mark Teacher-Verified", disabled=not reviewer_name.strip(), use_container_width=True):
                    set_note_verification(target_file, True, reviewer=reviewer_name.strip())
                    st.success(f"Marked '{target_file}' as Teacher-Verified by {reviewer_name.strip()}. Re-index to update vector metadata.")
                    st.rerun()
                if c_v2.button("Mark Unverified", use_container_width=True):
                    set_note_verification(target_file, False)
                    st.info(f"Marked '{target_file}' as Unverified Draft.")
                    st.rerun()

    st.subheader("2. Upload Additional Notes (PDF, Scanned PDF, Markdown, TXT)")
    if unlocked:
        uploads = st.file_uploader(
            f"Max {config.load_settings().max_upload_mb} MB per file",
            type=["pdf", "md", "txt"],
            accept_multiple_files=True,
        )
        subj_label = st.selectbox(
            "Subject category (strictly restricted to AptitudeIQ scope)",
            ["Quantitative Aptitude", "Logical Reasoning", "Verbal Aptitude", "Mathematics"],
            index=0,
        )
        if uploads and st.button("Process & Index Uploaded Files", type="primary"):
            for up in uploads:
                raw_bytes = up.getvalue()
                ok, safe_name, err = validate_uploaded_file(up.name, raw_bytes, SUPPORTED)
                if not ok:
                    st.error(err)
                    continue
                bar = st.progress(0.0, text=f"{safe_name}: validating...")
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp) / safe_name
                    tmp_path.write_bytes(raw_bytes)
                    try:
                        r = ingest_file(
                            tmp_path,
                            source=safe_name,
                            subject=subj_label.strip() or "uploaded",
                            progress=lambda msg, frac, n=safe_name: bar.progress(min(frac, 1.0), text=f"{n}: {msg}"),
                        )
                        st.success(
                            f"Indexed **{safe_name}** → topic `{r.topic}` · {r.pages} page(s) · "
                            f"{r.upserted} vectors (replaced {r.removed_old} old chunks)."
                        )
                        for w in r.warnings:
                            st.warning(w)
                    except Exception as exc:
                        st.error(f"{safe_name}: {exc}")
            clear_stats_cache()

    st.subheader("3. Safely Remove a Document")
    if unlocked:
        if catalog and catalog.get("sources"):
            src_names = sorted(catalog["sources"].keys())
            chosen_doc = st.selectbox(
                "Document to delete from Pinecone",
                src_names,
                format_func=lambda n: f"{n} ({catalog['sources'][n]['chunks']} chunks)",
            )
            if st.button("Delete Selected Document Vectors"):
                with st.spinner(f"Deleting all vectors for {chosen_doc}..."):
                    try:
                        deleted = delete_source(chosen_doc)
                        clear_stats_cache()
                        st.success(f"Deleted {deleted} vectors belonging to '{chosen_doc}'.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Deletion failed: {exc}")
        else:
            st.caption("Click 'Rescan Database Catalogue' above to list indexed documents.")
