# AptitudeIQ — User & Instructor Guide

> **Tagline:** *From solving questions to understanding how students learn.*

---

## 1. Navigation & Core Workflows (9 Sections)

### 1. Home / Ask Aptitude Question (RAG Solver)
- **Direct Step-by-Step Solver:** Type a Quantitative Aptitude, Logical Reasoning, Verbal Aptitude, or Mathematics question (or upload a PNG/JPG image or PDF via offline RapidOCR). Retrieve curated notes from Pinecone and verify math via Python AST + SymPy.
- **Feature 1 — Socratic AI Mode (Guided Hints):** Switch Tutoring Mode to *Socratic AI Mode (Guided Hints)* to walk through **Hint 1 (Concept/Formula)** → **Hint 2 (Equation Setup)** → **Hint 3 (Partial Calculation)** before revealing the full verified solution. Hint progress logs automatically to SQLite.
- **Feature 2 — Compare Multiple Solution Paths:** Compare *Standard Conceptual Method*, *Shortcut / Exam Trick Method*, and *Visual & Verification Method* side-by-side with estimated solve seconds and `% time saved`.
- **Feature 6 — Explainable Answer Verification:** Inspect the Verification Score (`0–100`) and badge covering *Pinecone Citation Grounding*, *SymPy / Python Numeric Check*, and *Logical & Unit Consistency*.

### 2. Practice & Quiz (Adaptive Practice + Pre/Post-Test Diagnostics)
- Practice across curated questions calibrated automatically (`Easy` / `Medium` / `Hard`) from your SQLite `topic_mastery`.
- Run paired **Diagnostic Pre-Tests** and **Post-Tests** to measure true score, pacing, and error deltas without score fabrication.

### 3. Timed Mock Exam (Feature 3)
- Configure exam title, subject mix (`all` or any of the 4 approved subjects), optional topics, question count (`5–25`), duration (`5–60` minutes), and negative marking (`0.0 / 0.25 / 0.33 / 0.5`).
- Navigate via the color-coded **Question Palette** (`Answered`, `Marked for Review`, `Answered & Marked`, `Unanswered`). Expired timers auto-submit and persist section-wise analytics to `exam_sessions`.

### 4. My Learning Dashboard & 5. Mistake Analysis
- Switch or create local non-PII learner profiles (`student_id`), update focus goals, view **Exam Readiness Intelligence (`0–100`)**, and inspect your Weak-Area Action Plan.
- Inspect mistakes classified into 8 diagnostic categories with explicit **Confirmed** (working steps provided) vs. **Probable** certainty badges.

### 6. Personalized Learning Path & Revision Scheduler (Feature 4)
- **Adaptive Concept Roadmap:** Follow prerequisite topics ordered ahead of weak dependent topics and check off sub-skills.
- **Revision Scheduler & 5-Question Drill:** Review forgetting-curve retention (`%`) and urgency scores, then launch targeted 5-question spaced-repetition drills that update review intervals (`revision_schedule`).

### 7. Topic Explorer & 8. Learning Analytics
- Visualize the interactive Concept Dependency DAG and curated study notes (`Topic Explorer`).
- Inspect 5-pillar Readiness Intelligence charts, subject coverage, topic accuracy, cumulative trend lines, and CSV/JSON Pre/Post-Test exports (`Learning Analytics`).

### 9. Admin / Teacher Dashboard
- Unlock administrative mutations with `ADMIN_PASSWORD` to upload/delete Markdown/PDF/TXT study notes, mark notes teacher-verified, approve or reject quarantined AI-generated questions, edit Concept Graph edges (with cycle protection), run live RAG benchmarks, or verify API connectivity.
