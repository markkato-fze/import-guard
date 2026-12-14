"""Content hashing used to recognise a file that has already been imported."""

from __future__ import annotations

import hashlib

_TEXT_ENCODINGS = ("utf-8-sig", "cp1256", "latin-1")


def raw_hash(data: bytes) -> str:
    """SHA-256 of the file exactly as it was received."""
    return hashlib.sha256(data).hexdigest()


def normalized_hash(data: bytes) -> str:
    """SHA-256 of the file's text after cosmetic normalisation.

    A file re-saved by Excel with different line endings, a byte-order mark or
    trailing spaces is the same data, so those differences are removed before
    hashing: the text is decoded, CRLF and CR become LF, trailing whitespace
    on each line is dropped, and trailing blank lines are ignored.
    """
    text = decode(data)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def decode(data: bytes) -> str:
    """Decode *data* as text, trying UTF-8 then common Arabic encodings."""
    for encoding in _TEXT_ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")
