"""Streamlit full-screen wrapper for the standalone AptitudeIQ web UI (web_app.py + web/).

Keeps web_app.py, web/, core/, data/, and knowledge_base/ completely intact while
allowing local launch (`streamlit run streamlit_app.py`) and cloud deployment on
Streamlit Community Cloud or Render.
"""
from __future__ import annotations

import asyncio
import gc
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"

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
                if isinstance(val, (str, int, float, bool)) and not os.environ.get(str(key), "").strip():
                    os.environ[str(key)] = str(val)
        except Exception:
            pass


def _check_health(port: int, timeout: float = 0.8) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok"))
    except Exception:
        return False


def _is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@st.cache_resource(show_spinner=False)
def _ensure_backend_running() -> int:
    """Ensure web_app.py is serving on 127.0.0.1 and wait until /api/health responds."""
    _sync_env_and_secrets()
    preferred_port = int(os.environ.get("AIQ_INTERNAL_PORT", "8000"))

    # Reuse an already-running web_app.py instance (e.g., launched by ./run_web.ps1)
    if _check_health(preferred_port):
        return preferred_port

    port = preferred_port if not _is_port_open(preferred_port) else _pick_free_port()

    import web_app  # noqa: E402

    def _serve() -> None:
        web_app.run_server(host="127.0.0.1", port=port, open_browser=False)

    thread = threading.Thread(target=_serve, name="aptitudeiq-web-backend", daemon=True)
    thread.start()

    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        if _check_health(port):
            return port
        time.sleep(0.15)

    raise RuntimeError(f"AptitudeIQ backend on 127.0.0.1:{port} did not become healthy in time.")


def _install_tornado_proxy(port: int) -> bool:
    """Mount /_aiq_proxy/(.*) on Streamlit's Tornado server so API calls work in cloud hosting."""
    try:
        import tornado.routing
        import tornado.web
    except Exception:
        return False

    backend_origin = f"http://127.0.0.1:{port}"

    class _AptitudeIQProxyHandler(tornado.web.RequestHandler):
        def check_xsrf_cookie(self) -> None:
            return

        async def _forward(self, subpath: str) -> None:
            query = f"?{self.request.query}" if self.request.query else ""
            target_url = f"{backend_origin}/{subpath.lstrip('/')}{query}"
            method = self.request.method.upper()
            body = self.request.body if method in ("POST", "PUT", "PATCH") else None

            forward_headers: dict[str, str] = {}
            for hdr in ("Content-Type", "Cookie", "X-Session-Token", "X-Guest-Id", "Authorization", "Accept"):
                val = self.request.headers.get(hdr)
                if val:
                    forward_headers[hdr] = val

            def _do_request() -> tuple[int, list[tuple[str, str]], bytes]:
                req = urllib.request.Request(
                    target_url,
                    data=body,
                    headers=forward_headers,
                    method=method,
                )
                try:
                    with urllib.request.urlopen(req, timeout=60.0) as resp:
                        return int(resp.status), list(resp.headers.items()), resp.read()
                except urllib.error.HTTPError as exc:
                    err_bytes = exc.read() if exc.fp else b"{}"
                    hdrs = list(exc.headers.items()) if exc.headers else []
                    return int(exc.code), hdrs, err_bytes

            try:
                status, resp_headers, resp_body = await asyncio.to_thread(_do_request)
            except Exception as exc:
                self.set_status(502)
                self.set_header("Content-Type", "application/json; charset=utf-8")
                self.finish(json.dumps({"ok": False, "error": f"Backend proxy error: {exc}"}))
                return

            self.set_status(status)
            for k, v in resp_headers:
                kl = k.lower()
                if kl in ("content-type", "cache-control"):
                    self.set_header(k, v)
                elif kl == "set-cookie":
                    self.add_header("Set-Cookie", v)
            self.finish(resp_body)

        async def get(self, subpath: str = "") -> None:
            await self._forward(subpath)

        async def post(self, subpath: str = "") -> None:
            await self._forward(subpath)

        async def put(self, subpath: str = "") -> None:
            await self._forward(subpath)

        async def delete(self, subpath: str = "") -> None:
            await self._forward(subpath)

        async def head(self, subpath: str = "") -> None:
            await self._forward(subpath)

        async def options(self, subpath: str = "") -> None:
            self.set_status(204)
            self.set_header("Allow", "GET, POST, PUT, DELETE, HEAD, OPTIONS")
            self.finish()

    def _matches_proxy_rule(rule_obj: Any) -> bool:
        matcher = getattr(rule_obj, "matcher", None)
        regex = getattr(matcher, "regex", None)
        pattern = getattr(regex, "pattern", "") if regex is not None else ""
        return "aiq_proxy" in pattern

    def _prepend_proxy_rules(router_obj: Any) -> None:
        if not hasattr(router_obj, "rules") or not isinstance(router_obj.rules, list):
            return
        router_obj.rules = [r for r in router_obj.rules if not _matches_proxy_rule(r)]
        router_obj.rules.insert(
            0,
            tornado.routing.Rule(
                tornado.routing.PathMatches(r"(?:.*/)?_aiq_proxy/(.*)"),
                _AptitudeIQProxyHandler,
            ),
        )
        router_obj.rules.insert(
            0,
            tornado.routing.Rule(
                tornado.routing.PathMatches(r"(?:.*/)?_stcore/aiq_proxy/(.*)"),
                _AptitudeIQProxyHandler,
            ),
        )

    installed = False
    for obj in gc.get_objects():
        if isinstance(obj, tornado.web.Application):
            installed = True
            if getattr(obj, "_aiq_proxy_port", None) == port:
                continue
            if hasattr(obj, "wildcard_router"):
                _prepend_proxy_rules(obj.wildcard_router)
            if hasattr(obj, "default_router") and hasattr(obj.default_router, "rules"):
                for host_rule in list(obj.default_router.rules):
                    target = getattr(host_rule, "target", None)
                    if target is not None and hasattr(target, "rules") and target is not obj.wildcard_router:
                        _prepend_proxy_rules(target)
            setattr(obj, "_aiq_proxy_port", port)

    return installed


def _fetch_initial_bootstrap(backend_port: int) -> dict[str, Any] | None:
    """Fetch initial /api/bootstrap directly from 127.0.0.1 so embedded UI hydrates instantly."""
    url = f"http://127.0.0.1:{backend_port}/api/bootstrap?student_id=demo-student"
    try:
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass
    return None


def _build_embedded_html(proxy_enabled: bool, backend_port: int) -> str:
    """Assemble web/index.html + web/styles.css + web/app.js with transparent API routing."""
    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    styles_css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    app_js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    # Escape any accidental closing script tags inside JS
    safe_js = app_js.replace("</script>", "<\\/script>")
    initial_bootstrap = _fetch_initial_bootstrap(backend_port)
    bootstrap_json = json.dumps(initial_bootstrap).replace("</", "<\\/") if initial_bootstrap else "null"

    api_shim = f"""<script>
window.__AIQ_INITIAL_BOOTSTRAP__ = {bootstrap_json};
(function () {{
  var proxyEnabled = {'true' if proxy_enabled else 'false'};
  var localFallbackBase = 'http://127.0.0.1:{backend_port}';
  function baseFromUrl(rawUrl) {{
    if (!rawUrl || rawUrl.startsWith('about:') || rawUrl.startsWith('blob:') || rawUrl.startsWith('data:')) return '';
    try {{
      var u = new URL(rawUrl);
      if (!u.origin || u.origin === 'null') return '';
      var dir = u.pathname.replace(/\\/[^/]*$/, '');
      if (dir === '/') dir = '';
      return u.origin + dir;
    }} catch (_) {{
      return '';
    }}
  }}
  function resolveProxyBase() {{
    try {{
      if (window.location && window.location.href) {{
        var b1 = baseFromUrl(window.location.href);
        if (b1) return b1;
      }}
    }} catch (_) {{}}
    try {{
      if (window.parent && window.parent.location && window.parent.location.href) {{
        var b2 = baseFromUrl(window.parent.location.href);
        if (b2) return b2;
      }}
    }} catch (_) {{}}
    try {{
      if (document.referrer && document.referrer.indexOf('share.streamlit.io') === -1) {{
        var b3 = baseFromUrl(document.referrer);
        if (b3) return b3;
      }}
    }} catch (_) {{}}
    return '';
  }}
  var proxyBase = resolveProxyBase();
  var origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {{
    if (typeof input === 'string' && input.startsWith('/api/')) {{
      if (proxyEnabled) {{
        var primaryUrl = (proxyBase || '') + '/_stcore/aiq_proxy' + input;
        var legacyUrl = (proxyBase || '') + '/_aiq_proxy' + input;
        return origFetch(primaryUrl, init).then(function (resp) {{
          var ct = (resp.headers && resp.headers.get && resp.headers.get('content-type')) || '';
          if ((resp.status === 404 || ct.indexOf('text/html') !== -1) && legacyUrl !== primaryUrl) {{
            return origFetch(legacyUrl, init);
          }}
          return resp;
        }}).catch(function () {{
          return origFetch(legacyUrl, init);
        }});
      }} else {{
        input = localFallbackBase + input;
      }}
    }}
    return origFetch(input, init);
  }};
}})();
</script>"""

    html_out = index_html.replace(
        '<link rel="stylesheet" href="/styles.css" />',
        f"<style>\n{styles_css}\n</style>",
    )
    html_out = html_out.replace(
        '<script src="/app.js"></script>',
        f"{api_shim}\n<script>\n{safe_js}\n</script>",
    )
    return html_out


def main() -> None:
    _sync_env_and_secrets()
    try:
        backend_port = _ensure_backend_running()
    except Exception as exc:
        st.error(f"Could not start AptitudeIQ backend: {exc}")
        st.stop()

    proxy_enabled = _install_tornado_proxy(backend_port)
    embedded_html = _build_embedded_html(proxy_enabled=proxy_enabled, backend_port=backend_port)
    st.components.v1.html(embedded_html, height=960, scrolling=False)


if __name__ == "__main__":
    main()
