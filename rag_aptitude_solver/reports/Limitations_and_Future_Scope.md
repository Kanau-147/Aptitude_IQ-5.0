# AptitudeIQ — Limitations and Future Scope

---

## 1. Honest System Boundaries & Disclosures

1. **Practice Mastery vs. Scientific IQ:** Topic Mastery (`0–100`) and Exam Readiness (`0–100`) measure observed performance inside AptitudeIQ (accuracy, difficulty, speed, coverage, mistake reduction, and consistency). They are learning progress indicators, not standardized psychometric IQ measurements.
2. **Confirmed vs. Probable Mistake Diagnosis:** When a student omits intermediate working steps, `core/mistakes.py` labels diagnoses explicitly as `probable` inferences rather than `confirmed` arithmetic traces.
3. **External API Dependencies for Cloud RAG:** Full semantic retrieval and live LLM reasoning require user-supplied `PINECONE_API_KEY`, `PINECONE_HOST`, and `GROQ_API_KEY` credentials in `.env`. Offline adaptive practice, mock exams, revision drills, mistake diagnostics, and readiness analytics work locally via SQLite even when cloud keys are absent.
4. **OCR Accuracy on Handwritten Notes:** Offline RapidOCR extracts printed screenshots and scanned PDFs reliably, but heavily stylized handwriting or low-DPI scans still benefit from user review in the editable extraction box before solving.
5. **Windows Verification Disclosure:** Syntax compilation and all 69 unit/regression tests were verified in the Linux build environment; final live execution with personal cloud keys on the target Windows laptop should follow the quickstart steps in `README.md`.

---

## 2. Future Scope & Planned Enhancements

- **Expanded Curated Bank Across Verbal & Reasoning:** Grow `data/practice_bank.json` with larger Reading Comprehension passages, Seating Arrangement multi-clue sets, and Data Interpretation chart/table bundles while keeping 100% math/scope verification.
- **Interactive Canvas & Timer Auto-Refresh:** Add optional `streamlit-autorefresh` live ticker support for zero-click countdown updates during active mock exams alongside manual/action-triggered auto-submission.
- **LaTeX Step-by-Step Export & PDF Exam Reports:** Support downloadable per-exam PDF diagnostic scorecards using the existing ReportLab pipeline.
- **Multi-Cohort Classroom Sync:** Optional institutional LMS/LTI export or encrypted multi-user authentication when deploying beyond a local single-workstation classroom setup.
