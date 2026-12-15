# Architecture and Data Flow — AptitudeIQ

**Full Title:** AptitudeIQ: An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System  
**Tagline:** From solving questions to understanding how students learn.

---

## 1. Layered System Architecture

1. **Presentation Layer (`app.py` + `pages/`)**  
   Unified 8-section Streamlit workspace:
   - `Home / Ask Aptitude Question` (composes `pages/solve.py`, `pages/home.py`, `pages/history.py`)
   - `Practice & Quiz` (`pages/practice.py`)
   - `My Learning Dashboard` (`pages/learning_dashboard.py`)
   - `Mistake Analysis` (`pages/mistake_analysis.py`)
   - `Personalized Learning Path` (`pages/learning_path.py`)
   - `Topic Explorer` (`pages/topic_explorer.py`)
   - `Learning Analytics` (`pages/analytics.py`)
   - `Admin / Teacher Dashboard` (`pages/admin_teacher.py` embedding `knowledge_base.py`, `evaluation.py`, `settings.py`)

2. **RAG Question-Solving & Ingestion Layer (Original Pipeline Preserved)**  
   - `core/security.py`: Question validation, upload checks, fail-closed `ADMIN_PASSWORD`.
   - `core/ocr.py` & `core/ingest.py`: Offline RapidOCR + `pypdf` extraction, Unicode/header cleaning, chunking, deterministic ID upsert.
   - `core/retrieval.py` & `core/topics.py`: Hybrid semantic (Pinecone 768-d cosine) + keyword re-ranking + confidence calibration (`MIN_SCORE=0.45`).
   - `core/solver.py` & `core/calculator.py`: Strictly grounded prompt, AST-safe Python calculator + SymPy tools, inline citation verification.
   - `core/history.py` & `core/evaluation.py`: Persistent JSONL history and multi-metric RAG benchmark.

3. **Adaptive Learning Intelligence Layer (New Integrated Modules)**  
   - `core/student_db.py`: Parameterized SQLite persistence (`data/aptitudeiq.db`) storing non-PII profiles, attempts, mastery snapshots, learning activities, concept dependency edges, quarantined AI questions, and pre/post assessments.
   - `core/mistakes.py`: 8-category diagnostic classifier verifying arithmetic steps via `core/calculator.py` (`confirmed` when steps provided vs. `probable` when omitted).
   - `core/adaptive.py`: Documented 0–100 mastery formula with evidence ramp (`min(1.0, attempts/5.0)`) and smooth Easy/Medium/Hard transitions.
   - `core/concept_graph.py`: Directed Acyclic Graph (`networkx.DiGraph` with BFS/DFS fallback and cycle rejection) driving prerequisite-ordered learning paths.
   - `core/question_gen.py`: Grounded AI practice generator validated by `core/calculator.py` and quarantined (`approved_by_teacher=0`) until teacher approval.
   - `core/assessment.py`: Paired Pre-Test / Post-Test grading, weak-topic linking, and measured delta reporting with CSV/JSON exports.

---

## 2. End-to-End Learning Loop Data Flow

```text
[Student Question (Text / Photo OCR / PDF)]
        │
        ▼
[RAG Solver: Hybrid Pinecone Retrieval -> Groq LLM + Python/SymPy -> Citations + History]

-------------------------------------------------------------------------------

[Pre-Test / Adaptive Practice Question (practice_bank.json + teacher-approved AI)]
        │  (Student submits Answer + Optional Working Steps + Timing/Hints)
        ▼
[Mistake Analysis Engine] ──► Working steps checked by AST Calculator -> Confirmed vs Probable
        │
        ▼
[SQLite Student DB (aptitudeiq.db)] ──► Scoped by student_id
        │
        ├──► [Adaptive Mastery Engine] -> Updates 0-100 Score, Status, & Next Difficulty
        ├──► [Concept Dependency Graph] -> Schedules Missing Prerequisites Before Weak Topics
        ├──► [Learning Analytics] -> Plotly Charts & Measured Pre/Post-Test Deltas
        └──► [Teacher/Admin Dashboard] -> Anonymized Aggregate Stats & AI Question Review Queue
```
