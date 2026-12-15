"""Shared test doubles for Pinecone, Groq, embeddings, and OCR so unit tests run offline."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeMatch:
    def __init__(self, vid: str, score: float, metadata: dict[str, Any]):
        self.id = vid
        self.score = score
        self.metadata = metadata


class FakeVector:
    def __init__(self, vid: str, values: list[float], metadata: dict[str, Any]):
        self.id = vid
        self.values = values
        self.metadata = metadata


class FakePineconeIndex:
    """In-memory Pinecone index test double supporting upsert, query, list, fetch, delete, and stats."""

    def __init__(self, dimension: int = 768, metric: str = "cosine"):
        self.dimension = dimension
        self.metric = metric
        self.records: dict[str, FakeVector] = {}
        self.query_responses: list[list[FakeMatch]] = []
        self.deleted_batches: list[list[str]] = []

    def upsert(self, vectors: list[dict[str, Any]], namespace: str = "__default__") -> None:
        for item in vectors:
            self.records[item["id"]] = FakeVector(
                item["id"],
                list(item["values"]),
                dict(item.get("metadata") or {}),
            )

    def list(self, namespace: str = "__default__"):
        ids = list(self.records.keys())
        if ids:
            yield ids

    def fetch(self, ids: list[str], namespace: str = "__default__"):
        found = {vid: self.records[vid] for vid in ids if vid in self.records}
        return SimpleNamespace(vectors=found)

    def delete(self, ids: list[str], namespace: str = "__default__"):
        self.deleted_batches.append(list(ids))
        for vid in ids:
            self.records.pop(vid, None)

    def describe_index_stats(self):
        return SimpleNamespace(
            dimension=self.dimension,
            metric=self.metric,
            total_vector_count=len(self.records),
            namespaces={"__default__": SimpleNamespace(vector_count=len(self.records))},
        )

    def query(
        self,
        vector: list[float],
        top_k: int = 6,
        include_metadata: bool = True,
        namespace: str = "__default__",
        filter: dict[str, Any] | None = None,
    ):
        if self.query_responses:
            matches = self.query_responses.pop(0)
            return SimpleNamespace(matches=matches[:top_k])

        matches: list[FakeMatch] = []
        for vid, vec in self.records.items():
            md = vec.metadata
            if filter:
                if "chunk" in filter and "chunk" not in md:
                    continue
                if "subject" in filter:
                    if "$eq" in filter["subject"] and md.get("subject") != filter["subject"]["$eq"]:
                        continue
                    if "$in" in filter["subject"] and md.get("subject") not in filter["subject"]["$in"]:
                        continue
                if "topic" in filter and "$in" in filter["topic"]:
                    if md.get("topic") not in filter["topic"]["$in"]:
                        continue
            # Simple cosine-like dot product when vectors exist
            score = sum(a * b for a, b in zip(vector, vec.values)) if vector and vec.values else 0.75
            matches.append(FakeMatch(vid, float(score), md))
        matches.sort(key=lambda m: m.score, reverse=True)
        return SimpleNamespace(matches=matches[:top_k])


class FakeGroqClient:
    """Queued mock Groq client supporting scripted completions, tool calls, and exceptions."""

    def __init__(self, scripted: list[Any]):
        self.scripted = list(scripted)
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.scripted:
            raise RuntimeError("No scripted Groq response remaining.")
        nxt = self.scripted.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def make_groq_message(content: str = "", tool_calls: list[dict[str, Any]] | None = None):
    tcs = []
    for tc in tool_calls or []:
        tcs.append(
            SimpleNamespace(
                id=tc.get("id", "call_1"),
                function=SimpleNamespace(name=tc["name"], arguments=tc["arguments"]),
            )
        )
    msg = SimpleNamespace(content=content, tool_calls=tcs)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])
