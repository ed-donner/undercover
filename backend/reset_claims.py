"""Reset local claim processing state without changing business records."""

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True)
class ResetResult:
    database: Path
    claims: int
    decisions: int
    sign_offs: int
    payments: int
    activity: int
    backup: Path | None


def backup_database(database: Path) -> Path:
    backup = database.with_name(
        f"{database.stem}-before-reset-{uuid4().hex}{database.suffix}"
    )
    backup.touch(exist_ok=False)
    with (
        closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(backup)) as target,
    ):
        source.backup(target)
    return backup


def reset_claims(database: Path, *, dry_run: bool) -> ResetResult:
    """Back up and atomically clear processing state, or preview its counts."""
    database = database.resolve(strict=True)
    mode = "ro" if dry_run else "rw"
    with (
        closing(sqlite3.connect(database.as_uri() + f"?mode={mode}", uri=True)) as db,
        db,
    ):
        db.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
        claims, decisions, sign_offs, payments = db.execute("""
            SELECT COUNT(*), COUNT(decision), COUNT(sign_off), COUNT(payment)
            FROM claims
        """).fetchone()
        activity = db.execute("SELECT COUNT(*) FROM activity").fetchone()[0]
        backup = None
        if not dry_run:
            backup = backup_database(database)
            db.execute("DELETE FROM activity")
            db.execute("""UPDATE claims SET state='waiting', thread_id=NULL,
                run_failed=0, decision=NULL, payout_cents=NULL,
                sign_off=NULL, payment=NULL""")
        return ResetResult(
            database, claims, decisions, sign_offs, payments, activity, backup
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Reset all local claims to waiting. Stop the backend and agents first."
        )
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=Path(os.getenv("DATABASE_PATH", "undercover.sqlite3")),
        help="Existing SQLite file (default: DATABASE_PATH or undercover.sqlite3)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview counts without changing data"
    )
    args = parser.parse_args(argv)
    try:
        result = reset_claims(args.database, dry_run=args.dry_run)
    except (OSError, sqlite3.Error) as error:
        print(f"Reset failed: {error}", file=sys.stderr)
        return 1
    print(f"Database: {result.database}")
    if args.dry_run:
        print(f"Dry run: {result.claims} claims would be reset to waiting.")
    else:
        print(f"Reset {result.claims} claims to waiting.")
        print(f"Backup: {result.backup}")
    print(
        f"Processing data {'to clear' if args.dry_run else 'cleared'}: "
        f"{result.decisions} decisions, {result.sign_offs} sign-offs, "
        f"{result.payments} simulated payments, {result.activity} activity events."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
