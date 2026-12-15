# AptitudeIQ — Database & Dataset Inventory

This inventory summarizes all curated data stores, knowledge-base assets, evaluation sets, and Pinecone index specifications used by AptitudeIQ.

---

## 1. Curated Knowledge Base (`knowledge_base/` — 14 Markdown Files)

| Subject Category | Folder | Files |
| :--- | :--- | :--- |
| **Quantitative Aptitude** | `knowledge_base/aptitude/` | `averages_and_hcf_lcm.md`, `percentages.md`, `permutations_probability_clocks.md`, `profit_and_loss.md`, `ratio_and_proportion.md`, `simple_and_compound_interest.md`, `stocks_shares_races.md`, `time_and_work.md`, `time_speed_and_distance.md` (9 files) |
| **Logical Reasoning** | `knowledge_base/reasoning/` | `logical_reasoning_and_series.md` (1 file) |
| **Verbal Aptitude** | `knowledge_base/verbal/` | `verbal_ability.md` (1 file) |
| **Mathematics** | `knowledge_base/class_9_10/`, `puc_1/`, `puc_2/` | `class_9_10_mathematics.md`, `puc_1_mathematics.md`, `puc_2_mathematics.md` (3 files) |

- Verification statuses are tracked in `data/kb_verification.json` via `Admin / Teacher Dashboard` (never auto-marked verified for newly uploaded or AI-generated notes).

---

## 2. Verified Practice & Diagnostic Question Bank (`data/practice_bank.json` & SQLite `question_bank`)

- **Total Curated Questions:** **67** (100% validated against `core/calculator.py` and canonical 4-subject rules via `tests/test_question_gen_and_assessment.py`).
- **By Subject:**
  - `Quantitative Aptitude`: **43**
  - `Mathematics`: **14**
  - `Logical Reasoning`: **8**
  - `Verbal Aptitude`: **2**
- **By Assessment Role:**
  - `practice`: **47**
  - `pretest`: **10** (paired with post-test via `pair_group`)
  - `posttest`: **10**
- **By Difficulty:**
  - `Easy`: **28** | `Medium`: **24** | `Hard`: **15**

---

## 3. Evaluation Benchmark Datasets (`evaluation/`)

- **`evaluation/test_set.json` (24 Verified Questions):**
  - `Quantitative Aptitude`: **16** | `Mathematics`: **7** | `Logical Reasoning`: **1**
  - All topic names align with `core/topics.py` and `data/practice_bank.json`.
- **`evaluation/offtopic_set.json` (28 Out-of-Scope Rejection Cases):**
  - Covers **Physics (2)**, **Chemistry (3)**, **Biology (3)**, **History (3)**, Geography (2), Programming (2), General Knowledge (1), Literature (1), Medicine (1), Astronomy (1), Lifestyle (1), Travel (1), Music (1), Networking (1), Art (1), Career (1), Psychology (1), Technology (1), Photography (1).

---

## 4. Vector Database Specification (Pinecone)

- **Embedding Model:** `sentence-transformers/all-mpnet-base-v2` (local CPU execution)
- **Required Vector Dimension:** `768` (`EMBED_DIM=768`)
- **Required Similarity Metric:** `cosine` (enforced by `core/clients.py::verify_index_compatibility()`)
- **Metadata Fields:** `subject` (canonical 4-subject label, backward-compatible with legacy tags via `subject_filter_values()`), `topic`, `section`, `source`, `record_type` (`curated_note` / `question_bank`), `verified`, `chunk`.

---

## 5. Runtime Persistence Artifacts

- `data/aptitudeiq.db` — Primary SQLite database (auto-created & migrated on app startup).
- `data/backups/` — Timestamped SQLite backups created automatically prior to migrations.
- `data/history/history.jsonl` — Append-only JSONL history of solved Ask-Question turns.
- `data/catalog.json` — Cached Pinecone namespace catalog built by `core/topics.py::build_catalog()`.
