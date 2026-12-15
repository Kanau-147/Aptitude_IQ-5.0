"""Knowledge-base ingestion pipeline (Algorithm 1).

Pipeline steps:
1. Validate file extension and read text (PDF with pypdf + OCR fallback for scanned pages, MD, TXT).
2. Normalize Unicode (NFKC), replace ligatures/smart quotes, clean invisible characters.
3. Remove repeated headers/footers and standalone page numbers across multi-page PDFs.
4. De-hyphenate wrapped words and repair broken line wraps.
5. Chunk cleanly (heading-aware for Markdown; recursive paragraph->line->sentence->word for PDF/TXT).
6. Deduplicate chunks, attach rich topic/section/subject/verification metadata.
7. Generate 768-d Sentence-BERT embeddings in batches.
8. Delete prior chunks for the same source document (duplicate prevention) & upsert to Pinecone.
9. Verify indexing in Pinecone.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.clients import embed, get_index, with_retry
from core.config import load_settings
from core.logging_utils import get_logger
from core.ocr import ocr_pdf_pages
from core.topics import check_subject_scope, delete_source, detect_topic, is_note_verified, normalize_subject

logger = get_logger(__name__)

SUPPORTED: frozenset[str] = frozenset({".pdf", ".md", ".txt"})

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_PAGE_NUM_RE = re.compile(r"^\s*(?:page\s*\d+(?:\s*of\s*\d+)?|\d{1,4})\s*$", re.IGNORECASE)
_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\s*\n\s*([A-Za-z])")

ProgressCB = Callable[[str, float], None]


@dataclass
class ChunkRecord:
    chunk_id: str
    text: str
    topic: str
    section: str
    source: str
    subject: str
    page: int
    chunk_index: int
    verified: bool
    content_hash: str
    document_id: str = ""
    subtopic: str = ""
    content_type: str = "study_note"
    difficulty: str = "Foundational"
    version: str = "2.0"


@dataclass
class IngestResult:
    source: str
    topic: str
    subject: str
    pages: int
    ocr_pages: int
    chunks: int
    upserted: int
    removed_old: int
    verified_indexed: bool
    warnings: list[str] = field(default_factory=list)


def normalize_unicode_and_symbols(text: str) -> str:
    """Normalize Unicode ligatures, smart quotes, dashes, and invisible characters."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _ZERO_WIDTH_RE.sub("", text)
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00a0": " ",
        "\r\n": "\n",
        "\r": "\n",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text


def clean_pdf_pages(pages: list[str]) -> list[str]:
    """Remove repeated headers/footers, page numbers, hyphen breaks, and broken line wraps."""
    if not pages:
        return []

    normalized_pages = [normalize_unicode_and_symbols(p) for p in pages]
    top_lines: Counter[str] = Counter()
    bottom_lines: Counter[str] = Counter()

    if len(normalized_pages) >= 3:
        for p in normalized_pages:
            lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
            if lines:
                top_lines[lines[0]] += 1
                bottom_lines[lines[-1]] += 1

    min_repeat = max(2, len(normalized_pages) // 2)
    repeated_headers = {ln for ln, cnt in top_lines.items() if cnt >= min_repeat and len(ln) < 120}
    repeated_footers = {ln for ln, cnt in bottom_lines.items() if cnt >= min_repeat and len(ln) < 120}

    cleaned_pages: list[str] = []
    for p in normalized_pages:
        kept_lines: list[str] = []
        raw_lines = p.splitlines()
        for idx, line in enumerate(raw_lines):
            stripped = line.strip()
            if not stripped:
                kept_lines.append("")
                continue
            if _PAGE_NUM_RE.match(stripped):
                continue
            if idx == 0 and stripped in repeated_headers:
                continue
            if idx == len(raw_lines) - 1 and stripped in repeated_footers:
                continue
            kept_lines.append(line.rstrip())

        joined = "\n".join(kept_lines)
        joined = _HYPHEN_BREAK_RE.sub(r"\1\2", joined)
        # Re-join soft line breaks inside paragraphs while preserving blank-line paragraph breaks
        paragraphs = re.split(r"\n{2,}", joined)
        repaired_paras = []
        for para in paragraphs:
            lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
            if not lines:
                continue
            # Keep bullet/numbered lines separate
            if any(re.match(r"^([-*•]|\d+[.)])\s+", ln) for ln in lines):
                repaired_paras.append("\n".join(lines))
            else:
                repaired_paras.append(" ".join(lines))
        cleaned_pages.append("\n\n".join(repaired_paras).strip())
    return cleaned_pages


def clean_plain_text(text: str) -> str:
    """Clean Markdown or plain text files."""
    normalized = normalize_unicode_and_symbols(text)
    normalized = _HYPHEN_BREAK_RE.sub(r"\1\2", normalized)
    lines = [ln.rstrip() for ln in normalized.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def recursive_split(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Recursively split text by paragraph -> line -> sentence -> word with overlap."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    separators = ["\n\n", "\n", ". ", " "]
    chosen_parts: list[str] = [text]
    for sep in separators:
        parts = text.split(sep)
        if len(parts) > 1:
            chosen_parts = [p + (sep if sep == ". " and i < len(parts) - 1 else "") for i, p in enumerate(parts)]
            break

    chunks: list[str] = []
    current = ""
    for part in chosen_parts:
        part = part.strip()
        if not part:
            continue
        candidate = f"{current}\n\n{part}".strip() if current else part
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)
                overlap_tail = current[-chunk_overlap:].strip() if chunk_overlap > 0 else ""
                current = f"{overlap_tail} {part}".strip() if overlap_tail else part
            else:
                # Single piece exceeds chunk_size; hard slice safely
                step = max(1, chunk_size - chunk_overlap)
                for start in range(0, len(part), step):
                    piece = part[start : start + chunk_size].strip()
                    if piece:
                        chunks.append(piece)
                current = ""

            while len(current) > chunk_size:
                chunks.append(current[:chunk_size].strip())
                step = max(1, chunk_size - chunk_overlap)
                current = current[step:].strip()

    if current:
        chunks.append(current)
    return [c for c in chunks if len(c) >= 25]


def _derive_topic_and_subject(path: Path, text: str, explicit_topic: str | None = None, explicit_subject: str | None = None) -> tuple[str, str]:
    topic = (explicit_topic or "").strip()
    if not topic:
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("# ") and len(s) > 2:
                topic = s[2:].strip()
                break
    if not topic:
        topic = path.stem.replace("_", " ").replace("-", " ").strip().title()

    raw_subj = (explicit_subject or path.parent.name or "").strip()
    if raw_subj.lower() in ("", ".", "tmp", "temp", "general", "uploaded") or raw_subj.lower().startswith("tmp"):
        raw_subj = ""

    scope_res = check_subject_scope(text[:1500], explicit_subject=raw_subj, explicit_topic=topic)
    if not scope_res.allowed:
        raise ValueError(scope_res.reason)

    canonical_subject = normalize_subject(raw_subj, topic=topic) or detect_topic(f"{topic}\n{text[:800]}")["subject"]
    return topic, canonical_subject


def chunk_markdown(
    text: str,
    *,
    topic: str,
    source: str,
    subject: str,
    verified: bool,
    chunk_size: int,
    chunk_overlap: int,
) -> list[ChunkRecord]:
    """Heading-aware chunking for Markdown notes (keeps ## sections together when within limits)."""
    sections: list[tuple[str, str]] = []
    current_heading = "Overview"
    buf: list[str] = []

    for line in text.splitlines():
        if line.startswith("## "):
            body = "\n".join(buf).strip()
            if body:
                sections.append((current_heading, body))
            current_heading = line[3:].strip() or "Section"
            buf = []
        elif line.startswith("# "):
            continue
        else:
            buf.append(line)

    tail = "\n".join(buf).strip()
    if tail:
        sections.append((current_heading, tail))

    if not sections and text.strip():
        sections = [("Notes", text.strip())]

    src_hash = hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]
    doc_id = f"doc-{src_hash}"
    records: list[ChunkRecord] = []
    seen_hashes: set[str] = set()
    idx = 0

    for sec_title, sec_body in sections:
        pieces = [sec_body] if len(sec_body) <= max(chunk_size, 1400) else recursive_split(sec_body, chunk_size, chunk_overlap)
        for piece in pieces:
            if len(piece.strip()) < 25:
                continue
            full_text = f"Topic: {topic}\nSection: {sec_title}\n\n{piece.strip()}"
            chash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:16]
            if chash in seen_hashes:
                continue
            seen_hashes.add(chash)
            records.append(
                ChunkRecord(
                    chunk_id=f"kb-{src_hash}-{idx}",
                    text=full_text,
                    topic=topic,
                    section=sec_title,
                    source=source,
                    subject=subject,
                    page=1,
                    chunk_index=idx,
                    verified=verified,
                    content_hash=chash,
                    document_id=doc_id,
                    subtopic=sec_title,
                    content_type="study_note",
                    difficulty="Foundational",
                    version="2.0",
                )
            )
            idx += 1
    return records


def chunk_pages(
    pages: list[str],
    *,
    topic: str,
    source: str,
    subject: str,
    verified: bool,
    chunk_size: int,
    chunk_overlap: int,
) -> list[ChunkRecord]:
    """Chunk multi-page PDF/TXT documents using recursive splitting with deduplication."""
    src_hash = hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]
    doc_id = f"doc-{src_hash}"
    records: list[ChunkRecord] = []
    seen_hashes: set[str] = set()
    idx = 0

    for page_num, page_text in enumerate(pages, start=1):
        if not page_text.strip():
            continue
        pieces = recursive_split(page_text, chunk_size, chunk_overlap)
        for piece in pieces:
            full_text = f"Topic: {topic} (Page {page_num})\n\n{piece.strip()}"
            chash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()[:16]
            if chash in seen_hashes:
                continue
            seen_hashes.add(chash)
            records.append(
                ChunkRecord(
                    chunk_id=f"kb-{src_hash}-{idx}",
                    text=full_text,
                    topic=topic,
                    section=f"Page {page_num}",
                    source=source,
                    subject=subject,
                    page=page_num,
                    chunk_index=idx,
                    verified=verified,
                    content_hash=chash,
                    document_id=doc_id,
                    subtopic=f"Page {page_num}",
                    content_type="study_note",
                    difficulty="Foundational",
                    version="2.0",
                )
            )
            idx += 1
    return records


def extract_document(path: Path) -> tuple[list[str], int, list[str]]:
    """Extract text pages from .md, .txt, or .pdf (using OCR automatically on scanned pages)."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported document format '{ext}'. Supported: {', '.join(sorted(SUPPORTED))}")

    warnings: list[str] = []
    if ext in (".md", ".txt"):
        raw = path.read_text(encoding="utf-8", errors="replace")
        return [clean_plain_text(raw)], 0, warnings

    # PDF extraction via pypdf + RapidOCR fallback for empty/scanned pages
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise RuntimeError("pypdf is required for PDF extraction. Run: pip install pypdf") from exc

    pdf_bytes = path.read_bytes()
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError(f"'{path.name}' is not a valid PDF file.")

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError(f"'{path.name}' is password-protected and cannot be read.") from exc

    raw_pages: list[str] = []
    scanned_indices: list[int] = []
    for i, page in enumerate(reader.pages):
        txt = (page.extract_text() or "").strip()
        raw_pages.append(txt)
        if len(txt) < 30:
            scanned_indices.append(i)

    ocr_count = 0
    if scanned_indices:
        try:
            ocr_map = ocr_pdf_pages(pdf_bytes, page_indices=scanned_indices)
            for idx, ocr_txt in ocr_map.items():
                if ocr_txt:
                    raw_pages[idx] = ocr_txt
                    ocr_count += 1
            if ocr_count:
                warnings.append(
                    f"Performed offline OCR on {ocr_count} scanned PDF page(s). Diagrams and handwriting may not be captured."
                )
        except Exception as exc:
            warnings.append(f"Skipped OCR on {len(scanned_indices)} low-text page(s): {exc}")

    cleaned = clean_pdf_pages(raw_pages)
    if not any(p.strip() for p in cleaned):
        raise ValueError(f"No readable text could be extracted from '{path.name}'.")
    return cleaned, ocr_count, warnings


def prepare_chunks(
    path: Path,
    *,
    source: str | None = None,
    topic: str | None = None,
    subject: str | None = None,
) -> tuple[list[ChunkRecord], str, str, int, int, list[str]]:
    """Run extraction, cleaning, and chunking locally without touching Pinecone."""
    s = load_settings()
    src_name = source or path.name
    pages, ocr_pages, warnings = extract_document(path)
    joined_sample = "\n".join(pages[:2])
    resolved_topic, resolved_subject = _derive_topic_and_subject(path, joined_sample, topic, subject)
    verified = is_note_verified(src_name)

    if path.suffix.lower() == ".md":
        chunks = chunk_markdown(
            pages[0],
            topic=resolved_topic,
            source=src_name,
            subject=resolved_subject,
            verified=verified,
            chunk_size=s.chunk_size,
            chunk_overlap=s.chunk_overlap,
        )
    else:
        chunks = chunk_pages(
            pages,
            topic=resolved_topic,
            source=src_name,
            subject=resolved_subject,
            verified=verified,
            chunk_size=s.chunk_size,
            chunk_overlap=s.chunk_overlap,
        )

    if not chunks:
        raise ValueError(f"No usable text chunks produced from '{src_name}'.")
    return chunks, resolved_topic, resolved_subject, len(pages), ocr_pages, warnings


def ingest_file(
    path: Path,
    *,
    source: str | None = None,
    topic: str | None = None,
    subject: str | None = None,
    progress: ProgressCB | None = None,
    index: Any | None = None,
) -> IngestResult:
    """Ingest a single document into Pinecone and verify indexing."""
    s = load_settings()
    src_name = source or path.name

    if progress:
        progress(f"Extracting & cleaning {src_name}…", 0.15)
    chunks, resolved_topic, resolved_subject, page_count, ocr_pages, warnings = prepare_chunks(
        path, source=src_name, topic=topic, subject=subject
    )

    if progress:
        progress(f"Embedding {len(chunks)} chunks (Sentence-BERT)…", 0.45)
    vectors = embed([c.text for c in chunks], batch_size=64)

    idx = index or get_index()
    ns = s.pinecone_namespace

    if progress:
        progress(f"Checking for previous versions of {src_name}…", 0.65)
    removed_old = delete_source(src_name, index=idx)

    if progress:
        progress(f"Upserting {len(chunks)} vectors to Pinecone…", 0.80)
    upserted = 0
    for k in range(0, len(chunks), 100):
        batch = []
        for ch, vec in zip(chunks[k : k + 100], vectors[k : k + 100]):
            batch.append(
                {
                    "id": ch.chunk_id,
                    "values": vec,
                    "metadata": {
                        "document_id": ch.document_id or f"doc-{hashlib.sha1(ch.source.encode('utf-8')).hexdigest()[:12]}",
                        "chunk_id": ch.chunk_id,
                        "text": ch.text,
                        "topic": ch.topic,
                        "subtopic": ch.subtopic or ch.section,
                        "section": ch.section,
                        "source": ch.source,
                        "subject": ch.subject,
                        "content_type": ch.content_type,
                        "difficulty": ch.difficulty,
                        "page": ch.page,
                        "chunk": ch.chunk_index,
                        "record_type": "curated_note",
                        "verified": ch.verified,
                        "content_hash": ch.content_hash,
                        "embedding_model": s.embed_model,
                        "version": ch.version,
                    },
                }
            )
        with_retry(lambda b=batch: idx.upsert(vectors=b, namespace=ns), operation="pinecone.upsert")
        upserted += len(batch)

    # Verify indexing of first & last chunk IDs
    verify_ids = [chunks[0].chunk_id] if len(chunks) == 1 else [chunks[0].chunk_id, chunks[-1].chunk_id]
    fetched = with_retry(lambda: idx.fetch(ids=verify_ids, namespace=ns), operation="pinecone.verify")
    verified_indexed = all(vid in (getattr(fetched, "vectors", {}) or {}) for vid in verify_ids)

    if progress:
        progress(f"Indexed {src_name} ({upserted} vectors).", 1.0)

    logger.info("Ingested '%s' -> topic='%s', chunks=%d, removed_old=%d", src_name, resolved_topic, upserted, removed_old)
    return IngestResult(
        source=src_name,
        topic=resolved_topic,
        subject=resolved_subject,
        pages=page_count,
        ocr_pages=ocr_pages,
        chunks=len(chunks),
        upserted=upserted,
        removed_old=removed_old,
        verified_indexed=verified_indexed,
        warnings=warnings,
    )


def ingest_folder(
    folder: Path,
    *,
    progress: ProgressCB | None = None,
    index: Any | None = None,
) -> list[IngestResult]:
    """Recursively ingest all supported files in `folder`."""
    files = sorted(f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED)
    if not files:
        raise FileNotFoundError(f"No supported knowledge-base files found in {folder}.")

    results: list[IngestResult] = []
    total = len(files)
    for idx_num, fpath in enumerate(files, start=1):
        sub_subject = fpath.parent.name if fpath.parent != folder else "general"
        if progress:
            progress(f"[{idx_num}/{total}] Indexing {fpath.name}…", (idx_num - 1) / total)
        res = ingest_file(fpath, source=fpath.name, subject=sub_subject, index=index)
        results.append(res)
    if progress:
        progress(f"Completed indexing {total} files.", 1.0)
    return results
