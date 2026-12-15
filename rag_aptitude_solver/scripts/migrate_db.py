"""CLI utility to back up and safely migrate the AptitudeIQ SQLite database."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.db_migrations import create_db_backup, migrate_db


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up and migrate AptitudeIQ SQLite database safely.")
    parser.add_argument("--db", type=Path, default=None, help="Path to SQLite database (defaults to configured APTITUDEIQ_DB_PATH)")
    parser.add_argument("--backup-only", action="store_true", help="Create a backup inside backups/ without applying migrations")
    parser.add_argument("--dry-run", action="store_true", help="Inspect pending schema changes without modifying the database")
    parser.add_argument("--no-sync-bank", action="store_true", help="Skip syncing data/practice_bank.json into question_bank")
    args = parser.parse_args()

    target = args.db or load_settings().db_path
    if args.backup_only:
        if not target.exists():
            print(json.dumps({"ok": False, "error": f"Database does not exist: {target}"}))
            return 1
        backup_path = create_db_backup(target)
        print(json.dumps({"ok": True, "backup_path": str(backup_path)}))
        return 0

    report = migrate_db(target, dry_run=args.dry_run, sync_bank=not args.no_sync_bank)
    payload = asdict(report)
    payload["db_path"] = str(report.db_path)
    payload["backup_path"] = str(report.backup_path) if report.backup_path else None
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
