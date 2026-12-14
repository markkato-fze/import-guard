"""Row-level errors and the report returned by an import."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class ImportGuardError(Exception):
    """Base class for every error this package raises."""


class DuplicateFileError(ImportGuardError):
    """The file's content hash is already in the store."""

    def __init__(self, report: "ImportReport") -> None:
        self.report = report
        first = report.duplicate_of or {}
        when = first.get("imported_at", "an earlier run")
        name = first.get("filename", report.filename)
        super().__init__(
            f"{report.filename} has already been imported as {name!r} at {when}; "
            "nothing was read or recorded"
        )


class ValidationFailedError(ImportGuardError):
    """Rows failed validation; the report holds every error."""

    def __init__(self, report: "ImportReport") -> None:
        self.report = report
        super().__init__(
            f"{len(report.errors)} error(s) in {report.filename}; "
            "call report.format() for the list"
        )


@dataclass(frozen=True)
class RowError:
    """One problem in one cell, or one problem with a whole row."""

    row: int
    column: str | None
    reason: str
    value: str | None = None

    def __str__(self) -> str:
        location = f"row {self.row}"
        if self.column is not None:
            location += f", column {self.column!r}"
        text = f"{location}: {self.reason}"
        if self.value is not None:
            text += f" (value {self.value!r})"
        return text


@dataclass
class ImportReport:
    """What happened when a file was imported."""

    filename: str
    digest: str = ""
    normalized_digest: str = ""
    total_rows: int = 0
    accepted: list[dict[str, Any]] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    duplicate: bool = False
    duplicate_of: dict[str, Any] | None = None
    recorded: bool = False

    @property
    def ok(self) -> bool:
        """True when the file was new and every row passed."""
        return not self.duplicate and not self.errors

    @property
    def rejected_rows(self) -> int:
        """Number of distinct rows that produced at least one error."""
        return len({error.row for error in self.errors})

    def format(self, limit: int | None = None) -> str:
        """Human-readable summary, one line per error."""
        lines = [
            f"{self.filename}: {self.total_rows} row(s), "
            f"{len(self.accepted)} accepted, {self.rejected_rows} rejected"
        ]
        shown = self.errors if limit is None else self.errors[:limit]
        lines.extend(f"  {error}" for error in shown)
        hidden = len(self.errors) - len(shown)
        if hidden > 0:
            lines.append(f"  ... and {hidden} more")
        return "\n".join(lines)

    def raise_if_failed(self) -> None:
        """Raise :class:`DuplicateFileError` or :class:`ValidationFailedError`."""
        if self.duplicate:
            raise DuplicateFileError(self)
        if self.errors:
            raise ValidationFailedError(self)

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form, for a CLI or an HTTP response."""
        return {
            "filename": self.filename,
            "duplicate": self.duplicate,
            "duplicate_of": self.duplicate_of,
            "total_rows": self.total_rows,
            "accepted": len(self.accepted),
            "rejected_rows": self.rejected_rows,
            "recorded": self.recorded,
            "errors": [
                {
                    "row": error.row,
                    "column": error.column,
                    "reason": error.reason,
                    "value": error.value,
                }
                for error in self.errors
            ],
        }
