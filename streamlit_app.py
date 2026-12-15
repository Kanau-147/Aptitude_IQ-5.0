"""Root Streamlit entrypoint delegating to rag_aptitude_solver/streamlit_app.py.

Allows deploying directly on Streamlit Community Cloud using the default root
Main file path (`streamlit_app.py`) as well as running `streamlit run streamlit_app.py`
from either the repository root or inside `rag_aptitude_solver/`.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SOLVER_DIR = ROOT_DIR / "rag_aptitude_solver"
TARGET_APP = SOLVER_DIR / "streamlit_app.py"

if str(SOLVER_DIR) not in sys.path:
    sys.path.insert(0, str(SOLVER_DIR))

runpy.run_path(str(TARGET_APP), run_name="__main__")
