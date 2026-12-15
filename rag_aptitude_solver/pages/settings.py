"""Settings & System Information page: multi-LLM switcher, connectivity checks, tunable retrieval params, and setup guide."""
from __future__ import annotations

import os
import streamlit as st

from core import config
from core.clients import (
    get_llm_providers_status,
    set_active_llm_provider,
    test_groq_connection,
    test_llm_provider_connection,
    test_pinecone_connection,
)


def render() -> None:
    st.header("Settings & Multi-LLM Provider Manager")
    st.caption(
        "Connect multiple free LLM providers (Groq, Google Gemini, OpenRouter, Mistral), test connectivity, and configure auto-failover."
    )

    cfg_status = config.get_config_status()
    providers = get_llm_providers_status()

    st.subheader("1. Configuration Readiness (Secrets Redacted)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pinecone Credentials", "Configured" if cfg_status["pinecone_configured"] else "Missing")
    c2.metric("Active LLM Provider", str(cfg_status["active_llm_provider"]).title())
    c3.metric("Configured Free LLMs", f"{len(cfg_status['configured_llm_providers'])} / {len(providers)}")
    c4.metric("Admin Lock", "Enabled" if cfg_status["admin_configured"] else "Mutations Disabled")

    if cfg_status["missing"]:
        st.warning("Pending configuration in `.env`: " + ", ".join(cfg_status["missing"]))

    st.subheader("2. Free Multi-LLM Providers (Auto-Failover & Instant Switcher)")
    auto_failover = st.checkbox(
        "Automatically fail over to another configured free LLM when rate/daily quota limits are reached",
        value=bool(cfg_status["auto_llm_failover"]),
        key="settings_auto_failover",
    )
    if auto_failover != bool(cfg_status["auto_llm_failover"]):
        os.environ["AUTO_LLM_FAILOVER"] = "true" if auto_failover else "false"

    for p in providers:
        status_badge = (
            "Ready"
            if p["status"] == "ready"
            else (f"Rate Limited ({p['cooldown_remaining_s']}s)" if p["status"] == "rate_limited" else p["status"].replace("_", " ").title())
        )
        header_tag = f"**{p['label']}** — `{status_badge}`" + (" (Active)" if p["is_active"] else "")
        with st.expander(header_tag, expanded=p["is_active"] or p["configured"]):
            st.caption(f"{p['free_tier_note']} · Get free key: {p['signup_url']}")
            col_m, col_k = st.columns([1.2, 1.3])
            models = list(p["models"])
            sel_model = col_m.selectbox(
                "Model",
                models,
                index=models.index(p["active_model"]) if p["active_model"] in models else 0,
                key=f"llm_model_{p['id']}",
            )
            sess_key = col_k.text_input(
                f"Session Key ({p['env_key']} — leave blank to keep `.env` value)",
                type="password",
                key=f"llm_key_{p['id']}",
            )
            b1, b2 = st.columns(2)
            if b1.button(f"Use {p['label']} as Active LLM", key=f"use_btn_{p['id']}", type="primary", use_container_width=True):
                set_active_llm_provider(
                    p["id"],
                    model=sel_model,
                    api_key=sess_key.strip() or None,
                    auto_failover=auto_failover,
                )
                st.session_state["active_llm_provider"] = p["id"]
                st.success(f"Switched active LLM to {p['label']} ({sel_model}).")
                st.rerun()

            if b2.button(f"Test {p['label']} Connection", key=f"test_btn_{p['id']}", use_container_width=True):
                if sess_key.strip():
                    os.environ[p["env_key"]] = sess_key.strip()
                with st.spinner(f"Testing {p['label']}..."):
                    res = test_llm_provider_connection(p["id"], model=sel_model)
                if res["ok"]:
                    st.success(f"{p['label']} OK: `{res['model']}`")
                else:
                    st.error(f"{p['label']} check failed: {res['error']}")

    st.subheader("3. Vector DB & Primary Groq Connectivity Tests")
    t1, t2 = st.columns(2)
    if t1.button("Test Pinecone Connection", use_container_width=True):
        with st.spinner("Testing Pinecone..."):
            res = test_pinecone_connection()
        if res["ok"]:
            st.success(f"Pinecone OK: {res['details']}")
        else:
            st.error(f"Pinecone check failed: {res['error']}")

    if t2.button("Test Groq LLM Connection", use_container_width=True):
        with st.spinner("Testing Groq API..."):
            res = test_groq_connection()
        if res["ok"]:
            st.success(f"Groq OK: model `{res['model']}` (fallback={res['fallback']})")
        else:
            st.error(f"Groq check failed: {res['error']}")

    st.subheader("4. Retrieval & Model Configuration")
    s = config.load_settings()
    with st.form("runtime_settings_form"):
        top_k = st.slider("TOP_K (chunks retrieved)", min_value=2, max_value=12, value=s.top_k)
        min_score = st.slider("MIN_SCORE (sufficiency threshold)", min_value=0.10, max_value=0.90, value=float(s.min_score), step=0.05)
        high_conf = st.slider("HIGH_CONFIDENCE threshold", min_value=0.30, max_value=0.95, value=float(s.high_confidence), step=0.05)
        model_choice = st.text_input("Primary Groq Model", value=s.groq_model)
        if st.form_submit_button("Apply for Current Session"):
            os.environ["TOP_K"] = str(top_k)
            os.environ["MIN_SCORE"] = str(min_score)
            os.environ["HIGH_CONFIDENCE"] = str(high_conf)
            if model_choice.strip():
                os.environ["GROQ_MODEL"] = model_choice.strip()
            st.success("Applied parameters for the current running process. Edit `.env` to make permanent.")

    st.subheader("5. Account Setup & Migration Wizard")
    st.markdown(
        """
        1. Create a free vector DB account at **Pinecone** (`app.pinecone.io`).
        2. Create one or more free LLM keys (**Groq** `console.groq.com/keys`, **Google Gemini** `aistudio.google.com/apikey`, **OpenRouter** `openrouter.ai/keys`, **Mistral** `console.mistral.ai`).
        3. Copy `.env.example` to `.env` and fill in your chosen API keys + `ADMIN_PASSWORD`.
        4. Never change `EMBED_MODEL` (`sentence-transformers/all-mpnet-base-v2`, 768-d) unless migrating to a new index.
        """
    )

    st.subheader("6. Security & Operational Safeguards")
    st.markdown(
        """
        - `.env` is excluded from Git and API keys are masked in logs and UI errors.
        - Mathematical expressions use restricted AST parsing and SymPy—`eval()` and `exec()` are never used.
        - Knowledge-base admin mutations remain locked unless `ADMIN_PASSWORD` is configured.
        - File uploads enforce extension, size, path-traversal, and magic-byte validation.
        - Cloud dependencies: Pinecone and LLM providers require internet access; offline fallback is limited to local OCR, adaptive quizzes, and unit tests.
        """
    )
