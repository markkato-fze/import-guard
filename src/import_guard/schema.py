"""Column and schema declarations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from .types import Coercer, TYPES, to_str


class SchemaError(ValueError):
    """The declared schema cannot be applied to this file."""


@dataclass(frozen=True)
class Column:
    """One expected column."""

    name: str
    type: Coercer = to_str
    required: bool = True
    description: str = ""


@dataclass(frozen=True)
class Schema:
    """The columns a file must have, in no particular order."""

    columns: tuple[Column, ...]
    strict_columns: bool = False
    """When true, a column that the schema does not declare is an error."""

    def __post_init__(self) -> None:
        names = [column.name for column in self.columns]
        duplicates = {name for name in names if names.count(name) > 1}
        if duplicates:
            raise SchemaError(f"duplicate column names in schema: {sorted(duplicates)}")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Schema":
        """Build a schema from a JSON-shaped mapping.

        ``{"columns": [{"name": "sku", "type": "str", "required": true}],
        "strict_columns": false}``
        """
        raw_columns = data.get("columns")
        if not isinstance(raw_columns, Sequence) or not raw_columns:
            raise SchemaError("schema needs a non-empty 'columns' list")
        columns: list[Column] = []
        for entry in raw_columns:
            if not isinstance(entry, Mapping) or "name" not in entry:
                raise SchemaError(f"each column needs a 'name': {entry!r}")
            type_name = entry.get("type", "str")
            if type_name not in TYPES:
                raise SchemaError(
                    f"unknown type {type_name!r} for column {entry['name']!r}; "
                    f"use one of {sorted(TYPES)}"
                )
            columns.append(
                Column(
                    name=str(entry["name"]),
                    type=TYPES[type_name],
                    required=bool(entry.get("required", True)),
                    description=str(entry.get("description", "")),
                )
            )
        return cls(
            columns=tuple(columns),
            strict_columns=bool(data.get("strict_columns", False)),
        )

    @property
    def names(self) -> list[str]:
        """Declared column names, in declaration order."""
        return [column.name for column in self.columns]

    def column(self, name: str) -> Column | None:
        for column in self.columns:
            if column.name == name:
                return column
        return None

    def missing(self, header: Iterable[str]) -> list[str]:
        """Declared required columns that are absent from *header*."""
        present = {name.strip() for name in header}
        return [
            column.name
            for column in self.columns
            if column.required and column.name not in present
        ]

    def unexpected(self, header: Iterable[str]) -> list[str]:
        """Header columns that the schema does not declare."""
        declared = set(self.names)
        return [name.strip() for name in header if name.strip() not in declared]
