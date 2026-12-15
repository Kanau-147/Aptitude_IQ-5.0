# Security and Testing Report — AptitudeIQ

## 1. Security Controls Implemented & Verified

| Control | Implementation | Verification |
|---|---|---|
| Zero hardcoded secrets | Legacy `.env` keys excluded; `.env.example` contains placeholders only; `.gitignore` excludes `.env`, `*.db`, logs | Static check + `test_secret_redaction_and_safe_error` |
| SQLite injection & privacy defense | All SQLite queries in `core/student_db.py` use `?` parameterized bindings; non-PII `student_id`; student queries strictly filter by `student_id`; Teacher/Admin analytics aggregate without leaking private student logs | `tests/test_student_db.py` (`test_student_privacy_isolation_between_profiles`) |
| Safe math execution | AST operator/function whitelist + SymPy `parse_expr`; zero `eval()` or `exec()` | `tests/test_calculator.py` (`test_unsafe_expressions_rejected`, `test_symbolic_unsafe_rejection`) |
| Fail-closed Admin Auth | KB mutations, AI question approvals, and Concept Graph edits disable when `ADMIN_PASSWORD` is unset; constant-time `hmac.compare_digest` + `scrypt` | `tests/test_security.py` |
| AI Practice Quarantine | AI-generated questions are never auto-inserted into Pinecone KB; math-checked and stored in SQLite `generated_questions` with `approved_by_teacher=0` | `tests/test_question_gen_and_assessment.py` |
| Upload validation | Magic-byte header checks, extension allowlist, size ceiling, filename traversal sanitization | `tests/test_security.py` |

---

## 2. Automated Test Inventory (Offline Suite)

Executed via `python3 -m unittest discover -s rag_aptitude_solver/tests -t rag_aptitude_solver -v` (or `pytest -q`):

1. `tests/test_calculator.py` — 7 tests (AST arithmetic, fractions, aptitude helpers, SymPy dispatch + live SymPy env check, unsafe input rejection)
2. `tests/test_solver.py` — 6 tests (question validation, threshold gate, tool calls, citations, fallback, API failure handling)
3. `tests/test_retrieval.py` — 4 tests (hybrid vector+keyword re-ranking, core metadata scope, confidence levels)
4. `tests/test_ingestion.py` — 7 tests (NFKC cleaning, PDF cleaning, chunking, OCR fallback, duplicate replacement, 768-d check)
5. `tests/test_security.py` — 4 tests (admin auth fail-closed, scrypt, upload validation, secret redaction)
6. `tests/test_evaluation.py` — 7 tests (answer normalization, Recall@K, history persistence, `delete_source`, exports, syntax)
7. `tests/test_student_db.py` — 4 tests (ID sanitization, privacy isolation across profiles, quarantine approval, aggregate analytics)
8. `tests/test_mistakes.py` — 6 tests (8 mistake categories, AST arithmetic error confirmation, probable vs confirmed certainty, mocked LLM refinement)
9. `tests/test_adaptive_and_graph.py` — 4 tests (single-attempt mastery guard, consistent proficiency, gradual difficulty transitions, DAG cycle rejection, prerequisite-first learning paths)
10. `tests/test_question_gen_and_assessment.py` — 3 tests (verification of all 52 `practice_bank.json` math checks, AI generator validation/quarantine, Pre/Post-Test measured delta workflow & CSV/JSON exports)

**Total: 52 automated tests across 10 test modules.**
