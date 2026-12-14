"""Type coercion for schema columns.

Every coercer takes the raw cell text and returns a Python value, or raises
``ValueError`` with a message that is shown to the user as the row's reason.
"""

from __future__ import annotations

import datetime as _dt
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

Coercer = Callable[[str], Any]

_TRUE = {"1", "true", "yes", "y", "نعم", "صح"}
_FALSE = {"0", "false", "no", "n", "لا", "غلط"}


def to_str(raw: str) -> str:
    """Return the cell text with surrounding whitespace removed."""
    return raw.strip()


def to_int(raw: str) -> int:
    """Parse an integer, tolerating spaces and thousands commas."""
    cleaned = raw.replace(" ", "").replace("\u00a0", "").replace(",", "")
    try:
        return int(cleaned)
    except ValueError:
        raise ValueError(f"expected a whole number, got {raw!r}") from None


def to_decimal(raw: str) -> Decimal:
    """Parse a decimal number, tolerating spaces and thousands commas."""
    cleaned = raw.replace(" ", "").replace("\u00a0", "").replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        raise ValueError(f"expected a decimal number, got {raw!r}") from None


def to_float(raw: str) -> float:
    """Parse a float; see :func:`to_decimal` for why Decimal is usually better."""
    cleaned = raw.replace(" ", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        raise ValueError(f"expected a number, got {raw!r}") from None


def to_date(raw: str) -> _dt.date:
    """Parse an ISO date (``2026-01-31``)."""
    try:
        return _dt.date.fromisoformat(raw.strip())
    except ValueError:
        raise ValueError(f"expected a date as YYYY-MM-DD, got {raw!r}") from None


def to_bool(raw: str) -> bool:
    """Parse a yes/no flag in English or Arabic."""
    lowered = raw.strip().casefold()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ValueError(f"expected yes or no, got {raw!r}")


#: Names accepted in a JSON schema file, mapped to the coercer.
TYPES: dict[str, Coercer] = {
    "str": to_str,
    "int": to_int,
    "decimal": to_decimal,
    "float": to_float,
    "date": to_date,
    "bool": to_bool,
}
