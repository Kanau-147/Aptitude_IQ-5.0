"""Safe Pinecone migration utility with dry-run, progress reporting, and verification.

Usage:
    python scripts/migrate_pinecone.py --dry-run
    $env:NEW_PINECONE_API_KEY = "pcsk_..."
    python scripts/migrate_pinecone.py --index aptitude-rag
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config  # noqa: E402
from core.clients import get_index, with_retry  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate vectors into an owner-controlled Pinecone index.")
    parser.add_argument("--index", default="aptitude-rag", help="Destination Pinecone index name")
    parser.add_argument("--cloud", default="aws", help="Serverless cloud provider (default: aws)")
    parser.add_argument("--region", default="us-east-1", help="Serverless region (default: us-east-1)")
    parser.add_argument("--dry-run", action="store_true", help="Count vectors without copying")
    args = parser.parse_args()

    src = get_index()
    ns = config.PINECONE_NAMESPACE
    ids = [getattr(i, "id", i) for page in src.list(namespace=ns) for i in page]
    print(f"Source index '{config.PINECONE_INDEX}' (namespace '{ns}'): {len(ids):,} vectors found.")

    if args.dry_run:
        print("Dry-run complete. No vectors were modified.")
        return 0

    new_key = os.getenv("NEW_PINECONE_API_KEY", "").strip()
    if not new_key:
        print("Error: Set NEW_PINECONE_API_KEY in your environment before migrating.")
        return 1

    from pinecone import Pinecone, ServerlessSpec  # type: ignore

    pc = Pinecone(api_key=new_key)
    existing = [i["name"] for i in pc.list_indexes()]
    if args.index not in existing:
        print(f"Creating index '{args.index}' ({config.EMBED_DIM}-d, cosine, {args.cloud}/{args.region})...")
        pc.create_index(
            name=args.index,
            dimension=config.EMBED_DIM,
            metric="cosine",
            spec=ServerlessSpec(cloud=args.cloud, region=args.region),
        )
        while not pc.describe_index(args.index).status["ready"]:
            time.sleep(2)

    dst = pc.Index(args.index)
    copied = 0
    for k in range(0, len(ids), 100):
        batch_ids = ids[k : k + 100]
        fetched = with_retry(lambda b=batch_ids: src.fetch(ids=b, namespace=ns), operation="migrate.fetch")
        vectors = [
            {"id": vid, "values": list(v.values), "metadata": dict(v.metadata or {})}
            for vid, v in (fetched.vectors or {}).items()
        ]
        if vectors:
            with_retry(lambda vs=vectors: dst.upsert(vectors=vs, namespace=ns), operation="migrate.upsert")
            copied += len(vectors)
        print(f"  Copied {copied:,}/{len(ids):,} vectors...", end="\r")

    time.sleep(2)
    dst_stats = dst.describe_index_stats()
    dst_count = getattr(dst_stats, "total_vector_count", 0)
    host = pc.describe_index(args.index).host
    print(f"\nMigration complete. Copied {copied:,} vectors (destination reports {dst_count:,} total vectors).")
    print("\nUpdate your .env file with:")
    print("  PINECONE_API_KEY=<your-new-pinecone-key>")
    print(f"  PINECONE_HOST=https://{host}")
    print(f"  PINECONE_INDEX={args.index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
