"""Inspect Pinecone database statistics, sample records, and semantic search results.

Usage:
    python scripts/view_database.py
    python scripts/view_database.py "time and work"
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config  # noqa: E402
from core.clients import embed, get_index, verify_index_compatibility  # noqa: E402


def main() -> int:
    info = verify_index_compatibility()
    print("=" * 68)
    print(f"Pinecone Index : {info['index']}")
    print(f"Namespace      : {info['namespace']} ({info['namespace_vectors']:,} vectors)")
    print(f"Total Vectors  : {info['total_vectors']:,}")
    print(f"Dimension      : {info['dimension']}-d")
    print("=" * 68)

    idx = get_index()
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        res = idx.query(
            vector=embed([query])[0],
            top_k=10,
            include_metadata=True,
            namespace=config.PINECONE_NAMESPACE,
        )
        print(f"\nTop matches for: {query!r}")
        for i, m in enumerate(res.matches or [], start=1):
            md = m.metadata or {}
            kind = "CURATED NOTE" if "chunk" in md else "QUESTION BANK"
            txt = str(md.get("text") or md.get("question") or "").replace("\n", " ")
            print(f"\n[{i}] score={m.score:.3f} | {kind} | {md.get('topic')} | {md.get('section', '')}")
            print("    " + txt[:240])
    else:
        ids = []
        for page in idx.list(namespace=config.PINECONE_NAMESPACE):
            ids.extend(getattr(i, "id", i) for i in page)
            if len(ids) >= 5:
                break
        res = idx.fetch(ids=ids[:5], namespace=config.PINECONE_NAMESPACE)
        print("\nSample records:")
        for vid, v in (res.vectors or {}).items():
            md = v.metadata or {}
            txt = str(md.get("text") or md.get("question") or "").replace("\n", " ")
            print(f"- id={vid} | topic={md.get('topic')} | text={txt[:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
