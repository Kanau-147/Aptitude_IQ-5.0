# AptitudeIQ — An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System

> **From solving questions to understanding how students learn.**

**AptitudeIQ** transforms a retrieval-augmented aptitude solver into an integrated, explainable adaptive learning and assessment platform built with **Python 3.11+**, **Standalone Web UI (`web_app.py`)**, **Streamlit**, **SQLite**, **Pinecone**, **Sentence-BERT (`all-mpnet-base-v2`)**, **Multi-LLM Routing (Groq, Gemini, OpenRouter, Cerebras, Mistral)**, **SymPy**, **NetworkX**, **Plotly**, and **RapidOCR**.

Every core RAG capability remains intact—hybrid semantic + keyword retrieval from Pinecone, AST-whitelisted Python + SymPy verification, inline source citations, offline image/PDF OCR, and `INSUFFICIENT_CONTEXT` safety gating—while enforcing a strict **4-subject curriculum scope** and delivering adaptive practice, mistake diagnosis, prerequisite dependency roadmaps, timed mock exams, spaced-repetition revision, and exam readiness intelligence.

---

## 1. Strict 4-Subject Curriculum Scope

AptitudeIQ focuses exclusively on four competitive-exam and mathematics domains (and rejects out-of-scope domains such as Physics, Chemistry, Biology, and History before calling the LLM):

1. **Quantitative Aptitude** — Percentages, Profit & Loss, Simple & Compound Interest, Ratio & Proportion, Averages, Time & Work, Pipes & Cisterns, Time, Speed & Distance, Problems on Trains, Mixtures & Allegations, HCF & LCM, Number Systems & Fractions, Permutations & Combinations, Probability, Ages, Mensuration, Clocks & Calendars, Stocks/Shares/Races, Data Interpretation.
2. **Logical Reasoning** — Number Series, Alphabet Series, Coding & Decoding, Blood Relations, Direction Sense, Seating Arrangements, Syllogisms, Analogies, Ranking & Ordering, Statement & Conclusion.
3. **Verbal Aptitude** — Grammar, Vocabulary, Synonyms & Antonyms, Sentence Correction, Error Detection, Reading Comprehension, Para Jumbles, Fill in the Blanks, Verbal Analogies, Critical Reasoning.
4. **Mathematics** — Arithmetic Progressions, Quadratic Equations, Linear Equations, Geometry, Coordinate Geometry, Trigonometry & Heights/Distances, Sets/Relations/Functions, Complex Numbers & Binomial Theorem, Limits & Derivatives, Matrices & Determinants, Integrals & Applications, Differential Equations & Vectors, Statistics.

---

## 2. Core + Advanced Features

- **Everyday-LLM Standalone Web UI (`web_app.py`, `web/*`, `core/auth.py`):** Clean sidebar-first Chat Tutor, multi-turn thread history, 5 free LLM provider switching with auto-failover (`Groq`, `Gemini`, `OpenRouter`, `Cerebras`, `Mistral`), salted `scrypt` email Sign up / Log in / Recovery PIN reset, Practice, Mock Exam, Progress, and Study Notes.
- **Grounded RAG Question Solver:** Hybrid retrieval (`all-mpnet-base-v2` 768-d cosine + keyword overlap), LLM tool-calling with automatic model fallback, exact Python AST + SymPy math verification, inline citations, and persistent history (`data/history/history.jsonl` + SQLite `solver_history`).
- **Feature 1 — Socratic AI Mode (`core/solver_modes.py`):** Step-by-step progressive hints (`Hint 1: Core Concept/Formula` → `Hint 2: Equation Setup` → `Hint 3: Partial Calculation` → `Full Verified Solution`), persisting hint usage in SQLite (`learning_activities`).
- **Feature 2 — Multiple Solution Path Comparison (`core/solver_modes.py`):** Compares *Standard Conceptual Method*, *Shortcut / Exam Trick Method*, and *Visual & Verification Method* with estimated solve seconds and `% time saved`.
- **Feature 3 — Realistic Timed Mock Exam Simulator (`core/exam_engine.py`, `pages/mock_exam.py`):** Configurable duration, question count, 4-subject/topic mix, optional negative marking (`0.0 / 0.25 / 0.33 / 0.5`), live countdown timer, color-coded question palette (`answered` / `unanswered` / `marked for review`), automatic submission on expiration, and section-wise analytics persisted to `exam_sessions`.
- **Feature 4 — Intelligent Revision Scheduler (`core/revision_scheduler.py`, `pages/learning_path.py`):** Forgetting-curve retention estimator ($R = e^{-\Delta t / S}$) prioritizing high-mistake and low-accuracy topics in SQLite (`revision_schedule`), paired with quick 5-question spaced-repetition drills.
- **Feature 5 — Exam Readiness Intelligence (`core/readiness.py`, `pages/learning_dashboard.py`, `pages/analytics.py`):** Composite `0–100` readiness score weighted across Accuracy (30%), Speed & Pacing (15%), Topic Coverage (20%), Mistake Reduction (20%), and Consistency & Mocks (15%), with a weak-area action plan.
- **Feature 6 — Explainable Answer Verification (`core/solver_modes.py`):** Confidence badge + `0–100` score breaking down *Pinecone Citation Grounding*, *SymPy / Python Numeric Check*, and *Logical & Unit Consistency*.

---

## 3. Folder Structure

```text
rag_aptitude_solver/
├── streamlit_app.py                    # Streamlit Cloud / Render wrapper serving exact web/ UI full-screen
├── web_app.py                          # Standalone Web UI HTTP server (PC + Wi-Fi mobile)
├── web/                                # Vanilla HTML/CSS/JS Chat UI + Auth + Practice + Exam + KaTeX
├── .streamlit/config.toml              # Streamlit theme and server configuration
├── render.yaml                         # Render deployment blueprint (Python + Streamlit)
├── app.py                              # Native multi-page Streamlit Studio
├── requirements.txt                    # Python dependencies (including streamlit + tornado)
├── .env.example                        # Safe environment template (no secrets)
├── run_web.ps1                         # One-click Windows launcher for Web UI (LAN enabled)
├── run.ps1                             # One-click Windows launcher for Streamlit Studio
├── core/
│   ├── config.py, clients.py, security.py, logging_utils.py, auth.py
│   ├── calculator.py, ocr.py, ingest.py, topics.py
│   ├── retrieval.py, solver.py, solver_modes.py, history.py, evaluation.py
│   ├── db_migrations.py, student_db.py, mistakes.py, adaptive.py
│   ├── concept_graph.py, question_gen.py, assessment.py
│   └── exam_engine.py, revision_scheduler.py, readiness.py
├── pages/                              # Native Streamlit UI pages
├── data/
│   ├── practice_bank.json              # 67 verified practice + paired pre/post questions
│   ├── kb_verification.json            # Teacher verification registry
│   └── backups/                        # Automatic pre-migration SQLite backups
├── knowledge_base/                     # 14 curated Markdown note files
├── evaluation/                         # test_set.json & offtopic_set.json
├── scripts/                            # ingest_cli.py, evaluate_cli.py, migrate_db.py,
│                                       # migrate_pinecone.py, view_database.py
├── tests/                              # 15 test modules (80 automated tests)
└── reports/                            # Architecture, DB, API, Testing, User Guide & Project_Report.pdf
```

---

## 4. Open & Run in VS Code (Windows, macOS, Linux)

1. Install **[Python 3.11+](https://www.python.org/downloads/)** (on Windows, check **Add python.exe to PATH**) and **[VS Code](https://code.visualstudio.com/)**.
2. Open VS Code → **File → Open Folder...** → choose this project folder.
3. Install Microsoft's **Python** extension (`ms-python.python`) if prompted.
4. Open the VS Code terminal (**Terminal → New Terminal**, shortcut `` Ctrl + ` `` / `` Cmd + ` ``) and run the steps for your OS below.
5. After creating `.venv`, press **`Ctrl + Shift + P`** (or **`Cmd + Shift + P`**) → **Python: Select Interpreter** → select `.venv`.

---

## 5. Platform Launch Guides

### Windows (PowerShell)

**One-Click Launch:**
```powershell
.\run_web.ps1       # Launches Web UI at http://127.0.0.1:8000 AND prints Wi-Fi phone URL
# OR
streamlit run streamlit_app.py   # Launches exact same Web UI inside Streamlit
```

**Manual Setup:**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
copy .env.example .env
```
Edit `.env` to add your API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`, or `MISTRAL_API_KEY`, plus `PINECONE_API_KEY`, `PINECONE_HOST`, and `ADMIN_PASSWORD`), then launch:
```powershell
python scripts\migrate_db.py
streamlit run streamlit_app.py
# OR standalone HTTP server:
python web_app.py --host 0.0.0.0 --port 8000
```

### macOS / Linux (Bash / Zsh)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys

python3 scripts/migrate_db.py
streamlit run streamlit_app.py
```

### Mobile Phone / Tablet Access (Same Wi-Fi)
- Running `.\run_web.ps1` or `python web_app.py --host 0.0.0.0 --port 8000` prints your Wi-Fi IP URL (for example `http://192.168.1.25:8000`).
- Open that URL on your phone or tablet on the same Wi-Fi network.
- On first visit, click **Log in / Sign up → Sign up** to register your email, password, and recovery PIN on the local database.

### Free Public Hosting ($0 — No Credit Card Required)
- **Streamlit Community Cloud (`share.streamlit.io`):** Push to your GitHub repository, set Main file path to `streamlit_app.py` (or `rag_aptitude_solver/streamlit_app.py` in monorepo layout), add your free API keys in Secrets, and deploy for free.
- **Render Free Web Service:** Use `render.yaml` (runs `streamlit run streamlit_app.py --server.port $PORT --server.address 0.0.0.0`).

---

## 6. Verification & PDF Report Build

```bash
python -m unittest discover -s tests -v              # Windows (.venv)
PYTHONPATH=. python3 -m unittest discover -s tests -t . -v   # macOS / Linux
python3 reports/build_report.py                       # Rebuilds reports/Project_Report.pdf
```
