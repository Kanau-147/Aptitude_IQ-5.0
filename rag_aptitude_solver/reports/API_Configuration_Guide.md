# AptitudeIQ — API & Environment Configuration Guide

> **Security Rule:** Never hardcode real API keys, tokens, or passwords in code, reports, or Git. Store personal credentials exclusively in your local `.env` file (excluded by `.gitignore`).

---

## 1. Required `.env` Variables (Names Unchanged)

Copy `.env.example` to `.env` inside `rag_aptitude_solver/` and supply your own values:

| Variable | Required For | Default / Example | Notes |
| :--- | :--- | :--- | :--- |
| `GROQ_API_KEY` | LLM question solving, Socratic LLM hints, multi-path generation, AI practice question gen | `your_groq_api_key_here` | Free developer key from Groq Console. Automatic fallback chain tries `openai/gpt-oss-120b` -> `openai/gpt-oss-20b` -> `qwen/qwen3-32b` -> `llama-3.3-70b-versatile`. |
| `PINECONE_API_KEY` | Vector search & knowledge-base ingestion | `your_pinecone_api_key_here` | Required for RAG retrieval and `scripts/ingest_cli.py`. |
| `PINECONE_HOST` | Pinecone index endpoint URL | `https://your-index-host.pinecone.io` | Must point to a `768`-dimension, `cosine` metric index. |
| `PINECONE_INDEX` | Pinecone index name | `aptitude-rag` | Verified against `PINECONE_HOST` in Settings/Admin. |
| `ADMIN_PASSWORD` | Knowledge Base uploads/deletes, AI question approval, Concept Graph edits | *(empty = disabled)* | Fail-closed: admin mutations stay locked until set (plain text or `scrypt:` hash). |

---

## 2. Optional Tuning Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `PINECONE_NAMESPACE` | `__default__` | Namespace isolation inside Pinecone index. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Primary reasoning model. |
| `GROQ_FALLBACK_MODELS` | `openai/gpt-oss-20b,qwen/qwen3-32b,llama-3.3-70b-versatile` | Comma-separated fallback chain on rate limit / outage. |
| `JUDGE_MODEL` | `qwen/qwen3-32b` | Separate model used by RAG Groundedness evaluation to prevent self-judging bias. |
| `EMBED_MODEL` | `sentence-transformers/all-mpnet-base-v2` | Local Sentence-BERT model (768-d). |
| `EMBED_DIM` | `768` | Must match Pinecone index dimension (`768`). |
| `TOP_K` / `MIN_SCORE` / `HIGH_CONFIDENCE` | `6` / `0.45` / `0.55` | Retrieval count and hybrid confidence thresholds. |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `900` / `150` | Ingestion chunking window parameters. |
| `MAX_UPLOAD_MB` | `20` | Maximum allowed PDF/image/note upload size. |
| `APTITUDEIQ_DB_PATH` | `data/aptitudeiq.db` | Optional override path for SQLite storage. |

---

## 3. Setting Up Pinecone From Scratch

1. Create a **Serverless** Pinecone index named `aptitude-rag` with:
   - **Dimension:** `768`
   - **Metric:** `cosine`
2. Copy the Index Host URL into `PINECONE_HOST` and your key into `PINECONE_API_KEY`.
3. Ingest the 14 curated Markdown study notes:
   ```powershell
   python scripts\ingest_cli.py
   ```
4. Verify connectivity in the UI under **Admin / Teacher Dashboard → Settings & System Diagnostics**.

---

## 4. Offline Behavior When Keys Are Missing

- Adaptive **Practice & Quiz**, **Pre-Test / Post-Test Diagnostics**, **Timed Mock Exams**, **Mistake Analysis**, **Personalized Learning Path & Revision Drills**, **Topic Explorer**, and **Exam Readiness Analytics** all run **100% locally** using SQLite (`data/aptitudeiq.db`) without requiring Groq or Pinecone credentials.
- Unconfigured or placeholder `.env` keys fail fast cleanly (`PermanentAPIError`) without crashing Streamlit or leaking credentials in error banners or logs.
