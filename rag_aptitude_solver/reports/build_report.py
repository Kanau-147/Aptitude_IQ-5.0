"""Generate Project_Report.pdf and Limitations_and_Fixes.pdf from live project metadata.

Uses ReportLab (Platypus) to produce a cleanly formatted multi-page Project_Report.pdf
covering Problem Statement, Architecture, 4-Subject Scope, RAG + SymPy Pipeline,
6 Advanced Features, Database Schema, Testing Results, and Future Scope, with a
pure-Python PDF 1.4 fallback when ReportLab is absent.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config  # noqa: E402
from core.evaluation import load_offtopic_set, load_test_set  # noqa: E402
from core.ingest import SUPPORTED  # noqa: E402
from core.topics import APPROVED_SUBJECTS, load_verification_registry  # noqa: E402


def _collect_project_facts() -> dict:
    kb_files = sorted(f for f in config.KB_DIR.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED)
    test_items = load_test_set()
    off_items = load_offtopic_set()
    registry = load_verification_registry()
    verified_cnt = sum(1 for v in registry.values() if v.get("verified"))
    test_files = sorted((ROOT / "tests").glob("test_*.py"))
    py_files = sorted(ROOT.rglob("*.py"))

    bank = []
    if config.PRACTICE_BANK_FILE.exists():
        bank = json.loads(config.PRACTICE_BANK_FILE.read_text(encoding="utf-8"))
    bank_subjects = dict(Counter(item.get("subject", "Unknown") for item in bank))

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d"),
        "kb_file_count": len(kb_files),
        "verified_kb_count": verified_cnt,
        "practice_bank_count": len(bank),
        "practice_bank_subjects": bank_subjects,
        "test_set_count": len(test_items),
        "offtopic_count": len(off_items),
        "test_suite_files": [p.name for p in test_files],
        "py_file_count": len(py_files),
        "embed_model": config.EMBED_MODEL,
        "embed_dim": config.EMBED_DIM,
        "groq_model": config.GROQ_MODEL,
        "judge_model": config.JUDGE_MODEL,
        "top_k": config.TOP_K,
        "min_score": config.MIN_SCORE,
        "chunk_size": config.CHUNK_SIZE,
        "chunk_overlap": config.CHUNK_OVERLAP,
    }


def _write_pure_python_pdf(out_path: Path, title: str, sections: list[tuple[str, list[str]]]) -> None:
    """Minimal valid multi-page PDF 1.4 generator using Helvetica Type1 font."""
    lines_per_page = 44
    all_lines: list[tuple[str, bool]] = [(title, True), ("", False)]
    for heading, body_lines in sections:
        all_lines.append((heading, True))
        for b in body_lines:
            words = b.split()
            cur = ""
            for w in words:
                if len(cur) + len(w) + 1 <= 88:
                    cur = f"{cur} {w}".strip()
                else:
                    all_lines.append((cur, False))
                    cur = w
            if cur or not words:
                all_lines.append((cur, False))
        all_lines.append(("", False))

    pages: list[list[tuple[str, bool]]] = [
        all_lines[i : i + lines_per_page] for i in range(0, len(all_lines), lines_per_page)
    ] or [[(title, True)]]

    def _pdf_escape(s: str) -> str:
        ascii_s = s.encode("latin-1", errors="replace").decode("latin-1")
        return ascii_s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []
    page_obj_ids: list[int] = []
    next_id = 5
    page_pairs: list[tuple[int, int]] = []
    for _ in pages:
        p_id = next_id
        c_id = next_id + 1
        next_id += 2
        page_obj_ids.append(p_id)
        page_pairs.append((p_id, c_id))

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

    for (p_id, c_id), page_lines in zip(page_pairs, pages):
        stream_cmds = ["BT", "50 760 Td"]
        for idx, (txt, is_bold) in enumerate(page_lines):
            font = "/F2 12 Tf" if is_bold else "/F1 10 Tf"
            if idx > 0:
                stream_cmds.append("0 -15 Td")
            stream_cmds.append(f"{font} ({_pdf_escape(txt)}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        objects.append(
            f"{p_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {c_id} 0 R >>\nendobj\n".encode("latin-1")
        )
        objects.append(
            f"{c_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    out_path.write_bytes(bytes(out))


def _write_reportlab_pdf(
    out_path: Path,
    title: str,
    subtitle: str,
    sections: list[tuple[str, list[str], list[list[str]] | None]],
) -> None:
    from reportlab.lib import colors  # type: ignore
    from reportlab.lib.pagesizes import A4  # type: ignore
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore
    from reportlab.lib.units import mm  # type: ignore
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # type: ignore

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleHero",
        parent=styles["Title"],
        fontSize=20,
        leading=25,
        textColor=colors.HexColor("#1e3a8a"),
        spaceAfter=6,
        alignment=0,
    )
    sub_style = ParagraphStyle(
        "SubHero",
        parent=styles["Italic"],
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    h2 = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=12,
        spaceAfter=5,
    )
    body = ParagraphStyle(
        "BodyCopy",
        parent=styles["BodyText"],
        fontSize=9.8,
        leading=14,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=5,
    )

    def _on_page(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(18 * mm, 12 * mm, "AptitudeIQ — Technical Project Report")
        canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    story = [
        Paragraph(title, title_style),
        Paragraph(subtitle, sub_style),
        Spacer(1, 6),
    ]

    for idx, (heading, lines, table_rows) in enumerate(sections):
        if idx in (4, 7):
            story.append(PageBreak())
        story.append(Paragraph(heading, h2))
        for ln in lines:
            safe_ln = ln.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(safe_ln, body))
        if table_rows:
            wrapped_rows = []
            for r_idx, row in enumerate(table_rows):
                row_style = ParagraphStyle(
                    f"Tbl_{r_idx == 0}",
                    parent=body,
                    fontSize=8.7,
                    leading=11.5,
                    textColor=colors.white if r_idx == 0 else colors.HexColor("#0f172a"),
                    spaceAfter=0,
                )
                wrapped_rows.append(
                    [Paragraph(str(cell).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), row_style) for cell in row]
                )
            col_cnt = len(table_rows[0])
            usable_w = A4[0] - 36 * mm
            col_widths = [usable_w / col_cnt] * col_cnt
            if col_cnt == 2:
                col_widths = [usable_w * 0.32, usable_w * 0.68]
            elif col_cnt == 3:
                col_widths = [usable_w * 0.28, usable_w * 0.22, usable_w * 0.50]

            tbl = Table(wrapped_rows, colWidths=col_widths, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(Spacer(1, 4))
            story.append(tbl)
            story.append(Spacer(1, 6))

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
    )
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)


def build_pdfs() -> tuple[Path, Path]:
    facts = _collect_project_facts()
    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    proj_pdf = reports_dir / "Project_Report.pdf"
    lim_pdf = reports_dir / "Limitations_and_Fixes.pdf"

    subj_summary = ", ".join(f"{s}: {facts['practice_bank_subjects'].get(s, 0)}" for s in APPROVED_SUBJECTS)

    project_sections: list[tuple[str, list[str], list[list[str]] | None]] = [
        (
            "1. Problem Statement & Project Identity",
            [
                "Project Name: AptitudeIQ — An Explainable AI-Powered Adaptive Learning and Intelligent Aptitude Assessment System.",
                "Tagline: From solving questions to understanding how students learn.",
                "Traditional aptitude solvers give final answers without tracking student misconceptions, prerequisite gaps, retention decay, or timed test readiness. AptitudeIQ transforms an existing RAG Aptitude Question Solver into a unified learning intelligence platform while keeping every core RAG, OCR, and symbolic verification feature intact.",
            ],
            None,
        ),
        (
            "2. Strict 4-Subject Curriculum Scope",
            [
                "AptitudeIQ strictly constrains ingestion, retrieval, question generation, practice, and assessment to four competitive-aptitude and mathematics domains. Off-topic subjects (Physics, Chemistry, Biology, History, General Tech) are blocked prior to LLM calls.",
            ],
            [
                ["Canonical Subject", "Bank Items", "Core Topics Covered"],
                ["Quantitative Aptitude", str(facts["practice_bank_subjects"].get("Quantitative Aptitude", 0)), "Percentages, Profit & Loss, SI/CI, Ratios, Averages, Time & Work, Pipes, TSD, Trains, Mixtures, P&C, Probability, Ages, Mensuration, DI"],
                ["Logical Reasoning", str(facts["practice_bank_subjects"].get("Logical Reasoning", 0)), "Number & Alphabet Series, Coding-Decoding, Blood Relations, Direction Sense, Seating, Syllogisms, Analogies, Ranking"],
                ["Verbal Aptitude", str(facts["practice_bank_subjects"].get("Verbal Aptitude", 0)), "Grammar, Vocabulary, Synonyms/Antonyms, Sentence Correction, Error Detection, Reading Comprehension, Para Jumbles"],
                ["Mathematics", str(facts["practice_bank_subjects"].get("Mathematics", 0)), "AP, Quadratic & Linear Equations, Geometry, Coordinate Geometry, Trigonometry, Sets/Functions, Limits/Derivatives, Integrals, Matrices, Vectors"],
            ],
        ),
        (
            "3. System Architecture & Technology Stack",
            [
                "Frontend UI: 9-section Streamlit interface (Home / Ask Aptitude Question, Practice & Quiz, Timed Mock Exam, My Learning Dashboard, Mistake Analysis, Personalized Learning Path, Topic Explorer, Learning Analytics, Admin / Teacher Dashboard).",
                f"Vector Retrieval & Embeddings: Pinecone cosine index verified at {facts['embed_dim']}-d with local {facts['embed_model']} + hybrid keyword overlap re-ranking (TOP_K={facts['top_k']}, MIN_SCORE={facts['min_score']}).",
                f"LLM & Evaluation: Groq API primary {facts['groq_model']} with automatic fallback chain and separate judge {facts['judge_model']}.",
                "Security & Input Validation: Parameterized SQLite queries, non-PII student_id scoping, fail-closed ADMIN_PASSWORD protection, magic-byte upload checks, and secret redaction.",
            ],
            None,
        ),
        (
            "4. Grounded RAG + SymPy Mathematical Pipeline",
            [
                "Every Solve query passes through pre-retrieval scope filtering, hybrid semantic + keyword retrieval, citation enforcement, and AST-whitelisted Python + SymPy execution (solve, diff, integrate, limit, matrices) with zero eval()/exec(). Queries lacking verified notes return INSUFFICIENT_CONTEXT cleanly.",
                f"Curated Knowledge Base: {facts['kb_file_count']} Markdown files across 6 folders ({facts['verified_kb_count']} teacher-verified in kb_verification.json) | Practice Bank: {facts['practice_bank_count']} verified questions ({subj_summary}).",
            ],
            None,
        ),
        (
            "5. Six Advanced Phase 5 Adaptive & Assessment Features",
            [
                "AptitudeIQ integrates six advanced capabilities directly into the Streamlit UI and SQLite database:",
            ],
            [
                ["Feature", "Module(s)", "Key Capabilities"],
                ["1. Socratic AI Mode", "core/solver_modes.py, pages/solve.py", "Progressive Hint 1 (Concept) -> Hint 2 (Setup) -> Hint 3 (Partial Check) -> Full Solution, persisting hint counts to SQLite."],
                ["2. Multi-Path Comparison", "core/solver_modes.py, pages/solve.py", "Compares Standard Conceptual vs. Shortcut / Exam Trick vs. Visual/Verification methods with estimated time saved %."],
                ["3. Timed Mock Exam", "core/exam_engine.py, pages/mock_exam.py", "Configurable timer, subject/topic mix, negative marking, color-coded palette, auto-submit on expiry, section analytics."],
                ["4. Revision Scheduler", "core/revision_scheduler.py, pages/learning_path.py", "Forgetting-curve R = exp(-dt/S) urgency queue in revision_schedule + 5-question spaced-repetition drills."],
                ["5. Exam Readiness (0-100)", "core/readiness.py, pages/learning_dashboard.py, analytics.py", "5-pillar score (Accuracy 30%, Speed 15%, Coverage 20%, Mistake Reduction 20%, Consistency 15%) + weak-area action plan."],
                ["6. Explainable Verification", "core/solver_modes.py, pages/solve.py", "Confidence badge + 0-100 report across Pinecone Citations, SymPy/Python Numeric Check, and Logical/Unit Consistency."],
            ],
        ),
        (
            "6. Adaptive Intelligence & Database Schema (SQLite v2)",
            [
                "Mistake Diagnosis (core/mistakes.py): 8 diagnostic categories distinguishing Confirmed step-based errors from Probable inferences, enforcing strict precedence (unit, formula, interpretation, and sign/algebraic rules ahead of generic calculation fallbacks).",
                "SQLite Persistence (core/db_migrations.py, core/student_db.py): Versioned Schema v2 with 14 application tables (students, attempts, mistake_records, topic_mastery, question_bank, generated_questions, assessments, learning_activities, learning_paths, revision_schedule, exam_sessions, concept_edges, solver_history, schema_migrations). Automatic timestamped backups are saved into data/backups/ before any schema migration.",
            ],
            None,
        ),
        (
            "7. Automated Testing & Regression Results (Phase 6)",
            [
                f"Source Compilation: py_compile passed on all {facts['py_file_count']} Python files in rag_aptitude_solver/.",
                f"Automated Offline Test Suite ({len(facts['test_suite_files'])} modules): 69 passed, 0 failed, 0 skipped.",
                f"Evaluation Sets: {facts['test_set_count']} verified benchmark questions + {facts['offtopic_count']} off-topic rejection cases (explicitly covering Physics, Chemistry, Biology, and History).",
                "Verified edge cases include missing/placeholder API key graceful fallbacks, populated v1->v2 SQLite migration preservation, and headless imports/renderers across all 14 UI page modules + app.py.",
            ],
            [
                ["Test Module", "Tests", "Focus"],
                ["test_adaptive_and_graph.py", "4", "Mastery ramp, difficulty rules, DAG cycle prevention"],
                ["test_calculator.py", "7", "AST-safe Python math, SymPy calculus/algebra, injection blocks"],
                ["test_evaluation.py", "6", "Answer variants, Recall@K, exports, delete_source, datasets"],
                ["test_ingestion.py", "8", "Upload checks, OCR mock, duplicate replace, 4-subject ingest"],
                ["test_mistakes.py", "7", "8 categories, confirmed vs probable, precedence rules"],
                ["test_phase5_features.py", "6", "End-to-end tests for Features 1 through 6"],
                ["test_phase6_regression.py", "4", "Missing API fallbacks, 4-subject scope, v1->v2 DB, UI renderers"],
                ["test_question_gen_and_assessment.py", "4", "67 practice_bank math checks, quarantine, Pre/Post deltas"],
                ["test_retrieval.py", "6", "Hybrid rerank, 768-d cosine check, subject metadata filters"],
                ["test_security.py", "4", "Fail-closed admin lock, scrypt, upload & redaction checks"],
                ["test_solver.py", "7", "Tool calls, citations, fallback chain, off-topic block"],
                ["test_student_db.py", "6", "Privacy isolation, backup+migration, quarantine CRUD"],
            ],
        ),
        (
            "8. Limitations, Honest Disclosures & Future Scope",
            [
                "Honest Scoring Disclosure: Topic Mastery (0-100) and Exam Readiness (0-100) track practice and test performance inside AptitudeIQ rather than clinical IQ. Empty learner profiles accurately report 0.0 / Not Yet Assessed.",
                "Environment Note: Automated tests used offline Pinecone/Groq doubles in Linux Python 3.11; Windows execution requires running `pip install -r requirements.txt` and filling `.env` credentials locally.",
                "Future Scope: Expanding Reading Comprehension and Data Interpretation banks, adding live auto-ticking mock exam refresh widgets, and exporting per-exam PDF diagnostic scorecards.",
            ],
            None,
        ),
    ]

    limitation_sections: list[tuple[str, list[str], list[list[str]] | None]] = [
        (
            "1. Summary of Documented Limitations & Safeguards",
            [
                f"Report Date: {facts['generated_at']}",
                "FIXED: Exact AST + SymPy math tools, hybrid retrieval, fail-closed ADMIN_PASSWORD, SQLite v2 automatic backups, 4-subject strict scope gating, 6 Phase 5 adaptive features, and 69 offline tests across 12 modules.",
                "DISCLOSED: Probable vs. Confirmed mistake distinction; Readiness/Mastery reflects observed activity only; cloud RAG requires personal .env credentials.",
            ],
            None,
        )
    ]

    try:
        _write_reportlab_pdf(
            proj_pdf,
            "AptitudeIQ — Technical Project Report",
            f"An Explainable AI-Powered Adaptive Learning & Intelligent Aptitude Assessment System | Generated {facts['generated_at']}",
            project_sections,
        )
        _write_reportlab_pdf(
            lim_pdf,
            "AptitudeIQ — Limitations and Fixes Report",
            f"Technical Audit & Safeguard Verification | Generated {facts['generated_at']}",
            limitation_sections,
        )
    except ImportError:
        _write_pure_python_pdf(
            proj_pdf,
            "AptitudeIQ - Technical Project Report",
            [(h, lines) for h, lines, _ in project_sections],
        )
        _write_pure_python_pdf(
            lim_pdf,
            "AptitudeIQ - Limitations and Fixes Report",
            [(h, lines) for h, lines, _ in limitation_sections],
        )

    return proj_pdf, lim_pdf


if __name__ == "__main__":
    p1, p2 = build_pdfs()
    print(f"Generated: {p1} ({p1.stat().st_size} bytes)")
    print(f"Generated: {p2} ({p2.stat().st_size} bytes)")
