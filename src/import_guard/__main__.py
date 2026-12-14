"""Command line entry point: ``python -m import_guard FILE --schema SCHEMA``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .guard import ImportGuard
from .report import DuplicateFileError, ImportReport
from .schema import Schema, SchemaError
from .store import JsonFileHashStore, MemoryHashStore

EXIT_OK = 0
EXIT_INVALID_ROWS = 1
EXIT_DUPLICATE = 2
EXIT_BAD_SCHEMA = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="import-guard",
        description=(
            "Import a CSV or Excel file once. A file whose content hash was "
            "already imported is rejected; rows are checked against a schema "
            "and every problem is reported with its row and column."
        ),
    )
    parser.add_argument("file", help="CSV, TSV or XLSX file to import")
    parser.add_argument(
        "--schema",
        required=True,
        help="JSON schema file, see the README for its shape",
    )
    parser.add_argument(
        "--store",
        help="JSON file holding hashes of imported files (omit for a memory-only run)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="import even if the file was imported before",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="print the report as JSON",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        schema_data = json.loads(Path(args.schema).read_text(encoding="utf-8"))
        schema = Schema.from_dict(schema_data)
    except (OSError, json.JSONDecodeError, SchemaError) as exc:
        print(f"schema error: {exc}", file=sys.stderr)
        return EXIT_BAD_SCHEMA

    store = JsonFileHashStore(args.store) if args.store else MemoryHashStore()
    guard = ImportGuard(schema, store)

    report: ImportReport
    try:
        report = guard.load(args.file, force=args.force)
    except DuplicateFileError as exc:
        report = exc.report
        _emit(report, args.as_json)
        print(exc, file=sys.stderr)
        return EXIT_DUPLICATE
    except (OSError, ValueError) as exc:
        print(f"cannot read {args.file}: {exc}", file=sys.stderr)
        return EXIT_BAD_SCHEMA

    _emit(report, args.as_json)
    return EXIT_OK if report.ok else EXIT_INVALID_ROWS


def _emit(report: ImportReport, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.format())


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
