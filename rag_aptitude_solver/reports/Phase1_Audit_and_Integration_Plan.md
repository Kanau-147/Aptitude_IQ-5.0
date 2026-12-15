# Phase 1: Existing Project Audit & AptitudeIQ Integration Plan

## 1. Existing Project Audit Summary
Inspected all modules inside `rag_aptitude_solver/`:
- **Core Modules (`core/`)**: 12 modules (`config.py`, `logging_utils.py`, `security.py`, `clients.py`, `calculator.py`, `ocr.py`, `ingest.py`, `topics.py`, `retrieval.py`, `solver.py`, `history.py`, `evaluation.py`) — all syntax-clean and verified by 35 unit tests (34 passing offline, 1 SymPy env-dependent).
- **UI & Scripts (`pages/`, `app.py`, `scripts/`)**: 6 Streamlit pages + 4 CLI utilities (`ingest_cli.py`, `evaluate_cli.py`, `migrate_pinecone.py`, `view_database.py`).
- **Knowledge Base & Evaluation**: 14 structured Markdown files (`knowledge_base/`) + `data/kb_verification.json` + `evaluation/test_set.json` (24 items) + `evaluation/offtopic_set.json` (20 items).

### Working Original Features (Preserved Intact)
- Pinecone 768-d cosine retrieval with `sentence-transformers/all-mpnet-base-v2` + keyword hybrid re-ranking.
- Groq LLM explanation engine with fallback chain and `INSUFFICIENT_CONTEXT` gating.
- AST-whitelisted Python calculator + SymPy symbolic math + calculation logs.
- PDF/MD/TXT ingestion, RapidOCR image/scanned-PDF extraction, duplicate prevention, and safe deletion.
- Fail-closed `ADMIN_PASSWORD` protection, upload validation, secret redaction, persistent JSONL history, and evaluation suite.

### Missing Capabilities (Master Prompt 2)
1. Persistent SQLite Student Learning Profile (`core/student_db.py`)
2. Intelligent Mistake Detection Engine (`core/mistakes.py`)
3. Transparent Adaptive Difficulty & Topic Mastery Engine (`core/adaptive.py`)
4. Concept Dependency Graph & Personalized Learning Path (`core/concept_graph.py`)
5. Validated AI Practice Question Generator + Built-in Practice Bank (`core/question_gen.py`, `data/practice_bank.json`)
6. Pre-Test & Post-Test Diagnostic Evaluation (`core/assessment.py`)
7. Unified 8-Section Streamlit UI including Learning Dashboard, Mistake Analysis, Learning Path, Topic Explorer, Learning Analytics (Plotly), and Teacher/Admin Dashboard.

## 2. Compatibility Checks & Mitigations
- **Pinecone Schema**: Preserved untouched (768-d `all-mpnet-base-v2`). Generated practice questions stay isolated in SQLite until approved.
- **Original RAG Workflow**: Remains independently usable on `Home / Ask Aptitude Question` without forcing quizzes.
- **Laptop Resource Budget (Ryzen 3, 8 GB RAM, CPU-only)**: Uses lightweight SQLite (`aptitudeiq.db`), NetworkX DAG (with stdlib fallback), cached embeddings, and Plotly charts.

## 3. Phased Implementation Checklist
- [x] Phase 1: Project audit, backup checkpoint (`rag_aptitude_solver_v1_backup.tar.gz`), and integration plan
- [ ] Phase 2–3: SQLite Student Learning Profile database & curated practice bank
- [ ] Phase 4: Intelligent Mistake Detection Engine
- [ ] Phase 5–6: Adaptive Difficulty, Topic Mastery, Concept Dependency Graph & Personalized Learning Path
- [ ] Phase 7: Validated Practice Question Generation & Pre/Post-Test Assessment Engine
- [ ] Phase 8–9: Unified 8-Section Streamlit UI (AptitudeIQ) & Analytics
- [ ] Phase 10: Comprehensive unit & integration tests (preserving all 35 original tests)
- [ ] Phase 11: Updated README, architecture docs, PDF reports & Interactive Delivery Portal
