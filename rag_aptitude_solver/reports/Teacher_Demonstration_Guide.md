# Teacher & Evaluator Demonstration Guide — AptitudeIQ

**Project Name:** AptitudeIQ — *An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System*  
**Tagline:** *From solving questions to understanding how students learn.*

## 5-Minute Live Walkthrough Script

### Minute 1 — Preserved Grounded RAG Question Solving (`Home / Ask Aptitude Question`)
1. Open `http://localhost:8501` and stay on **Home / Ask Aptitude Question**.
2. Ask a textbook or placement problem (or upload a cropped screenshot/PDF).
3. Show the retrieved source chunks, citation tags `[1]`, exact Python/SymPy Calculator Verification Log, and retrieval-based confidence banner.
4. Ask an off-topic question (e.g., *"Who won the World Cup?"*) to demonstrate honest refusal (`INSUFFICIENT_CONTEXT`).

### Minute 2 — Adaptive Practice & Explainable Mistake Detection (`Practice & Quiz`)
1. Switch to **Practice & Quiz -> Adaptive Practice Mode**.
2. Intentionally submit an incorrect Compound Interest answer (e.g., using Simple Interest `1600` instead of `1680`) **with working steps** (`SI = 8000 * 10 * 2 / 100 = 1600`). Show how AptitudeIQ marks the diagnosis **CONFIRMED** (`Incorrect formula selection`) and explains *What went wrong*, *Why*, and *Correct method*.
3. Submit a wrong answer **without working steps** to show the system honestly flags it as a **PROBABLE** inference rather than claiming certainty.
4. Notice Topic Mastery updates smoothly and does **not** abruptly drop or falsely jump to 100% after one problem.

### Minute 3 — Concept Dependency Graph & Personalized Learning Path (`Topic Explorer` & `Personalized Learning Path`)
1. Open **Topic Explorer** to inspect the interactive Concept Dependency Graph (e.g., *Percentages* -> *Simple Interest* -> *Compound Interest*).
2. Open **Personalized Learning Path** to show why *Percentages* / *Simple Interest* are scheduled before *Compound Interest*, along with the 5-step sub-skill roadmap.

### Minute 4 — Diagnostic Pre-Test, Analytics, & Post-Test Comparison (`Learning Analytics`)
1. Show a completed **Pre-Test** baseline and **Post-Test** comparison on **Learning Analytics** (with Plotly charts and downloadable CSV/JSON deltas). Point out that comparisons show measured scores only and never fabricate gains.

### Minute 5 — Teacher / Admin Oversight (`Admin / Teacher Dashboard`)
1. Open **Admin / Teacher Dashboard** to demonstrate:
   - Anonymized aggregate class analytics & mistake patterns.
   - AI-generated practice question quarantine (validated with AST calculator/SymPy and held at `approved_by_teacher=False` until admin unlock).
   - Cycle-checked Concept Graph prerequisite editor.
   - Preserved Knowledge Base verification/upload/deletion, RAG Evaluation runner, and Settings health checks.
