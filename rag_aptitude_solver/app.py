"""Main Streamlit application for AptitudeIQ:
An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System.

Run:
    streamlit run app.py --server.port 8501
"""
from __future__ import annotations

import streamlit as st

from core import config
from core.auth import (
    get_account_by_session,
    login_account,
    logout_session,
    register_account,
    reset_password_with_recovery_pin,
    update_account_preferences,
)
from core.clients import get_embedder, verify_index_compatibility
from core.history import load_history
from core.readiness import compute_exam_readiness
from core.student_db import (
    create_or_get_student,
    get_student_attempts,
    get_student_mastery_map,
    init_db,
    list_students,
)
from core.ui_theme import inject_global_theme, render_page_header
from pages import admin_teacher as page_admin
from pages import analytics as page_analytics
from pages import history as page_history
from pages import home as page_home
from pages import learning_dashboard as page_dashboard
from pages import learning_path as page_path
from pages import mistake_analysis as page_mistakes
from pages import mock_exam as page_mock
from pages import practice as page_practice
from pages import solve as page_solve
from pages import topic_explorer as page_explorer

PAGES = [
    "Home / Ask Aptitude Question",
    "Practice & Quiz",
    "Timed Mock Exam",
    "My Learning Dashboard",
    "Mistake Analysis",
    "Personalized Learning Path",
    "Topic Explorer",
    "Learning Analytics",
    "Admin / Teacher Dashboard",
]

NAV_GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Learn & Solve",
        [
            ("Home / Ask Aptitude Question", "Ask & Solve"),
            ("Topic Explorer", "Topic Explorer"),
        ],
    ),
    (
        "Practice & Exams",
        [
            ("Practice & Quiz", "Practice & Quiz"),
            ("Timed Mock Exam", "Timed Mock Exam"),
            ("Personalized Learning Path", "Learning Path & Revision"),
        ],
    ),
    (
        "Progress & Insights",
        [
            ("My Learning Dashboard", "My Dashboard"),
            ("Mistake Analysis", "Mistake Analysis"),
            ("Learning Analytics", "Analytics & Reports"),
        ],
    ),
    (
        "Instructor & Setup",
        [
            ("Admin / Teacher Dashboard", "Teacher & System Admin"),
        ],
    ),
]

st.set_page_config(
    page_title="AptitudeIQ — Adaptive AI Learning & RAG Solver",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_global_theme()


config.sync_streamlit_secrets(getattr(st, "secrets", None))


@st.cache_resource(show_spinner="Loading Sentence-BERT embedding model (first start only)...")
def warm_up_embedder() -> bool:
    if not config.load_settings().is_pinecone_configured():
        return False
    try:
        get_embedder()
        return True
    except Exception:
        return False


@st.cache_data(ttl=30, show_spinner=False)
def get_index_stats() -> dict:
    if not config.load_settings().is_pinecone_configured():
        return {
            "ok": False,
            "local_kb": True,
            "error": "Pinecone not configured — using built-in local study notes.",
        }
    try:
        return verify_index_compatibility()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


init_db()
create_or_get_student("demo-student", "Demo Learner (Local Profile)")

if "history" not in st.session_state:
    st.session_state.history = load_history()

if "scope" not in st.session_state:
    st.session_state.scope = config.SEARCH_SCOPE

if "student_id" not in st.session_state:
    st.session_state.student_id = "demo-student"

if "auth_token" not in st.session_state:
    st.session_state.auth_token = ""

if "active_page" not in st.session_state or st.session_state.active_page not in PAGES:
    st.session_state.active_page = "Home / Ask Aptitude Question"

if config.load_settings().is_pinecone_configured():
    warm_up_embedder()
stats = get_index_stats()


def navigate(page_name: str) -> None:
    if page_name in PAGES:
        st.session_state.active_page = page_name
        st.rerun()


with st.sidebar:
    st.markdown(
        """
        <div class="aiq-brand">
          <div class="aiq-brand-title">AptitudeIQ</div>
          <div class="aiq-brand-sub">Adaptive Aptitude & Math Tutor</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    active_account = (
        get_account_by_session(st.session_state.auth_token)
        if st.session_state.get("auth_token")
        else None
    )
    if st.session_state.get("auth_token") and active_account is None:
        st.session_state.auth_token = ""

    if active_account is not None:
        st.success(f"Signed in: {active_account['full_name']} ({active_account['email']})")
        with st.expander("Account & LLM Formalities", expanded=False):
            st.caption(
                f"Target Exam: {active_account['target_exam']} · Terms v{active_account['terms_version']} accepted"
            )
            mkt_pref = st.checkbox(
                "Receive study tips & release notes",
                value=bool(active_account.get("marketing_opt_in")),
                key="sb_acct_mkt",
            )
            honor_pref = st.checkbox(
                "Academic Honor Code acknowledged",
                value=bool(active_account.get("accepted_honor_code")),
                key="sb_acct_honor",
            )
            c_save, c_out = st.columns(2)
            if c_save.button("Save Prefs", key="sb_save_prefs", use_container_width=True):
                try:
                    update_account_preferences(
                        active_account["account_id"],
                        marketing_opt_in=mkt_pref,
                        accepted_honor_code=honor_pref,
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
            if c_out.button("Sign Out", key="sb_sign_out", use_container_width=True):
                logout_session(st.session_state.auth_token)
                st.session_state.auth_token = ""
                st.session_state.student_id = "demo-student"
                st.rerun()
    else:
        with st.expander("Email Sign In / Create Account", expanded=False):
            t_in, t_up, t_rst = st.tabs(["Sign In", "Sign Up", "Reset"])
            with t_in:
                with st.form("sb_login_form"):
                    in_email = st.text_input("Email address", key="sb_in_email")
                    in_pw = st.text_input("Password", type="password", key="sb_in_pw")
                    in_rem = st.checkbox("Remember me (30 days)", value=True, key="sb_in_rem")
                    if st.form_submit_button("Sign In with Email", use_container_width=True):
                        try:
                            res = login_account(email=in_email, password=in_pw, remember_me=in_rem)
                            st.session_state.auth_token = res["session_token"]
                            st.session_state.student_id = res["account"]["student_id"]
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
            with t_up:
                with st.form("sb_register_form"):
                    up_name = st.text_input("Full Name", key="sb_up_name")
                    up_email = st.text_input("Email address", key="sb_up_email")
                    up_exam = st.text_input("Target Exam", value="Placement Aptitude", key="sb_up_exam")
                    up_pw = st.text_input("Password (8+ chars, letter + digit)", type="password", key="sb_up_pw")
                    up_pw2 = st.text_input("Confirm Password", type="password", key="sb_up_pw2")
                    up_pin = st.text_input("Recovery Code (4+ chars, optional)", key="sb_up_pin")
                    up_terms = st.checkbox("I agree to the Terms of Service *", value=False, key="sb_up_terms")
                    up_priv = st.checkbox(
                        "I acknowledge the Privacy Policy & AI Data Notice *", value=False, key="sb_up_priv"
                    )
                    up_honor = st.checkbox(
                        "I agree to follow the Academic Honor Code", value=False, key="sb_up_honor"
                    )
                    up_mkt = st.checkbox(
                        "Send optional study reminders & updates", value=False, key="sb_up_mkt"
                    )
                    up_rem = st.checkbox("Keep me signed in (30 days)", value=True, key="sb_up_rem")
                    if st.form_submit_button("Create Account", use_container_width=True):
                        try:
                            res = register_account(
                                email=up_email,
                                full_name=up_name,
                                password=up_pw,
                                confirm_password=up_pw2,
                                target_exam=up_exam,
                                accepted_terms=up_terms,
                                accepted_privacy=up_priv,
                                accepted_honor_code=up_honor,
                                marketing_opt_in=up_mkt,
                                recovery_pin=up_pin,
                                remember_me=up_rem,
                            )
                            st.session_state.auth_token = res["session_token"]
                            st.session_state.student_id = res["account"]["student_id"]
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
            with t_rst:
                with st.form("sb_reset_form"):
                    r_email = st.text_input("Account Email", key="sb_rst_email")
                    r_pin = st.text_input("Recovery Code", key="sb_rst_pin")
                    r_pw = st.text_input("New Password", type="password", key="sb_rst_pw")
                    r_pw2 = st.text_input("Confirm New Password", type="password", key="sb_rst_pw2")
                    if st.form_submit_button("Reset Password", use_container_width=True):
                        try:
                            reset_password_with_recovery_pin(
                                email=r_email,
                                recovery_pin=r_pin,
                                new_password=r_pw,
                                confirm_password=r_pw2,
                            )
                            st.success("Password updated. Please sign in.")
                        except Exception as exc:
                            st.error(str(exc))

    profiles = list_students()
    profile_ids = [p["student_id"] for p in profiles]
    curr_sid = st.session_state.student_id if st.session_state.student_id in profile_ids else profile_ids[0]
    chosen_sid = st.selectbox(
        "Active Learner",
        profile_ids,
        index=profile_ids.index(curr_sid),
        format_func=lambda sid: next((p["display_name"] for p in profiles if p["student_id"] == sid), sid),
        key="sidebar_student_select",
    )
    if chosen_sid and chosen_sid != st.session_state.student_id:
        st.session_state.student_id = chosen_sid
        st.rerun()

    for group_title, items in NAV_GROUPS:
        st.markdown(f'<div class="aiq-nav-group">{group_title}</div>', unsafe_allow_html=True)
        for page_key, short_label in items:
            is_active = st.session_state.active_page == page_key
            if st.button(
                short_label,
                key=f"nav_{page_key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if not is_active:
                    st.session_state.active_page = page_key
                    st.rerun()

    st.divider()
    try:
        readiness_snap = compute_exam_readiness(st.session_state.student_id)
        st.caption(
            f"Readiness: **{readiness_snap['readiness_score']:.0f}/100** · "
            f"{'Cloud KB Connected' if stats.get('ok') else 'Offline Mode Ready'}"
        )
    except Exception:
        st.caption("Local SQLite Workspace Ready")


active_sid: str = st.session_state.student_id
selected: str = st.session_state.active_page

if selected == "Home / Ask Aptitude Question":
    render_page_header(
        "AptitudeIQ Learning Workspace",
        "Solve aptitude and mathematics questions step by step, compare exam shortcuts, "
        "take timed mock tests, and track your topic mastery across four core subjects.",
        eyebrow="Quantitative · Reasoning · Verbal · Mathematics",
    )
    attempts = get_student_attempts(active_sid)
    mastery = get_student_mastery_map(active_sid)
    readiness = compute_exam_readiness(active_sid)

    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Exam Readiness", f"{readiness['readiness_score']:.1f}/100")
    q2.metric("Practice Attempts", str(len(attempts)))
    q3.metric("Topics Practiced", str(len(mastery)))
    q4.metric("Proficient Topics", str(sum(1 for m in mastery.values() if m["status"] == "Proficient")))

    qa1, qa2, qa3, qa4 = st.columns(4)
    if qa1.button("Start Adaptive Practice", use_container_width=True, key="home_qa_prac"):
        navigate("Practice & Quiz")
    if qa2.button("Take Timed Mock Exam", use_container_width=True, key="home_qa_mock"):
        navigate("Timed Mock Exam")
    if qa3.button("Learning Path & Revision", use_container_width=True, key="home_qa_path"):
        navigate("Personalized Learning Path")
    if qa4.button("View Analytics", use_container_width=True, key="home_qa_ana"):
        navigate("Learning Analytics")

    t_ask, t_hist, t_overview = st.tabs(
        ["Ask a Question (AI Tutor)", "Solved History", "Curriculum & How It Works"]
    )
    with t_ask:
        page_solve.render(active_sid)
    with t_hist:
        page_history.render()
    with t_overview:
        page_home.render(stats, navigate)

elif selected == "Practice & Quiz":
    page_practice.render(active_sid, navigate)
elif selected == "Timed Mock Exam":
    page_mock.render(active_sid, navigate)
elif selected == "My Learning Dashboard":
    page_dashboard.render(active_sid, navigate)
elif selected == "Mistake Analysis":
    page_mistakes.render(active_sid)
elif selected == "Personalized Learning Path":
    page_path.render(active_sid, navigate)
elif selected == "Topic Explorer":
    page_explorer.render(active_sid)
elif selected == "Learning Analytics":
    page_analytics.render(active_sid)
elif selected == "Admin / Teacher Dashboard":
    page_admin.render(stats, get_index_stats.clear)
