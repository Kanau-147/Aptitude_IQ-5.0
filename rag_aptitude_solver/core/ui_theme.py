"""Shared AptitudeIQ UI design system, CSS styling, and reusable Streamlit components."""
from __future__ import annotations

import html
import streamlit as st

_GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

:root {
  --aiq-bg: #F8FAFC;
  --aiq-surface: #FFFFFF;
  --aiq-surface-muted: #F1F5F9;
  --aiq-border: #E2E8F0;
  --aiq-text: #0F172A;
  --aiq-muted: #475569;
  --aiq-subtle: #64748B;
  --aiq-accent: #1D4ED8;
  --aiq-accent-soft: #EFF6FF;
  --aiq-success: #047857;
  --aiq-success-soft: #ECFDF5;
  --aiq-warning: #B45309;
  --aiq-warning-soft: #FFFBEB;
  --aiq-danger: #B91C1C;
  --aiq-danger-soft: #FEF2F2;
}

html, body, [class*="css"], .stApp {
  font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
  color: var(--aiq-text);
  background-color: var(--aiq-bg);
}

code, pre, [data-testid="stMetricValue"], .aiq-mono {
  font-family: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, monospace !important;
  font-variant-numeric: tabular-nums;
}

/* Hide Streamlit footer & deploy button chrome while keeping sidebar toggle */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
[data-testid="stDeployButton"] { display: none; }

/* Main container rhythm */
.block-container {
  max-width: 1200px !important;
  padding-top: 2rem !important;
  padding-bottom: 3rem !important;
}

/* Clean Typography */
h1, h2, h3 {
  font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
  letter-spacing: -0.02em;
  color: var(--aiq-text);
}

/* Sidebar Styling */
[data-testid="stSidebar"] {
  background-color: var(--aiq-surface) !important;
  border-right: 1px solid var(--aiq-border) !important;
}
[data-testid="stSidebar"] .block-container {
  padding-top: 1.25rem !important;
}
[data-testid="stSidebar"] button[kind="secondary"] {
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--aiq-muted);
  text-align: left;
  justify-content: flex-start;
  font-weight: 500;
  border-radius: 8px;
  padding: 0.5rem 0.75rem;
  min-height: 40px;
  white-space: nowrap;
  transition: background-color 150ms cubic-bezier(0.16, 1, 0.3, 1), color 150ms ease;
}
[data-testid="stSidebar"] button[kind="secondary"]:hover {
  background-color: var(--aiq-surface-muted);
  color: var(--aiq-text);
  border-color: transparent;
}
[data-testid="stSidebar"] button[kind="primary"] {
  background-color: var(--aiq-accent-soft);
  color: var(--aiq-accent);
  border: 1px solid #BFDBFE;
  text-align: left;
  justify-content: flex-start;
  font-weight: 600;
  border-radius: 8px;
  padding: 0.5rem 0.75rem;
  min-height: 40px;
  white-space: nowrap;
}

/* Metric Cards */
[data-testid="stMetric"] {
  background-color: var(--aiq-surface);
  border: 1px solid var(--aiq-border);
  border-radius: 12px;
  padding: 1rem 1.15rem;
}
[data-testid="stMetricLabel"] {
  font-size: 0.78rem !important;
  color: var(--aiq-subtle) !important;
  font-weight: 500 !important;
}
[data-testid="stMetricValue"] {
  font-size: 1.55rem !important;
  font-weight: 600 !important;
  color: var(--aiq-text) !important;
}

/* Forms & Expanders: single-elevation hairline surfaces */
[data-testid="stForm"],
[data-testid="stExpander"] {
  background-color: var(--aiq-surface);
  border: 1px solid var(--aiq-border) !important;
  border-radius: 12px !important;
}
[data-testid="stForm"] {
  padding: 1.25rem !important;
}

/* Tabs */
[data-baseweb="tab-list"] {
  gap: 0.25rem;
  border-bottom: 1px solid var(--aiq-border);
  padding-bottom: 0;
}
[data-baseweb="tab"] {
  font-weight: 500 !important;
  font-size: 0.9rem !important;
  padding: 0.65rem 1rem !important;
  white-space: nowrap !important;
}

/* Buttons */
.stButton > button,
.stDownloadButton > button,
[data-testid="stFormSubmitButton"] > button {
  border-radius: 8px !important;
  font-weight: 600 !important;
  min-height: 40px !important;
  white-space: nowrap !important;
  transition: transform 150ms cubic-bezier(0.16, 1, 0.3, 1), background-color 150ms ease !important;
}
.stButton > button[kind="primary"],
[data-testid="stFormSubmitButton"] > button[kind="primary"] {
  background-color: var(--aiq-accent) !important;
  border-color: var(--aiq-accent) !important;
  color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover,
[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {
  background-color: #1E40AF !important;
  border-color: #1E40AF !important;
}
.stButton > button[kind="secondary"],
.stDownloadButton > button {
  background-color: var(--aiq-surface) !important;
  border: 1px solid var(--aiq-border) !important;
  color: var(--aiq-text) !important;
}
.stButton > button[kind="secondary"]:hover,
.stDownloadButton > button:hover {
  background-color: var(--aiq-surface-muted) !important;
  border-color: #CBD5E1 !important;
}

/* Custom UI Blocks */
.aiq-brand {
  padding: 0.25rem 0 0.75rem 0;
  border-bottom: 1px solid var(--aiq-border);
  margin-bottom: 0.75rem;
}
.aiq-brand-title {
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--aiq-text);
  margin: 0;
}
.aiq-brand-sub {
  font-size: 0.78rem;
  color: var(--aiq-subtle);
  margin: 0.15rem 0 0 0;
}
.aiq-nav-group {
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--aiq-subtle);
  letter-spacing: 0.04em;
  margin: 0.85rem 0 0.25rem 0.25rem;
}
.aiq-page-head {
  padding-bottom: 1rem;
  margin-bottom: 1.25rem;
  border-bottom: 1px solid var(--aiq-border);
}
.aiq-eyebrow {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--aiq-accent);
  margin-bottom: 0.25rem;
}
.aiq-page-title {
  font-size: 1.75rem;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--aiq-text);
  margin: 0;
  line-height: 1.25;
}
.aiq-page-sub {
  font-size: 0.94rem;
  color: var(--aiq-muted);
  margin: 0.35rem 0 0 0;
  max-width: 72ch;
  line-height: 1.55;
}
.aiq-card {
  background-color: var(--aiq-surface);
  border: 1px solid var(--aiq-border);
  border-radius: 12px;
  padding: 1.15rem 1.25rem;
  margin-bottom: 0.75rem;
}
.aiq-card-title {
  font-size: 0.96rem;
  font-weight: 600;
  color: var(--aiq-text);
  margin: 0 0 0.35rem 0;
}
.aiq-card-body {
  font-size: 0.86rem;
  color: var(--aiq-muted);
  line-height: 1.55;
  margin: 0;
}
.aiq-meta-line {
  font-size: 0.8rem;
  color: var(--aiq-subtle);
  margin-top: 0.45rem;
}
.aiq-answer-box {
  background-color: var(--aiq-accent-soft);
  border: 1px solid #BFDBFE;
  border-radius: 12px;
  padding: 1rem 1.25rem;
  margin: 0.75rem 0;
}
.aiq-answer-label {
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--aiq-accent);
  margin-bottom: 0.25rem;
}
.aiq-answer-val {
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--aiq-text);
  font-family: 'IBM Plex Mono', ui-monospace, monospace;
}
.aiq-question-box {
  background-color: var(--aiq-surface);
  border: 1px solid var(--aiq-border);
  border-radius: 12px;
  padding: 1.25rem 1.4rem;
  margin: 0.6rem 0 1rem 0;
  font-size: 1.05rem;
  font-weight: 500;
  line-height: 1.6;
  color: var(--aiq-text);
}
.aiq-empty {
  background-color: var(--aiq-surface);
  border: 1px solid var(--aiq-border);
  border-radius: 12px;
  padding: 1.75rem 1.5rem;
  text-align: left;
  margin: 0.75rem 0;
}
.aiq-empty h4 {
  margin: 0 0 0.35rem 0;
  font-size: 1rem;
  font-weight: 600;
  color: var(--aiq-text);
}
.aiq-empty p {
  margin: 0;
  font-size: 0.88rem;
  color: var(--aiq-muted);
  line-height: 1.5;
}
.aiq-grid-4 {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.85rem;
  margin: 0.75rem 0 1rem 0;
}
.aiq-grid-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.85rem;
  margin: 0.75rem 0 1rem 0;
}
@media (max-width: 960px) {
  .aiq-grid-4, .aiq-grid-3 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .aiq-grid-4, .aiq-grid-3 {
    grid-template-columns: 1fr;
  }
}
</style>
"""


def inject_global_theme() -> None:
    """Inject AptitudeIQ typography, spacing, and card polish CSS once per run."""
    st.markdown(_GLOBAL_CSS, unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Render a clean, typographically balanced page header with bottom divider."""
    eyebrow_html = (
        f'<div class="aiq-eyebrow">{html.escape(eyebrow)}</div>' if eyebrow.strip() else ""
    )
    st.markdown(
        f"""
        <div class="aiq-page-head">
          {eyebrow_html}
          <h1 class="aiq-page-title">{html.escape(title)}</h1>
          <p class="aiq-page-sub">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_question_card(question: str, meta_parts: list[str] | None = None) -> None:
    """Display a question in a clean, readable card with unboxed metadata above it."""
    meta_html = ""
    if meta_parts:
        clean_parts = [html.escape(p) for p in meta_parts if p]
        meta_html = f'<div class="aiq-meta-line" style="margin:0 0 0.5rem 0;">{" · ".join(clean_parts)}</div>'
    st.markdown(
        f"""
        <div class="aiq-question-box">
          {meta_html}
          <div>{html.escape(question)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_answer_card(final_answer: str, meta_parts: list[str] | None = None) -> None:
    """Display the verified final answer inside a crisp spotlight card."""
    meta_html = ""
    if meta_parts:
        clean_parts = [html.escape(p) for p in meta_parts if p]
        meta_html = f'<div class="aiq-meta-line">{" · ".join(clean_parts)}</div>'
    st.markdown(
        f"""
        <div class="aiq-answer-box">
          <div class="aiq-answer-label">Verified Final Answer</div>
          <div class="aiq-answer-val">{html.escape(final_answer)}</div>
          {meta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str, hint: str = "") -> None:
    """Render a welcoming empty-state card with clear next-step guidance."""
    hint_html = f'<p style="margin-top:0.45rem;color:#1D4ED8;font-weight:500;">{html.escape(hint)}</p>' if hint else ""
    st.markdown(
        f"""
        <div class="aiq-empty">
          <h4>{html.escape(title)}</h4>
          <p>{html.escape(message)}</p>
          {hint_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_subject_cards() -> None:
    """Render the strict 4-subject AptitudeIQ curriculum grid with 4-color top accent bars."""
    subjects = [
        (
            "Quantitative Aptitude",
            "Percentages, Profit & Loss, SI/CI, Ratios, Averages, Time & Work, Pipes, Speed & Trains, Mixtures, P&C, Probability, Mensuration, DI",
            "#2563EB",
        ),
        (
            "Logical Reasoning",
            "Number & Alphabet Series, Coding-Decoding, Blood Relations, Direction Sense, Seating Arrangements, Puzzles, Syllogisms, Analogies, Ranking",
            "#7C3AED",
        ),
        (
            "Verbal Aptitude",
            "Grammar, Vocabulary, Synonyms & Antonyms, Sentence Correction, Error Detection, Para Jumbles, Reading Comprehension, Critical Reasoning",
            "#059669",
        ),
        (
            "Mathematics",
            "Arithmetic, Algebra, Linear & Quadratic Equations, Plane & Coordinate Geometry, Trigonometry, Functions, Sequences, Calculus, Statistics",
            "#EA580C",
        ),
    ]
    cards = []
    for title, desc, color in subjects:
        cards.append(
            f'<div class="aiq-card" style="margin:0;">'
            f'<div style="height:4px;border-radius:999px;background:{color};margin-bottom:0.65rem;"></div>'
            f'<div class="aiq-card-title">{html.escape(title)}</div>'
            f'<p class="aiq-card-body">{html.escape(desc)}</p>'
            f"</div>"
        )
    st.markdown(f'<div class="aiq-grid-4">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_readiness_hero(score: float, tier: str, disclaimer: str) -> None:
    """Render a clean Exam Readiness Intelligence summary banner."""
    clamped = max(0.0, min(100.0, float(score)))
    st.markdown(
        f"""
        <div class="aiq-card">
          <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:0.75rem;">
            <div>
              <div class="aiq-eyebrow" style="margin-bottom:0.15rem;color:#7C3AED;">Exam Readiness Intelligence</div>
              <div class="aiq-card-title" style="font-size:1.15rem;margin:0;">{html.escape(tier)}</div>
            </div>
            <div class="aiq-mono" style="font-size:1.9rem;font-weight:700;color:#7C3AED;">{clamped:.1f} / 100</div>
          </div>
          <div style="margin:0.75rem 0 0.5rem 0;height:8px;width:100%;background:#E2E8F0;border-radius:999px;overflow:hidden;">
            <div style="height:100%;width:{clamped:.1f}%;background:linear-gradient(90deg,#2563EB,#7C3AED,#059669);border-radius:999px;"></div>
          </div>
          <p class="aiq-card-body" style="font-size:0.8rem;color:#64748B;">{html.escape(disclaimer)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
