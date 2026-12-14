"""Reading CSV and Excel files into a header plus numbered rows."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from .hashing import decode


@dataclass(frozen=True)
class Sheet:
    """A header row and the data rows below it.

    ``row`` is the record number in the file, with the header as record 1, so
    the first data row is 2 and an error message points at the row the user
    sees in their editor.
    """

    header: list[str]
    rows: list[tuple[int, list[str]]]
    name: str = ""


def read_csv(data: bytes, *, delimiter: str | None = None, name: str = "") -> Sheet:
    """Read CSV bytes into a :class:`Sheet`."""
    text = decode(data)
    sample = text[:4096]
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header: list[str] = []
    rows: list[tuple[int, list[str]]] = []
    for record_number, cells in enumerate(reader, start=1):
        if not any(cell.strip() for cell in cells):
            continue
        if not header:
            header = [cell.strip() for cell in cells]
            continue
        rows.append((record_number, cells))
    if not header:
        raise ValueError("the file is empty: no header row found")
    return Sheet(header=header, rows=rows, name=name)


def read_xlsx(data: bytes, *, sheet_name: str | None = None) -> Sheet:
    """Read the first sheet of an ``.xlsx`` workbook into a :class:`Sheet`.

    Requires ``openpyxl``.
    """
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ImportError(
            "reading .xlsx files needs openpyxl: pip install openpyxl"
        ) from exc

    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        worksheet = (
            workbook[sheet_name] if sheet_name else workbook.worksheets[0]
        )
        header: list[str] = []
        rows: list[tuple[int, list[str]]] = []
        for record_number, cells in enumerate(worksheet.iter_rows(values_only=True), start=1):
            values = ["" if cell is None else str(cell) for cell in cells]
            if not any(value.strip() for value in values):
                continue
            if not header:
                header = [value.strip() for value in values]
                continue
            rows.append((record_number, values))
        if not header:
            raise ValueError("the workbook is empty: no header row found")
        return Sheet(header=header, rows=rows, name=worksheet.title)
    finally:
        workbook.close()


def read_file(path: str | Path, *, sheet_name: str | None = None) -> Sheet:
    """Read *path* as CSV or XLSX, choosing by extension."""
    file_path = Path(path)
    data = file_path.read_bytes()
    suffix = file_path.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return read_xlsx(data, sheet_name=sheet_name)
    if suffix in {".csv", ".tsv", ".txt"}:
        delimiter = "\t" if suffix == ".tsv" else None
        return read_csv(data, delimiter=delimiter, name=file_path.name)
    raise ValueError(
        f"unsupported file type {suffix!r}: use .csv, .tsv or .xlsx"
    )
