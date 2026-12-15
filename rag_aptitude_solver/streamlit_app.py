"""Streamlit Cloud / Render full-screen UI host for AptitudeIQ.

Connects the full HTML/CSS/JS frontend directly to ``web_app.handle_api_request``
over Streamlit's native WebSocket component bridge (``declare_component``), so all
API requests work reliably on both Public and Private Streamlit Cloud deployments
without external HTTP proxy routes or CORS/auth redirects.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"
COMPONENT_DIR = APP_DIR / "streamlit_component"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

st.set_page_config(
    page_title="AptitudeIQ — AI Tutor & Aptitude Workspace",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Hide all Streamlit chrome/padding so the embedded web/ UI fills 100% of the screen.
st.markdown(
    """
    <style>
      #MainMenu,
      header,
      footer,
      [data-testid="stHeader"],
      [data-testid="stToolbar"],
      [data-testid="stDecoration"],
      [data-testid="stStatusWidget"],
      [data-testid="collapsedControl"],
      section[data-testid="stSidebar"] {
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
      }

      html,
      body,
      .stApp,
      [data-testid="stAppViewContainer"],
      [data-testid="stMain"] {
        margin: 0 !important;
        padding: 0 !important;
        width: 100vw !important;
        height: 100dvh !important;
        overflow: hidden !important;
        background: #f8fafc !important;
      }

      [data-testid="stMainBlockContainer"],
      .main .block-container {
        margin: 0 !important;
        padding: 0 !important;
        max-width: 100vw !important;
        width: 100vw !important;
        height: 100dvh !important;
        overflow: hidden !important;
      }

      [data-testid="stVerticalBlock"],
      [data-testid="stElementContainer"],
      .element-container,
      [data-testid="stHtml"],
      [data-testid="stIFrame"] {
        margin: 0 !important;
        padding: 0 !important;
        width: 100vw !important;
        height: 100dvh !important;
        gap: 0 !important;
      }

      iframe {
        display: block !important;
        width: 100vw !important;
        height: 100dvh !important;
        border: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _sync_env_and_secrets() -> None:
    """Load local .env and forward Streamlit Cloud st.secrets into os.environ."""
    env_file = APP_DIR / ".env"
    if env_file.is_file():
        try:
            from dotenv import load_dotenv

            load_dotenv(dotenv_path=env_file, override=False)
        except Exception:
            pass

    try:
        from core.config import sync_streamlit_secrets

        sync_streamlit_secrets(getattr(st, "secrets", None), override=True)
    except Exception:
        try:
            secrets_obj = st.secrets
            for key in list(secrets_obj.keys()):
                val = secrets_obj[key]
                if isinstance(val, (str, int, float, bool)):
                    clean = str(val).replace("\r", "").replace("\n", "").strip().strip('"').strip("'").strip()
                    if clean:
                        os.environ[str(key)] = clean
        except Exception:
            pass


@st.cache_data(show_spinner=False)
def _load_web_assets() -> tuple[str, str, str]:
    """Read web/styles.css, inner web/index.html body markup, and web/app.js once."""
    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    styles_css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    app_js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    match = re.search(
        r"<body>([\s\S]*?)<script\s+src=\"https://cdn\.jsdelivr\.net/npm/katex",
        index_html,
        flags=re.IGNORECASE,
    )
    if match:
        body_html = match.group(1).strip()
    else:
        body_match = re.search(r"<body>([\s\S]*?)</body>", index_html, flags=re.IGNORECASE)
        body_html = body_match.group(1).strip() if body_match else index_html

    return styles_css, body_html, app_js


_aiq_component = st.components.v1.declare_component("aptitudeiq_bridge", path=str(COMPONENT_DIR))


def main() -> None:
    _sync_env_and_secrets()

    import web_app  # noqa: E402

    styles_css, body_html, app_js = _load_web_assets()

    if "_aiq_init_boot" not in st.session_state or st.session_state.get("_aiq_last_resp") is None:
        initial_bootstrap: dict[str, Any] | None = None
        try:
            status, boot_data = web_app.handle_api_request(
                "GET",
                "/api/bootstrap",
                {"student_id": ["demo-student"]},
            )
            if status == 200:
                initial_bootstrap = json.loads(json.dumps(boot_data, default=str))
        except Exception:
            initial_bootstrap = None
        st.session_state["_aiq_init_boot"] = initial_bootstrap

    last_resp = st.session_state.get("_aiq_last_resp")

    req = _aiq_component(
        styles_css=styles_css,
        body_html=body_html,
        app_js=app_js,
        initial_bootstrap=st.session_state.get("_aiq_init_boot"),
        api_response=last_resp,
        key="aiq_bridge",
        default=None,
    )

    if isinstance(req, dict) and req.get("reqId"):
        req_id = str(req["reqId"])
        if req_id != st.session_state.get("_aiq_last_req_id"):
            st.session_state["_aiq_last_req_id"] = req_id
            method = str(req.get("method") or "GET").upper()
            path = str(req.get("path") or "/api/health")
            raw_query = req.get("query") or {}
            query: dict[str, list[str]] = {}
            if isinstance(raw_query, dict):
                for k, v in raw_query.items():
                    if isinstance(v, list):
                        query[str(k)] = [str(item) for item in v]
                    else:
                        query[str(k)] = [str(v)]
            body = req.get("body")
            if not isinstance(body, dict):
                body = None
            headers = req.get("headers") or {}
            session_token = ""
            if isinstance(headers, dict):
                for hk, hv in headers.items():
                    if str(hk).lower() == "x-session-token":
                        session_token = str(hv or "").strip()
                        break

            try:
                status, data = web_app.handle_api_request(
                    method,
                    path,
                    query,
                    body,
                    session_token=session_token,
                )
            except Exception as exc:
                status = 500
                data = {"ok": False, "error": f"Server error: {exc}"}

            clean_payload = dict(data) if isinstance(data, dict) else {"ok": False, "error": "Invalid response"}
            clean_payload.pop("_set_session_cookie", None)
            clean_payload.pop("_clear_session_cookie", None)
            safe_data = json.loads(json.dumps(clean_payload, default=str))

            st.session_state["_aiq_last_resp"] = {
                "reqId": req_id,
                "status": int(status),
                "data": safe_data,
            }
            st.rerun()


if __name__ == "__main__":
    main()
