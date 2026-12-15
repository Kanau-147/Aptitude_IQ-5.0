# AptitudeIQ — Testing & Regression Report (Phase 6)

> **Environment Note:** All automated tests below were executed in Python 3.11 inside the Linux development environment using offline test doubles (`tests/mocks.py`) for Pinecone/Groq and temporary SQLite files (`tempfile.TemporaryDirectory()`). Live Windows execution with personal `.env` credentials is left to final local verification on the target Windows machine.

---

## 1. Execution Summary

| Check | Scope | Result |
| :--- | :--- | :--- |
| **`py_compile` Syntax Verification** | All **60** `.py` files under `rag_aptitude_solver/` | **60 / 60 passed (0 errors)** |
| **Offline `unittest` Suite** | All **12** test modules (`tests/test_*.py`) | **69 passed, 0 failed, 0 skipped** |
| **Curated Practice Bank Verification** | `data/practice_bank.json` (**67** items) via `core/calculator.py` | **67 / 67 math & scope verified** |
| **Evaluation Scope Datasets** | `evaluation/test_set.json` (**24**) & `evaluation/offtopic_set.json` (**28**) | **100% 4-subject alignment & rejection verified** |

---

## 2. Per-Module Test Breakdown (69 Tests Across 12 Modules)

| Test Module | Count | Coverage Summary |
| :--- | :---: | :--- |
| `tests/test_adaptive_and_graph.py` | 4 | Topic Mastery (0–100) evidence ramp, smooth difficulty promotions/demotions, NetworkX/fallback DAG cycle checks, learning path generation |
| `tests/test_calculator.py` | 7 | AST-safe Python arithmetic, injection blocking (`eval`/`__import__`), SymPy symbolic equations, calculus (`diff`, `integrate`, `limit`), matrices |
| `tests/test_evaluation.py` | 6 | Numeric/fraction/ratio/root answer matching, Recall@K, JSONL history & CSV export, `delete_source`, mocked RAG evaluation, dataset & syntax validation |
| `tests/test_ingestion.py` | 8 | File validation, Markdown/TXT/PDF extraction, duplicate chunk replacement, OCR fallback, strict 4-subject ingestion enforcement |
| `tests/test_mistakes.py` | 7 | 8 mistake categories, `confirmed` vs. `probable` certainty, calculator equation tracing, Phase 4 precedence (formula/interpretation/sign before calculation fallback) |
| `tests/test_phase5_features.py` | 6 | Feature 1 Socratic hints + SQLite log; Feature 2 Multi-path comparison; Feature 3 Timed mock exam, palette & auto-submit; Feature 4 Revision queue & 5-Q drill; Feature 5 Readiness score & honesty baseline; Feature 6 Explainable verification report |
| `tests/test_phase6_regression.py` | 4 | Missing/placeholder API key graceful fallbacks, Physics/Chemistry/Biology/History rejection across RAG/question-gen/ingest, populated v1->v2 SQLite migration preservation & idempotency, end-to-end imports & renderers across all 14 `pages/*.py` modules + `app.py` |
| `tests/test_question_gen_and_assessment.py` | 4 | All 67 `practice_bank.json` math expressions, AI question generation math check & quarantine, paired Pre/Post-Test honest delta calculations |
| `tests/test_retrieval.py` | 6 | Vector+keyword hybrid reranking, confidence levels, scope filtering, canonical+legacy subject filters, Pinecone `768`-d + `cosine` verification |
| `tests/test_security.py` | 4 | Fail-closed `ADMIN_PASSWORD`, `scrypt:` verification, magic-byte & path-traversal upload checks, secret redaction |
| `tests/test_solver.py` | 7 | Invalid input rejection, below-threshold gating, tool calling, citation bounds checking, pre-LLM off-topic blocking, Groq model fallback & auth non-retry, safe error status |
| `tests/test_student_db.py` | 6 | Student ID sanitization, per-student privacy isolation, quarantine/approval workflow, learning activities, automatic v1->v2 migration backup & backfill, mistake/path/revision CRUD |
| **Total** | **69** | **69 Passed · 0 Failed · 0 Skipped** |

---

## 3. Command to Reproduce Locally

```bash
cd rag_aptitude_solver
python3 -m unittest discover -s tests -t . -v
```
