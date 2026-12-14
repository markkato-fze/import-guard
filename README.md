# import-guard

Import a CSV or Excel file once, and only if every row is valid.

Three jobs, in this order:

1. **Reject a file it has already seen.** The file's SHA-256 is checked against
   a store before anything is read, so the same orders file imported twice
   cannot double your numbers.
2. **Validate rows against a declared schema.** Columns, types and required
   fields are declared in Python or JSON.
3. **Report errors row by row**, with the column name and the reason, instead
   of failing with "invalid file".

No dependencies. Excel support needs `openpyxl`. Python 3.9+, fully typed.

## Install

```bash
pip install git+https://github.com/markkato-fze/import-guard.git
pip install "import-guard[excel] @ git+https://github.com/markkato-fze/import-guard.git"   # + openpyxl
```

## Quick start

```python
from decimal import Decimal

from import_guard import Column, ImportGuard, JsonFileHashStore, Schema, to_decimal, to_int

schema = Schema((
    Column("sku", required=True),
    Column("price", to_decimal),
    Column("qty", to_int),
    Column("note", required=False),
))

guard = ImportGuard(schema, JsonFileHashStore("imported.json"))
report = guard.load("orders.csv")

print(report.format())
for row in report.accepted:
    print(row["sku"], row["price"] * row["qty"])
```

`report.format()` prints something like:

```
orders.csv: 240 row(s), 238 accepted, 2 rejected
  row 17, column 'price': expected a decimal number, got 'n/a' (value 'n/a')
  row 92, column 'qty': required value is missing
```

The row number is the row as it appears in the file: the header is row 1, so
the first data row is row 2. Accepted rows carry coerced values
(`Decimal('1234.50')`, `3`, `date(2026, 1, 31)`), not strings.

## Duplicate rejection

Every import records two hashes:

* the **raw** SHA-256 of the bytes, and
* a **normalised** SHA-256 of the text after removing a byte-order mark,
  converting CRLF to LF, stripping trailing spaces per line and dropping
  trailing blank lines.

A file counts as already imported when either hash is known, so an Excel
re-save that changes line endings or adds a BOM is still caught. Pass
`hash_mode="raw"` or `hash_mode="normalized"` to use only one of them.

A duplicate is rejected before any row is read and nothing is recorded:

```python
from import_guard import DuplicateFileError

try:
    guard.load("orders.csv")
except DuplicateFileError as exc:
    print(exc)   # orders.csv has already been imported as 'orders.csv' at 2026-12-14T09:12:03+00:00; nothing was read or recorded
```

To import anyway, pass `force=True`. To check without importing, use
`guard.check(path)`, which returns the earlier record or `None`.

Any object with `seen(digest)` and `record(digest, meta)` works as a store:
`MemoryHashStore`, `JsonFileHashStore`, or your own database-backed class.

## Schema

```python
Schema(
    columns=(Column("sku", to_str, required=True),),
    strict_columns=False,   # True: an undeclared column is an error
)
```

A missing required column raises `SchemaError` before any row is read.
Columns may arrive in any order; extra columns are ignored unless
`strict_columns` is set.

Built-in column types: `to_str`, `to_int`, `to_decimal`, `to_float`,
`to_date` (ISO `YYYY-MM-DD`), `to_bool` (yes/no/true/false/1/0, also `نعم` and
`لا`). A column type is just a callable from `str` to a value that raises
`ValueError` with a readable message, so your own types work the same way:

```python
def to_sku(raw: str) -> str:
    if not raw.startswith("SKU-"):
        raise ValueError(f"expected a SKU starting with 'SKU-', got {raw!r}")
    return raw

Column("sku", to_sku)
```

Rows that fail are left out of `report.accepted`; the rest are kept. One row
can produce several errors, one per bad cell.

### Schema from JSON

```json
{
  "columns": [
    {"name": "sku", "type": "str", "required": true},
    {"name": "price", "type": "decimal"},
    {"name": "due", "type": "date", "required": false}
  ],
  "strict_columns": false
}
```

```python
from import_guard import Schema
schema = Schema.from_dict(json.loads(Path("schema.json").read_text()))
```

## Command line

```bash
python -m import_guard orders.csv --schema schema.json --store imported.json
```

```
orders.csv: 3 row(s), 2 accepted, 1 rejected
  row 3, column 'price': expected a decimal number, got 'free' (value 'free')
```

Flags: `--force` (import a known file again), `--json` (machine-readable
report), `--store PATH` (JSON hash store; omit for a memory-only run).

Exit codes: `0` everything accepted, `1` some rows failed, `2` duplicate file,
`3` schema or file could not be read. A cron job or upload endpoint can branch
on those without parsing text.

## Excel

`.xlsx` and `.xlsm` files are read with `openpyxl` (the first sheet, or
`sheet_name=`). Cell values are converted to text before validation, so
numbers and dates are validated like CSV cells. Duplicate detection works the
same way: the workbook bytes are hashed.

## Combining with arabic-numbers

Column types are plain callables, so
[arabic-numbers](https://github.com/markkato-fze/arabic-numbers) drops straight
in for Arabic amounts:

```python
from arabic_numbers import parse_decimal
Column("price", parse_decimal)   # "١٬٢٣٤٫٥٠ ج.م" -> Decimal('1234.50')
```

An unreadable amount raises a `NumberParseError`, whose message becomes the
row's reason: `row 17, column 'price': '1.500' could be 1500 with a grouping
separator or 1.500 with a decimal separator; make it explicit (value '1.500')`.

## Tests

```bash
pip install pytest openpyxl
python -m pytest
```

## License

MIT. See [LICENSE](LICENSE).
