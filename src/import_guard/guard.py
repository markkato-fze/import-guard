"""The import guard: duplicate rejection, schema validation, row errors."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Literal

from . import hashing
from .reader import Sheet, read_csv, read_xlsx
from .report import DuplicateFileError, ImportReport, RowError
from .schema import Schema, SchemaError
from .store import HashStore, MemoryHashStore

HashMode = Literal["raw", "normalized", "both"]


class ImportGuard:
    """Import a CSV or Excel file once, and only if every row is valid.

    >>> guard = ImportGuard(schema)                 # doctest: +SKIP
    >>> report = guard.load("orders.csv")           # doctest: +SKIP
    >>> report.accepted[0]["price"]                 # doctest: +SKIP
    Decimal('1234.50')
    """

    def __init__(
        self,
        schema: Schema,
        store: HashStore | None = None,
        *,
        hash_mode: HashMode = "both",
    ) -> None:
        if hash_mode not in ("raw", "normalized", "both"):
            raise ValueError(f"unknown hash_mode {hash_mode!r}")
        self.schema = schema
        self.store: HashStore = store if store is not None else MemoryHashStore()
        self.hash_mode = hash_mode

    # -- duplicates ---------------------------------------------------------

    def digests(self, data: bytes) -> list[str]:
        """The hashes that decide whether *data* has been seen before."""
        if self.hash_mode == "raw":
            return [hashing.raw_hash(data)]
        if self.hash_mode == "normalized":
            return [hashing.normalized_hash(data)]
        return [hashing.raw_hash(data), hashing.normalized_hash(data)]

    def check(self, path: str | Path) -> dict[str, Any] | None:
        """Return the earlier record for *path*, or ``None`` if it is new."""
        return self.check_bytes(Path(path).read_bytes())

    def check_bytes(self, data: bytes) -> dict[str, Any] | None:
        """Return the earlier record for *data*, or ``None`` if it is new."""
        for digest in self.digests(data):
            found = self.store.seen(digest)
            if found is not None:
                return found
        return None

    # -- importing ----------------------------------------------------------

    def load(
        self,
        path: str | Path,
        *,
        force: bool = False,
        record: bool = True,
        raise_on_duplicate: bool = True,
        sheet_name: str | None = None,
    ) -> ImportReport:
        """Import a file from disk.

        A file whose hash is already in the store is rejected before any row
        is read, unless *force* is true. Rows that fail validation are left
        out of :attr:`ImportReport.accepted` and described one by one in
        :attr:`ImportReport.errors`.
        """
        file_path = Path(path)
        data = file_path.read_bytes()
        suffix = file_path.suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            sheet = read_xlsx(data, sheet_name=sheet_name)
        else:
            sheet = read_csv(data, delimiter="\t" if suffix == ".tsv" else None)
        return self._import(
            data,
            sheet,
            filename=file_path.name,
            force=force,
            record=record,
            raise_on_duplicate=raise_on_duplicate,
        )

    def load_bytes(
        self,
        data: bytes,
        filename: str,
        *,
        force: bool = False,
        record: bool = True,
        raise_on_duplicate: bool = True,
        sheet_name: str | None = None,
    ) -> ImportReport:
        """Import bytes, for a file that arrived as an upload."""
        suffix = Path(filename).suffix.lower()
        if suffix in {".xlsx", ".xlsm"}:
            sheet = read_xlsx(data, sheet_name=sheet_name)
        else:
            sheet = read_csv(data, delimiter="\t" if suffix == ".tsv" else None)
        return self._import(
            data,
            sheet,
            filename=filename,
            force=force,
            record=record,
            raise_on_duplicate=raise_on_duplicate,
        )

    def _import(
        self,
        data: bytes,
        sheet: Sheet,
        *,
        filename: str,
        force: bool,
        record: bool,
        raise_on_duplicate: bool,
    ) -> ImportReport:
        digests = self.digests(data)
        report = ImportReport(
            filename=filename,
            digest=hashing.raw_hash(data),
            normalized_digest=hashing.normalized_hash(data),
        )

        earlier = self.check_bytes(data)
        if earlier is not None and not force:
            report.duplicate = True
            report.duplicate_of = earlier
            if raise_on_duplicate:
                raise DuplicateFileError(report)
            return report

        self._validate_header(sheet.header)
        report.total_rows = len(sheet.rows)
        report.accepted, report.errors = self._validate_rows(sheet)

        if record:
            self._record(digests, filename, report)
            report.recorded = True
        return report

    def _record(self, digests: list[str], filename: str, report: ImportReport) -> None:
        meta = {
            "filename": filename,
            "imported_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
            "rows": report.total_rows,
            "accepted": len(report.accepted),
            "rejected_rows": report.rejected_rows,
        }
        for digest in digests:
            self.store.record(digest, meta)

    # -- validation ---------------------------------------------------------

    def _validate_header(self, header: list[str]) -> None:
        missing = self.schema.missing(header)
        if missing:
            raise SchemaError(
                "missing required column(s): " + ", ".join(repr(name) for name in missing)
            )
        if self.schema.strict_columns:
            unexpected = self.schema.unexpected(header)
            if unexpected:
                raise SchemaError(
                    "unexpected column(s): "
                    + ", ".join(repr(name) for name in unexpected)
                )

    def _validate_rows(self, sheet: Sheet) -> tuple[list[dict[str, Any]], list[RowError]]:
        index = {name: position for position, name in enumerate(sheet.header)}
        accepted: list[dict[str, Any]] = []
        errors: list[RowError] = []

        for row_number, cells in sheet.rows:
            record: dict[str, Any] = {}
            row_failed = False
            for column in self.schema.columns:
                position = index.get(column.name)
                raw = cells[position] if position is not None and position < len(cells) else ""
                raw = raw.strip() if isinstance(raw, str) else ""
                if not raw:
                    if column.required:
                        errors.append(
                            RowError(row_number, column.name, "required value is missing")
                        )
                        row_failed = True
                    else:
                        record[column.name] = None
                    continue
                try:
                    record[column.name] = column.type(raw)
                except (ValueError, ArithmeticError) as exc:
                    errors.append(RowError(row_number, column.name, str(exc), raw))
                    row_failed = True
            if not row_failed:
                accepted.append(record)
        return accepted, errors
