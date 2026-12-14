"""Reject duplicate files, validate rows against a schema, report errors per row.

Quick start::

    >>> from import_guard import Column, ImportGuard, Schema, to_decimal, to_int
    >>> schema = Schema((Column("sku"), Column("price", to_decimal), Column("qty", to_int)))
    >>> guard = ImportGuard(schema)          # doctest: +SKIP
    >>> report = guard.load("orders.csv")    # doctest: +SKIP
    >>> print(report.format())               # doctest: +SKIP
"""

from __future__ import annotations

from .guard import ImportGuard
from .reader import read_csv, read_file, read_xlsx
from .report import (
    DuplicateFileError,
    ImportGuardError,
    ImportReport,
    RowError,
    ValidationFailedError,
)
from .schema import Column, Schema, SchemaError
from .store import HashStore, JsonFileHashStore, MemoryHashStore
from .types import (
    Coercer,
    TYPES,
    to_bool,
    to_date,
    to_decimal,
    to_float,
    to_int,
    to_str,
)

__all__ = [
    "Column",
    "Coercer",
    "DuplicateFileError",
    "HashStore",
    "ImportGuard",
    "ImportGuardError",
    "ImportReport",
    "JsonFileHashStore",
    "MemoryHashStore",
    "RowError",
    "Schema",
    "SchemaError",
    "TYPES",
    "ValidationFailedError",
    "read_csv",
    "read_file",
    "read_xlsx",
    "to_bool",
    "to_date",
    "to_decimal",
    "to_float",
    "to_int",
    "to_str",
]

__version__ = "0.1.0"
