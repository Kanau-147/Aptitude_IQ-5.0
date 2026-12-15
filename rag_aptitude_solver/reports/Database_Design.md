# AptitudeIQ — Database Design (`data/aptitudeiq.db`)

AptitudeIQ uses a parameterized **SQLite 3** database (`data/aptitudeiq.db`, Schema Version **2**, 14 application tables) managed through idempotent migrations in `core/db_migrations.py` and typed CRUD helpers in `core/student_db.py`.

---

## 1. Safety, Privacy & Migration Guarantees

- **Automatic Pre-Migration Backup:** Before modifying any non-empty SQLite file, `migrate_db()` uses SQLite's online `Connection.backup()` API to snapshot a timestamped copy into `data/backups/`.
- **Parameterized Queries Only:** All reads and writes use `?` placeholders; user inputs are never interpolated into SQL strings.
- **Non-PII Isolation:** Student records are keyed by sanitized local `student_id` slugs (`demo-student`, `learner-02`, etc.) with foreign-key isolation across attempts, mastery, mistakes, paths, revisions, and exams.
- **Knowledge-Base Quarantine:** AI-generated questions live strictly inside `generated_questions` (`approved_by_teacher = 0`) and never enter Pinecone or practice/exam pools until approved by an admin.

---

## 2. Schema Table Summary (Version 2 — 14 Tables)

| Table | Primary Key | Purpose |
| :--- | :--- | :--- |
| `schema_migrations` | `version` | Tracks applied schema migration versions and timestamps. |
| `students` | `student_id` | Non-PII learner profile (`display_name`, `current_goal`, `current_profile`, `preferences_json`). |
| `attempts` | `id` | Every practice, pre/post-test, mock exam, and revision drill attempt with `subject`, `topic`, `difficulty`, `is_correct`, `time_taken_s`, `hints_used`, and mistake tags. |
| `mistake_records` | `mistake_id` | Structured diagnostic log per wrong attempt (`mistake_category`, `diagnosis_certainty`, `explanation`, `recommended_action`). |
| `topic_mastery` | `(student_id, topic)` | Observed `0–100` mastery score, status (`Learning`/`Improving`/`Proficient`), adaptive difficulty, streak, and `last_practiced`. |
| `question_bank` | `question_id` | SQLite mirror of curated verified questions (`data/practice_bank.json`) with canonical `subject`, `options_json`, `math_check_expr`, and `assessment_role`. |
| `generated_questions` | `id` | Quarantined AI-generated questions with `math_verification_expr`, `validation_status`, `approved_by_teacher`, and `approval_status`. |
| `assessments` | `id` | Diagnostic Pre-Test and Post-Test summary snapshots (`score_pct`, `weak_topics_json`, `topic_scores_json`, `avg_time_s`). |
| `learning_activities` | `id` | Logged sub-skill completions, revision drill runs, and Socratic hint sessions (`activity_type = 'socratic_hint'`). |
| `learning_paths` | `path_id` | Persisted prerequisite-ordered study steps (`UNIQUE(student_id, topic)`). |
| `revision_schedule` | `revision_id` | Spaced-repetition queue (`scheduled_date`, `revision_status`, `performance_score`, `interval_days`, `UNIQUE(student_id, topic, scheduled_date)`). |
| `exam_sessions` | `exam_id` | Timed mock exam sessions storing `question_ids_json`, `answers_json` (answers + config + section summary), `marked_json`, `status`, `score_pct`, and timing. |
| `concept_edges` | `(source_topic, target_topic)` | Directed prerequisite graph edges (`relationship_note`, `weight`) editable by teachers with cycle checking. |
| `solver_history` | `id` | SQLite mirror of solved Ask-Question queries (`question`, `subject`, `topic`, `final_answer`, `confidence`, `solution_json`). |

---

## 3. Manual Migration Command

```powershell
python scripts\migrate_db.py --dry-run   # Preview pending schema updates
python scripts\migrate_db.py             # Backup DB, migrate to v2, and sync question_bank
```
