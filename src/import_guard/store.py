"""Storage for the hashes of files that have already been imported."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class HashStore(Protocol):
    """Remembers which files have been imported.

    Any object with these two methods can be used, so the store can be a JSON
    file, a database table or a dict in a test.
    """

    def seen(self, digest: str) -> dict[str, Any] | None:
        """Return the record for *digest*, or ``None`` if it is new."""

    def record(self, digest: str, meta: dict[str, Any]) -> None:
        """Remember *digest* with the metadata in *meta*."""


class MemoryHashStore:
    """A store that lives only as long as the process."""

    def __init__(self, entries: dict[str, dict[str, Any]] | None = None) -> None:
        self._entries: dict[str, dict[str, Any]] = dict(entries or {})

    def seen(self, digest: str) -> dict[str, Any] | None:
        return self._entries.get(digest)

    def record(self, digest: str, meta: dict[str, Any]) -> None:
        self._entries[digest] = dict(meta)

    def __len__(self) -> int:
        return len(self._entries)


class JsonFileHashStore:
    """A store kept in a JSON file, written atomically."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _load(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError(f"{self.path} does not contain a JSON object")
        return data

    def seen(self, digest: str) -> dict[str, Any] | None:
        return self._load().get(digest)

    def record(self, digest: str, meta: dict[str, Any]) -> None:
        entries = self._load()
        entries.setdefault(digest, dict(meta))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self.path.parent, delete=False
        )
        try:
            with handle:
                json.dump(entries, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            os.replace(handle.name, self.path)
        except BaseException:
            Path(handle.name).unlink(missing_ok=True)
            raise
