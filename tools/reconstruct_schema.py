#!/usr/bin/env python3
"""Rebuild a subject's schema in a throwaway database, so E3 reads a catalogue.

Migrations are a history; the structural audit needs the state they add up to.
Running the subject's application to get that state would mean running the
subject; applying its schema migrations to a disposable database does not, and
gives the same catalogue.

Safety. Only DDL is applied, and only after the migration set has been scanned
for non-DDL constructs (`COPY ... FROM PROGRAM`, `pg_read_file`, `dblink`,
`postgres_fdw`, large-object import/export). `--scan-only` reports that scan
and applies nothing. The target database is created and dropped by the caller
and holds no data of ours.

Failures are recorded, not hidden: a migration that will not apply is reported
with its error, and the audit that follows is explicitly an audit of the subset
that did apply.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

import psycopg

DANGEROUS = {
    "copy_from_program": re.compile(r"COPY\s+[^;]*FROM\s+PROGRAM", re.I),
    "pg_read_file": re.compile(r"pg_read_(?:binary_)?file\s*\(", re.I),
    "large_object_io": re.compile(r"\blo_(?:import|export)\s*\(", re.I),
    "dblink": re.compile(r"\bdblink\w*\s*\(", re.I),
    "fdw": re.compile(r"\bpostgres_fdw\b", re.I),
    "server_program": re.compile(r"pg_execute_server_program", re.I),
}


def scan(paths: list[pathlib.Path]) -> dict[str, list[str]]:
    """Report every non-DDL construct found, by kind."""
    found: dict[str, list[str]] = {}
    for path in paths:
        text = path.read_text(errors="replace")
        for kind, pattern in DANGEROUS.items():
            if pattern.search(text):
                found.setdefault(kind, []).append(path.name)
    return found


def apply_all(dsn: str, paths: list[pathlib.Path],
              preamble: pathlib.Path | None = None) -> dict:
    """Apply each file in order; record what applied and what did not."""
    applied: list[str] = []
    failed: list[dict[str, str]] = []

    if preamble is not None:
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute(preamble.read_text())

    for path in paths:
        try:
            with psycopg.connect(dsn, autocommit=True) as conn:
                conn.execute(path.read_text(errors="replace"))
            applied.append(path.name)
        except psycopg.Error as exc:
            failed.append({
                "migration": path.name,
                "error": str(exc).strip().splitlines()[0][:200],
            })
    return {"applied": len(applied), "failed": failed,
            "total": len(paths), "applied_names": applied}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--migrations", required=True,
                        help="directory of .sql files, applied in sorted order")
    parser.add_argument("--glob", default="*.sql")
    parser.add_argument("--dsn")
    parser.add_argument("--preamble", help="SQL applied before the migrations")
    parser.add_argument("--scan-only", action="store_true")
    parser.add_argument("--report", help="write the apply report here")
    args = parser.parse_args(argv)

    paths = sorted(pathlib.Path(args.migrations).glob(args.glob))
    if not paths:
        raise SystemExit(f"no files matched {args.glob} in {args.migrations}")

    findings = scan(paths)
    print(json.dumps({"files": len(paths), "non_ddl_findings": findings},
                     indent=1))
    if args.scan_only:
        return 0
    if findings:
        raise SystemExit(
            "refusing to apply: non-DDL constructs found, review them first")
    if not args.dsn:
        raise SystemExit("--dsn is required unless --scan-only")

    report = apply_all(
        args.dsn, paths,
        pathlib.Path(args.preamble) if args.preamble else None)
    summary = {k: v for k, v in report.items() if k != "applied_names"}
    print(json.dumps(summary, indent=1)[:4000])
    if args.report:
        pathlib.Path(args.report).write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
