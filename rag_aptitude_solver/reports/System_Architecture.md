# AptitudeIQ — System Architecture

> **Project:** AptitudeIQ — An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System

---

## 1. Layered Architecture Overview

AptitudeIQ uses a modular 4-layer architecture built around a strict 4-subject curriculum boundary (`Quantitative Aptitude`, `Logical Reasoning`, `Verbal Aptitude`, `Mathematics`):

1. **Presentation Layer (`app.py`, `pages/*.py`)**
   - 9-section Streamlit web interface preserving the original RAG Solver (`Home / Ask Aptitude Question`) alongside `Practice & Quiz`, `Timed Mock Exam`, `My Learning Dashboard`, `Mistake Analysis`, `Personalized Learning Path`, `Topic Explorer`, `Learning Analytics`, and `Admin / Teacher Dashboard`.
   - Scopes learner queries and views by local non-PII `student_id`.
2. **RAG & Verification Layer (`core/topics.py`, `core/retrieval.py`, `core/solver.py`, `core/solver_modes.py`, `core/calculator.py`, `core/ingest.py`, `core/ocr.py`)**
   - **Pre-Retrieval Scope Gate:** `check_subject_scope()` rejects out-of-scope subjects (Physics, Chemistry, Biology, History, etc.) before calling embeddings or Groq LLMs.
   - **Hybrid Retrieval:** Combines `sentence-transformers/all-mpnet-base-v2` (768-d cosine vectors in Pinecone) with keyword overlap re-ranking and canonical + legacy subject metadata filtering.
   - **Tool-Verified Solver:** Executes numeric/symbolic arithmetic through an AST-whitelisted Python calculator + SymPy (`solve`, `diff`, `integrate`, `limit`, `Matrix`) with zero `eval()`/`exec()`.
   - **Advanced Solver Modes:** Supports Direct Solving, Socratic AI progressive hints (`Hint 1 -> Hint 2 -> Hint 3 -> Reveal`), Multi-Path Solution Comparison (Standard vs. Shortcut vs. Verification), and 3-pillar Explainable Verification (`Pinecone Citation Grounding`, `SymPy/Python Numeric Check`, `Logical & Unit Consistency`).
3. **Adaptive Intelligence & Assessment Layer (`core/mistakes.py`, `core/adaptive.py`, `core/concept_graph.py`, `core/question_gen.py`, `core/assessment.py`, `core/exam_engine.py`, `core/revision_scheduler.py`, `core/readiness.py`)**
   - **Mistake Diagnosis:** 8 diagnostic categories with strict precedence (Unit -> Formula -> Interpretation -> Sign/Algebraic -> Logical -> Rounding -> Generic Calculation -> Conceptual), distinguishing **confirmed** (working steps provided) vs. **probable** inferences.
   - **Adaptive Difficulty & Mastery:** `0–100` mastery score factoring weighted accuracy, recent streak, evidence ramp, mistake penalties, and hint penalties.
   - **Concept Dependency Graph & Revision Scheduler:** NetworkX DAG (with stdlib BFS/DFS fallback) + forgetting-curve retention model ($R = e^{-\Delta t / S}$) driving 5-question spaced-repetition drills.
   - **Timed Mock Exam & Readiness Engine:** Configurable timed simulations with question palette, negative marking, auto-submit on expiry, and 5-pillar `0–100` Exam Readiness score.
4. **Persistence & Security Layer (`core/db_migrations.py`, `core/student_db.py`, `core/security.py`, `core/clients.py`, `core/config.py`)**
   - Parameterized SQLite database (`data/aptitudeiq.db`, Schema v2, 14 tables) with automatic pre-migration backups in `data/backups/`.
   - Fail-closed `ADMIN_PASSWORD` gate, magic-byte file upload validation, secret redaction in logs, and separate SQLite quarantine (`approved_by_teacher = 0`) for AI-generated questions.

---

## 2. End-to-End Request & Learning Data Flow

```text
Student Question / Image / PDF
  ├──► OCR / Text Extraction (RapidOCR / pypdf)
  ├──► Subject Scope & Input Guard (4 Approved Subjects Only)
  ├──► Hybrid Retrieval (Pinecone 768-d cosine + keyword rerank)
  ├──► Solver Mode Branch:
  │      ├── Direct / Multi-Path ──► Groq + Python AST/SymPy ──► Verification Report
  │      └── Socratic AI Mode   ──► Hint 1 -> Hint 2 -> Hint 3 -> SQLite Hint Log
  └──► Persistent History (history.jsonl + SQLite solver_history)

Adaptive Practice / Mock Exam / Revision Drill
  ├──► Question Pool (SQLite question_bank + teacher-approved AI questions)
  ├──► Grading + Mistake Diagnosis (core/mistakes.py)
  ├──► Parameterized Writes (attempts, mistake_records, topic_mastery, exam_sessions)
  └──► Analytics Feedback Loop:
         ├── Forgetting Curve Queue (revision_schedule)
         ├── Concept Prerequisite Path (learning_paths)
         └── Composite Readiness Score (core/readiness.py)
```
