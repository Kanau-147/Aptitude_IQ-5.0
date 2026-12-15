"""CLI tool to ingest curated notes or custom files into Pinecone (Algorithm 1).

Usage:
    python scripts/ingest_cli.py
    python scripts/ingest_cli.py knowledge_base/aptitude/percentages.md
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config  # noqa: E402
from core.ingest import SUPPORTED, ingest_file  # noqa: E402


def main(args: list[str]) -> int:
    targets = [Path(a) for a in args] or [config.KB_DIR]
    files: list[Path] = []
    for p in targets:
        if p.is_dir():
            files.extend(sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED))
        elif p.is_file():
            files.append(p)
        else:
            print(f"[SKIP] Not found: {p}")

    if not files:
        print("No supported files (.pdf, .md, .txt) found.")
        return 1

    failed = 0
    for fpath in files:
        try:
            sub = fpath.parent.name if fpath.parent != config.KB_DIR else "general"
            res = ingest_file(
                fpath,
                subject=sub,
                progress=lambda stage, frac: print(f"  [{frac:4.0%}] {stage:<48}", end="\r"),
            )
            print(
                f"[OK] {fpath.name:<38} topic={res.topic!r:<32} chunks={res.chunks:<3} "
                f"upserted={res.upserted:<3} verified={res.verified_indexed}"
            )
            for w in res.warnings:
                print(f"     warning: {w}")
        except Exception as exc:
            failed += 1
            print(f"[FAIL] {fpath.name}: {exc}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
