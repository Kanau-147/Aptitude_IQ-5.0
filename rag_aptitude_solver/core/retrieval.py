"""Hybrid retrieval engine combining Pinecone semantic search, keyword re-ranking, and metadata filtering."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.clients import embed, get_index, with_retry
from core.config import Settings, load_settings
from core.topics import (
    APPROVED_SUBJECTS,
    CORE_SUBJECT_CATEGORIES,
    detect_topic,
    detect_topics,
    is_note_verified,
    normalize_subject,
    subject_filter_values,
)

_STOPWORDS = frozenset(
    {
        "the", "is", "at", "which", "on", "a", "an", "and", "or", "in", "to", "of", "for",
        "from", "by", "with", "as", "that", "this", "find", "what", "how", "calculate",
        "evaluate", "solve", "value", "if", "then", "than", "are", "was", "were", "be",
        "rs", "rupees", "per", "will", "they", "their", "into",
    }
)


@dataclass
class RetrievedChunk:
    chunk_id: str
    topic: str
    section: str
    source: str
    subject: str
    text: str
    vector_score: float
    keyword_score: float
    hybrid_score: float
    record_type: str  # "curated_note" | "question_bank"
    verified: bool
    subtopic: str = ""
    document_id: str = ""
    content_type: str = ""

    @property
    def score(self) -> float:
        return self.vector_score

    @property
    def is_curated_note(self) -> bool:
        return self.record_type == "curated_note"


@dataclass
class RetrievalOutput:
    chunks: list[RetrievedChunk]
    detected_topic: str
    detected_subject: str
    best_vector_score: float
    best_note_score: float
    confidence: str  # "high" | "medium" | "low"
    confidence_reason: str
    sufficient: bool
    retrieval_ms: float
    warnings: list[str] = field(default_factory=list)


def tokenize_keywords(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def compute_keyword_overlap(query_tokens: set[str], candidate_text: str, topic: str, section: str) -> float:
    """Return normalized keyword overlap in [0.0, 1.0], weighting topic/section matches."""
    if not query_tokens:
        return 0.0
    body_tokens = tokenize_keywords(candidate_text)
    header_tokens = tokenize_keywords(f"{topic} {section}")

    body_hits = len(query_tokens & body_tokens)
    header_hits = len(query_tokens & header_tokens)
    weighted = (body_hits + 0.5 * header_hits) / max(len(query_tokens), 1)
    return min(1.0, weighted)


def calibrate_confidence(chunks: list[RetrievedChunk], min_score: float, high_threshold: float) -> tuple[str, str]:
    """Derive evidence-based confidence purely from retrieval quality (never LLM self-report)."""
    notes = [c for c in chunks if c.is_curated_note]
    if not notes:
        return (
            "low",
            "No curated formula notes matched above threshold; only reference question-bank records were retrieved. Verify carefully.",
        )

    best_note = max(c.vector_score for c in notes)
    verified_notes = [c for c in notes if c.verified]
    if best_note >= high_threshold and len(notes) >= 2:
        if verified_notes:
            return (
                "high",
                "Strong matching teacher-verified formula notes and solved examples were retrieved. (Still review steps; confidence is not a guarantee.)",
            )
        return (
            "high",
            "Strong matching curated formula notes were retrieved (note: pending teacher verification). Review steps before submitting.",
        )

    if best_note >= min_score:
        return (
            "medium",
            "Partial matching educational notes were found. Verify intermediate steps and formulas.",
        )

    return (
        "low",
        "Weak educational context match. Consider uploading notes for this topic before relying on the answer.",
    )


def _match_to_chunk(m: Any) -> RetrievedChunk:
    md = getattr(m, "metadata", None) or {}
    is_note = ("chunk" in md) or (md.get("record_type") == "curated_note")
    record_type = "curated_note" if is_note else "question_bank"
    text = str(md.get("text") or md.get("question") or "").strip()
    topic = str(md.get("topic") or "General")
    section = str(md.get("section") or ("Reference Question" if not is_note else ""))
    source = str(md.get("source") or ("Question Bank (unanswered reference)" if not is_note else f"{topic}.md"))
    raw_subject = str(md.get("subject") or "")
    subject = normalize_subject(raw_subject, topic=topic) or raw_subject or ("general" if is_note else "question_bank")
    verified = bool(md.get("verified", False)) or (is_note and is_note_verified(source))
    vscore = float(getattr(m, "score", 0.0) or 0.0)
    return RetrievedChunk(
        chunk_id=str(md.get("chunk_id") or getattr(m, "id", "")),
        topic=topic,
        section=section,
        source=source,
        subject=subject,
        text=text,
        vector_score=vscore,
        keyword_score=0.0,
        hybrid_score=vscore,
        record_type=record_type,
        verified=verified,
        subtopic=str(md.get("subtopic") or section),
        document_id=str(md.get("document_id") or ""),
        content_type=str(md.get("content_type") or ("study_note" if is_note else "question_bank")),
    )


def rerank_hybrid(
    query: str,
    candidates: list[RetrievedChunk],
    detected_topic: str,
    top_k: int,
    detected_topics: list[str] | None = None,
) -> list[RetrievedChunk]:
    """Deduplicate and re-rank retrieved candidates using vector similarity + keyword overlap + multi-topic diversity."""
    query_tokens = tokenize_keywords(query)
    deduped: dict[str, RetrievedChunk] = {}
    topic_targets = [t.lower() for t in (detected_topics or [detected_topic]) if t]

    for c in candidates:
        key = c.chunk_id or c.text[:120]
        kw = compute_keyword_overlap(query_tokens, c.text, c.topic, c.section)
        header_and_body = f"{c.section} {c.text[:240]}".lower()
        topic_bonus = 0.04 if any(t in header_and_body or t in c.topic.lower() for t in topic_targets) else 0.0
        note_bonus = 0.05 if c.is_curated_note else 0.0
        hybrid = (0.78 * c.vector_score) + (0.17 * kw) + topic_bonus + note_bonus

        updated = RetrievedChunk(
            chunk_id=c.chunk_id,
            topic=c.topic,
            section=c.section,
            source=c.source,
            subject=c.subject,
            text=c.text,
            vector_score=c.vector_score,
            keyword_score=kw,
            hybrid_score=round(hybrid, 4),
            record_type=c.record_type,
            verified=c.verified,
            subtopic=c.subtopic,
            document_id=c.document_id,
            content_type=c.content_type,
        )
        prev = deduped.get(key)
        if prev is None or updated.hybrid_score > prev.hybrid_score:
            deduped[key] = updated

    ranked = sorted(deduped.values(), key=lambda x: x.hybrid_score, reverse=True)
    if len(topic_targets) <= 1 or len(ranked) <= top_k:
        return ranked[:top_k]

    # Diversity pass for multi-topic queries: take top chunk per source first, then fill up to top_k
    selected: list[RetrievedChunk] = []
    seen_ids: set[str] = set()
    seen_sources: set[str] = set()
    for c in ranked:
        src_key = c.source or c.topic
        if src_key not in seen_sources:
            seen_sources.add(src_key)
            selected.append(c)
            seen_ids.add(c.chunk_id or c.text[:120])
            if len(selected) >= top_k:
                return selected
    for c in ranked:
        cid = c.chunk_id or c.text[:120]
        if cid not in seen_ids:
            selected.append(c)
            seen_ids.add(cid)
            if len(selected) >= top_k:
                break
    return selected


def _stem_token(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("es") and not tok.endswith(("ses", "xes")):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _load_local_kb_chunks(kb_dir: Path) -> list[dict[str, Any]]:
    if not kb_dir.exists():
        return []
    chunks: list[dict[str, Any]] = []
    for md_file in sorted(kb_dir.rglob("*.md")):
        if not md_file.is_file():
            continue
        raw = md_file.read_text(encoding="utf-8", errors="replace").strip()
        if not raw:
            continue
        folder = md_file.parent.name
        subject = normalize_subject(folder) or "Quantitative Aptitude"
        doc_title = md_file.stem.replace("_", " ").replace("-", " ").title()
        first_h = re.match(r"^#\s+(.+)", raw)
        if first_h:
            doc_title = first_h.group(1).strip()

        sections = [p.strip() for p in re.split(r"\n(?=#{1,3}\s+)", raw) if p.strip()]
        if not sections:
            sections = [raw]

        verified = is_note_verified(md_file.name)
        rel_path = md_file.relative_to(kb_dir).as_posix()
        for idx, sec in enumerate(sections):
            lines = sec.splitlines()
            sec_title = lines[0].lstrip("#").strip() if lines and lines[0].startswith("#") else doc_title
            body = sec[:1200].strip()
            if len(body) < 25:
                continue
            chunks.append(
                {
                    "chunk_id": f"local:{rel_path}:{idx}",
                    "topic": doc_title,
                    "section": sec_title,
                    "source": md_file.name,
                    "subject": subject,
                    "text": body,
                    "verified": verified,
                }
            )
    return chunks


def _retrieve_local_kb(
    question: str,
    *,
    s: Settings,
    scope: str,
    subject_filter: str | None,
    top_k: int,
    threshold: float,
    topic_info: dict[str, Any],
    all_topics: list[dict[str, Any]],
    started: float,
) -> RetrievalOutput:
    raw_chunks = _load_local_kb_chunks(s.kb_dir)
    q_tokens = tokenize_keywords(question)
    q_stems = {_stem_token(t) for t in q_tokens}
    detected_topic = topic_info["topic"]
    detected_subject = topic_info["subject"]
    topic_names = [t["topic"] for t in all_topics]
    topic_kw_stems = {
        _stem_token(tok)
        for t in all_topics
        for tok in tokenize_keywords(" ".join(t.get("matched_keywords") or []))
    }
    effective_top_k = max(top_k, 8) if len(all_topics) > 1 else top_k

    target_subj = ""
    if subject_filter and subject_filter != "all":
        target_subj = normalize_subject(subject_filter) or subject_filter

    core_subjects = {"quantitative aptitude", "logical reasoning", "verbal aptitude"}
    candidates: list[RetrievedChunk] = []

    for item in raw_chunks:
        subj = item["subject"]
        if target_subj and subj.lower() != target_subj.lower():
            continue
        if scope == "core" and subj.lower() not in core_subjects:
            continue

        body_tokens = tokenize_keywords(item["text"])
        body_stems = {_stem_token(t) for t in body_tokens}
        section_tokens = tokenize_keywords(item["section"])
        section_stems = {_stem_token(t) for t in section_tokens}
        header_tokens = tokenize_keywords(f"{item['topic']} {item['section']} {item['source']}")
        header_stems = {_stem_token(t) for t in header_tokens}

        body_hits = len(q_stems & body_stems)
        section_hits = len(q_stems & section_stems)
        header_hits = len(q_stems & header_stems)
        overlap = min(1.0, (body_hits + 0.9 * section_hits + 0.4 * header_hits) / max(min(len(q_stems), 12), 1)) if q_stems else 0.0

        section_and_lead = f"{item['section']} {item['text'][:240]}".lower()
        topic_matched = (
            any(t.lower() in section_and_lead for t in topic_names)
            or bool(topic_kw_stems & section_stems)
            or (bool(topic_kw_stems & header_stems) and body_hits >= 1)
        )
        topic_boost = 0.24 if topic_matched else (0.08 if subj == detected_subject and body_hits >= 2 else 0.0)
        sim_score = round(min(0.95, (0.70 * overlap) + topic_boost), 4)

        if body_hits == 0 and section_hits == 0 and not topic_matched:
            sim_score = 0.0

        candidates.append(
            RetrievedChunk(
                chunk_id=item["chunk_id"],
                topic=item["topic"],
                section=item["section"],
                source=item["source"],
                subject=item["subject"],
                text=item["text"],
                vector_score=sim_score,
                keyword_score=round(overlap, 4),
                hybrid_score=sim_score,
                record_type="curated_note",
                verified=bool(item["verified"]),
                subtopic=item["section"],
                content_type="study_note",
            )
        )

    passing = [c for c in candidates if c.vector_score >= threshold]
    ranked = (
        rerank_hybrid(question, passing, detected_topic, effective_top_k, detected_topics=topic_names)
        if passing
        else []
    )
    best_score = max((c.vector_score for c in candidates), default=0.0)
    confidence, conf_reason = calibrate_confidence(ranked, threshold, s.high_confidence)
    warnings = ["Pinecone is not configured; using built-in local study notes for RAG retrieval."]
    if ranked and all(c.is_curated_note and not c.verified for c in ranked):
        warnings.append("Retrieved study notes are currently marked pending teacher verification.")

    elapsed_ms = (time.perf_counter() - started) * 1000
    return RetrievalOutput(
        chunks=ranked,
        detected_topic=detected_topic,
        detected_subject=detected_subject,
        best_vector_score=round(best_score, 4),
        best_note_score=round(best_score, 4),
        confidence=confidence,
        confidence_reason=conf_reason,
        sufficient=bool(ranked) and best_score >= threshold,
        retrieval_ms=round(elapsed_ms, 1),
        warnings=warnings,
    )


def retrieve(
    question: str,
    *,
    scope: str | None = None,
    subject_filter: str | None = None,
    top_k: int | None = None,
    min_score: float | None = None,
    index: Any | None = None,
    query_vector: list[float] | None = None,
) -> RetrievalOutput:
    """Perform hybrid retrieval across curated notes and reference question-bank records."""
    started = time.perf_counter()
    s = load_settings()
    k = top_k or s.top_k
    threshold = s.min_score if min_score is None else min_score
    active_scope = (scope or s.search_scope or "all").lower()

    all_topics = detect_topics(question, limit=4)
    topic_info = all_topics[0] if all_topics else detect_topic(question)
    topic_names = [t["topic"] for t in all_topics]
    is_complex_query = len(topic_names) > 1 or len(question.split()) >= 25
    effective_k = max(k, 8) if is_complex_query else k

    if index is None and query_vector is None and not s.is_pinecone_configured():
        local_threshold = min(threshold, 0.24)
        return _retrieve_local_kb(
            question,
            s=s,
            scope=active_scope,
            subject_filter=subject_filter,
            top_k=effective_k,
            threshold=local_threshold,
            topic_info=topic_info,
            all_topics=all_topics,
            started=started,
        )

    idx = index or get_index()
    ns = s.pinecone_namespace

    # Build multi-topic sub-queries for long/multi-part questions when running real embeddings
    query_texts = [question]
    if query_vector is None and len(topic_names) > 1:
        for t in topic_names[1:4]:
            kws = " ".join((t.get("matched_keywords") or [])[:4])
            query_texts.append(f"{t['topic']} formula method {kws}".strip())

    if query_vector is not None:
        query_vectors = [query_vector]
    else:
        query_vectors = embed(query_texts)

    vec = query_vectors[0]

    # 1. Query curated notes specifically
    note_filter: dict[str, Any] = {"chunk": {"$gte": 0}}
    if subject_filter and subject_filter != "all":
        subj_vals = subject_filter_values(subject_filter)
        note_filter["subject"] = {"$in": subj_vals} if len(subj_vals) > 1 else {"$eq": subj_vals[0]}

    note_res = with_retry(
        lambda: idx.query(
            vector=vec,
            top_k=max(6, effective_k),
            include_metadata=True,
            namespace=ns,
            filter=note_filter,
        ),
        operation="pinecone.query_notes",
    )

    # 2. Query broader index (subject-filtered when scope == 'core')
    broad_filter: dict[str, Any] | None = None
    if subject_filter and subject_filter != "all":
        subj_vals = subject_filter_values(subject_filter)
        broad_filter = {"subject": {"$in": subj_vals}} if len(subj_vals) > 1 else {"subject": {"$eq": subj_vals[0]}}
    elif active_scope == "core":
        broad_filter = {"topic": {"$in": sorted(CORE_SUBJECT_CATEGORIES)}}

    broad_kwargs: dict[str, Any] = {
        "vector": vec,
        "top_k": max(6, effective_k + 2),
        "include_metadata": True,
        "namespace": ns,
    }
    if broad_filter:
        broad_kwargs["filter"] = broad_filter

    broad_res = with_retry(
        lambda: idx.query(**broad_kwargs),
        operation="pinecone.query_broad",
    )

    candidates = [_match_to_chunk(m) for m in (getattr(note_res, "matches", None) or [])]
    candidates.extend(_match_to_chunk(m) for m in (getattr(broad_res, "matches", None) or []))

    # Secondary sub-topic queries so multi-topic prompts pull formulas for every sub-part
    for sub_vec in query_vectors[1:]:
        sub_res = with_retry(
            lambda sv=sub_vec: idx.query(
                vector=sv,
                top_k=3,
                include_metadata=True,
                namespace=ns,
                filter=note_filter,
            ),
            operation="pinecone.query_subtopic",
        )
        candidates.extend(_match_to_chunk(m) for m in (getattr(sub_res, "matches", None) or []))

    # Live runtime safeguard: if Pinecone hasn't been re-ingested with newest local notes or missed a sub-topic,
    # augment with strongly matching local KB notes (only when running against live embeddings, never unit-test mocks).
    live_warnings: list[str] = []
    if index is None and query_vector is None:
        pinecone_note_best = max((c.vector_score for c in candidates if c.is_curated_note), default=0.0)
        if pinecone_note_best < threshold or is_complex_query:
            local_fallback = _retrieve_local_kb(
                question,
                s=s,
                scope=active_scope,
                subject_filter=subject_filter,
                top_k=effective_k,
                threshold=0.28,
                topic_info=topic_info,
                all_topics=all_topics,
                started=started,
            )
            strong_local = [c for c in local_fallback.chunks if c.vector_score >= max(0.32, threshold - 0.05)]
            if strong_local:
                existing_keys = {(c.source, c.section) for c in candidates}
                added_local = False
                for lc in strong_local:
                    if (lc.source, lc.section) not in existing_keys:
                        candidates.append(lc)
                        existing_keys.add((lc.source, lc.section))
                        added_local = True
                if added_local and pinecone_note_best < threshold:
                    live_warnings.append(
                        "Augmented Pinecone results with matching local study notes (run ingest_cli.py to sync new modules to Pinecone)."
                    )

    # Enforce approved-subject / core scope filter locally as well
    if active_scope == "core":
        allowed = (
            {x.lower() for x in CORE_SUBJECT_CATEGORIES}
            | {x.lower() for x in APPROVED_SUBJECTS}
            | {"aptitude", "reasoning", "verbal"}
        )
        candidates = [
            c
            for c in candidates
            if c.is_curated_note
            or c.subject.lower() in allowed
            or any(core_kw in c.topic.lower() for core_kw in ("aptitude", "verbal", "reasoning", "math"))
        ]

    # Filter out obviously below-threshold records before final ranking unless keeping diagnostic info
    passing = [c for c in candidates if c.vector_score >= threshold]
    ranked = (
        rerank_hybrid(question, passing, topic_info["topic"], effective_k, detected_topics=topic_names)
        if passing
        else []
    )

    best_vector_score = max((c.vector_score for c in candidates), default=0.0)
    best_note_score = max((c.vector_score for c in candidates if c.is_curated_note), default=0.0)
    sufficient = bool(ranked) and best_vector_score >= threshold

    confidence, conf_reason = calibrate_confidence(ranked, threshold, s.high_confidence)
    warnings: list[str] = list(live_warnings)
    if ranked and any(not c.is_curated_note for c in ranked):
        warnings.append("Question-bank items in retrieved context have no verified answers and are marked reference-only.")
    if ranked and all(c.is_curated_note and not c.verified for c in ranked):
        warnings.append("Retrieved study notes are currently marked pending teacher verification.")

    elapsed_ms = (time.perf_counter() - started) * 1000
    return RetrievalOutput(
        chunks=ranked,
        detected_topic=topic_info["topic"],
        detected_subject=topic_info["subject"],
        best_vector_score=round(best_vector_score, 4),
        best_note_score=round(best_note_score, 4),
        confidence=confidence,
        confidence_reason=conf_reason,
        sufficient=sufficient,
        retrieval_ms=round(elapsed_ms, 1),
        warnings=warnings,
    )
