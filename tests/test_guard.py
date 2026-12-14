"""Tests for :mod:`import_guard`."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from import_guard import (
    Column,
    DuplicateFileError,
    ImportGuard,
    JsonFileHashStore,
    MemoryHashStore,
    RowError,
    Schema,
    SchemaError,
    ValidationFailedError,
    to_date,
    to_decimal,
    to_int,
    to_str,
)
from import_guard.__main__ import (
    EXIT_BAD_SCHEMA,
    EXIT_DUPLICATE,
    EXIT_INVALID_ROWS,
    EXIT_OK,
    main,
)

SCHEMA = Schema(
    (
        Column("sku", to_str),
        Column("price", to_decimal),
        Column("qty", to_int),
    )
)

GOOD_CSV = b"sku,price,qty\nA-1,\"1,234.50\",3\nA-2,99.99,10\n"


def write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


# --- happy path ------------------------------------------------------------


def test_valid_file_is_accepted_and_coerced(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    report = guard.load(write(tmp_path, "orders.csv", GOOD_CSV))

    assert report.ok
    assert report.total_rows == 2
    assert report.accepted == [
        {"sku": "A-1", "price": Decimal("1234.50"), "qty": 3},
        {"sku": "A-2", "price": Decimal("99.99"), "qty": 10},
    ]
    assert report.errors == []
    assert report.recorded is True


def test_optional_column_may_be_blank(tmp_path: Path) -> None:
    schema = Schema((Column("sku"), Column("note", required=False)))
    guard = ImportGuard(schema)
    report = guard.load(write(tmp_path, "n.csv", b"sku,note\nA,\nB,hello\n"))
    assert report.accepted == [{"sku": "A", "note": None}, {"sku": "B", "note": "hello"}]


def test_columns_may_arrive_in_any_order(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA)
    report = guard.load(write(tmp_path, "o.csv", b"qty,sku,price\n2,A,5.00\n"))
    assert report.accepted == [{"sku": "A", "price": Decimal("5.00"), "qty": 2}]


def test_semicolon_delimiter_is_detected(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA)
    report = guard.load(write(tmp_path, "s.csv", b"sku;price;qty\nA;5,00;1\n"))
    assert report.accepted[0]["sku"] == "A"


# --- duplicate rejection ---------------------------------------------------


def test_second_import_of_the_same_file_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, "orders.csv", GOOD_CSV)
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(path)

    with pytest.raises(DuplicateFileError) as excinfo:
        guard.load(path)
    report = excinfo.value.report
    assert report.duplicate is True
    assert report.duplicate_of is not None
    assert report.duplicate_of["filename"] == "orders.csv"


def test_duplicate_is_caught_after_a_cosmetic_resave(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(write(tmp_path, "orders.csv", GOOD_CSV))

    resaved = b"\xef\xbb\xbfsku,price,qty\r\nA-1,\"1,234.50\",3   \r\nA-2,99.99,10\r\n\r\n"
    with pytest.raises(DuplicateFileError):
        guard.load(write(tmp_path, "orders-copy.csv", resaved))


def test_raw_hash_mode_ignores_cosmetic_normalisation(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA, MemoryHashStore(), hash_mode="raw")
    guard.load(write(tmp_path, "orders.csv", GOOD_CSV))
    resaved = GOOD_CSV.replace(b"\n", b"\r\n")
    report = guard.load(write(tmp_path, "orders-copy.csv", resaved))
    assert report.duplicate is False


def test_different_content_is_not_a_duplicate(tmp_path: Path) -> None:
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(write(tmp_path, "a.csv", GOOD_CSV))
    report = guard.load(write(tmp_path, "b.csv", b"sku,price,qty\nB-9,1.00,1\n"))
    assert report.ok


def test_force_imports_a_known_file_again(tmp_path: Path) -> None:
    path = write(tmp_path, "orders.csv", GOOD_CSV)
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(path)
    report = guard.load(path, force=True)
    assert report.ok
    assert report.duplicate is False


def test_duplicate_can_be_returned_instead_of_raised(tmp_path: Path) -> None:
    path = write(tmp_path, "orders.csv", GOOD_CSV)
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(path)
    report = guard.load(path, raise_on_duplicate=False)
    assert report.duplicate is True
    assert report.accepted == []
    with pytest.raises(DuplicateFileError):
        report.raise_if_failed()


def test_check_reports_a_known_file_without_reading_it(tmp_path: Path) -> None:
    path = write(tmp_path, "orders.csv", GOOD_CSV)
    guard = ImportGuard(SCHEMA, MemoryHashStore())
    assert guard.check(path) is None
    guard.load(path)
    assert guard.check(path) is not None


def test_json_store_persists_between_runs(tmp_path: Path) -> None:
    store_path = tmp_path / "seen.json"
    path = write(tmp_path, "orders.csv", GOOD_CSV)

    ImportGuard(SCHEMA, JsonFileHashStore(store_path)).load(path)
    saved = json.loads(store_path.read_text(encoding="utf-8"))
    assert len(saved) == 2  # raw and normalised digests

    with pytest.raises(DuplicateFileError):
        ImportGuard(SCHEMA, JsonFileHashStore(store_path)).load(path)


# --- row errors ------------------------------------------------------------


def test_row_errors_carry_row_column_and_reason(tmp_path: Path) -> None:
    bad = b"sku,price,qty\nA-1,abc,3\nA-2,10.00,\n"
    guard = ImportGuard(SCHEMA)
    report = guard.load(write(tmp_path, "bad.csv", bad))

    assert report.ok is False
    assert report.total_rows == 2
    assert report.accepted == []
    assert report.errors == [
        RowError(2, "price", "expected a decimal number, got 'abc'", "abc"),
        RowError(3, "qty", "required value is missing"),
    ]
    assert str(report.errors[0]) == (
        "row 2, column 'price': expected a decimal number, got 'abc' (value 'abc')"
    )


def test_rows_with_errors_are_excluded_but_good_rows_are_kept(tmp_path: Path) -> None:
    mixed = b"sku,price,qty\nA-1,5.00,1\nA-2,oops,2\nA-3,7.00,3\n"
    report = ImportGuard(SCHEMA).load(write(tmp_path, "mixed.csv", mixed))

    assert [row["sku"] for row in report.accepted] == ["A-1", "A-3"]
    assert report.rejected_rows == 1
    assert len(report.errors) == 1


def test_a_row_can_produce_more_than_one_error(tmp_path: Path) -> None:
    report = ImportGuard(SCHEMA).load(write(tmp_path, "e.csv", b"sku,price,qty\n,x,y\n"))
    assert len(report.errors) == 3
    assert report.rejected_rows == 1


def test_validation_failure_can_be_raised(tmp_path: Path) -> None:
    report = ImportGuard(SCHEMA).load(write(tmp_path, "e.csv", b"sku,price,qty\nA,x,1\n"))
    with pytest.raises(ValidationFailedError):
        report.raise_if_failed()


def test_date_column_reports_its_own_reason(tmp_path: Path) -> None:
    schema = Schema((Column("sku"), Column("due", to_date)))
    report = ImportGuard(schema).load(write(tmp_path, "d.csv", b"sku,due\nA,31/01/2026\n"))
    assert "YYYY-MM-DD" in report.errors[0].reason


# --- schema errors ---------------------------------------------------------


def test_missing_required_column_is_a_schema_error(tmp_path: Path) -> None:
    with pytest.raises(SchemaError, match="missing required column"):
        ImportGuard(SCHEMA).load(write(tmp_path, "m.csv", b"sku,qty\nA,1\n"))


def test_strict_columns_reject_an_unknown_column(tmp_path: Path) -> None:
    schema = Schema(SCHEMA.columns, strict_columns=True)
    data = b"sku,price,qty,colour\nA,1.00,1,red\n"
    with pytest.raises(SchemaError, match="unexpected column"):
        ImportGuard(schema).load(write(tmp_path, "x.csv", data))


def test_schema_from_dict_reads_types(tmp_path: Path) -> None:
    schema = Schema.from_dict(
        {"columns": [{"name": "sku"}, {"name": "price", "type": "decimal"}]}
    )
    report = ImportGuard(schema).load(write(tmp_path, "t.csv", b"sku,price\nA,1.25\n"))
    assert report.accepted == [{"sku": "A", "price": Decimal("1.25")}]


def test_schema_from_dict_rejects_an_unknown_type() -> None:
    with pytest.raises(SchemaError, match="unknown type"):
        Schema.from_dict({"columns": [{"name": "sku", "type": "money"}]})


def test_duplicate_column_names_are_refused() -> None:
    with pytest.raises(SchemaError, match="duplicate column"):
        Schema((Column("sku"), Column("sku")))


# --- report and CLI --------------------------------------------------------


def test_report_format_lists_every_error(tmp_path: Path) -> None:
    report = ImportGuard(SCHEMA).load(
        write(tmp_path, "f.csv", b"sku,price,qty\nA,x,1\nB,y,2\n")
    )
    text = report.format()
    lines = text.splitlines()
    assert lines[0] == "f.csv: 2 row(s), 0 accepted, 2 rejected"
    assert "row 2, column 'price'" in lines[1]
    assert "row 3, column 'price'" in lines[2]


def test_report_to_dict_is_json_ready(tmp_path: Path) -> None:
    report = ImportGuard(SCHEMA).load(write(tmp_path, "g.csv", b"sku,price,qty\nA,x,1\n"))
    payload = report.to_dict()
    assert payload["rejected_rows"] == 1
    assert payload["errors"][0]["column"] == "price"
    json.dumps(payload)


def test_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    schema_path = tmp_path / "schema.json"
    schema_path.write_text(
        json.dumps(
            {
                "columns": [
                    {"name": "sku"},
                    {"name": "price", "type": "decimal"},
                    {"name": "qty", "type": "int"},
                ]
            }
        ),
        encoding="utf-8",
    )
    store = tmp_path / "seen.json"
    good = write(tmp_path, "good.csv", GOOD_CSV)

    assert main([str(good), "--schema", str(schema_path), "--store", str(store)]) == EXIT_OK
    assert "2 accepted" in capsys.readouterr().out

    assert main([str(good), "--schema", str(schema_path), "--store", str(store)]) == EXIT_DUPLICATE

    bad = write(tmp_path, "bad.csv", b"sku,price,qty\nA,x,1\n")
    assert main([str(bad), "--schema", str(schema_path)]) == EXIT_INVALID_ROWS

    broken = tmp_path / "broken.json"
    broken.write_text("{}", encoding="utf-8")
    assert main([str(good), "--schema", str(broken)]) == EXIT_BAD_SCHEMA


def test_cli_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    schema_path = tmp_path / "schema.json"
    schema_path.write_text('{"columns": [{"name": "sku"}]}', encoding="utf-8")
    good = write(tmp_path, "one.csv", b"sku\nA\n")
    assert main([str(good), "--schema", str(schema_path), "--json"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_rows"] == 1
    assert payload["accepted"] == 1


# --- Excel -----------------------------------------------------------------


def test_xlsx_file_is_read_and_validated(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["sku", "price", "qty"])
    sheet.append(["A-1", 1234.5, 3])
    sheet.append(["A-2", "oops", 4])
    path = tmp_path / "orders.xlsx"
    workbook.save(path)

    report = ImportGuard(SCHEMA).load(path)
    assert report.total_rows == 2
    assert report.accepted == [{"sku": "A-1", "price": Decimal("1234.5"), "qty": 3}]
    assert report.errors[0].row == 3
    assert report.errors[0].column == "price"


def test_xlsx_duplicate_is_detected(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["sku", "price", "qty"])
    sheet.append(["A-1", 1.0, 1])
    path = tmp_path / "one.xlsx"
    workbook.save(path)

    guard = ImportGuard(SCHEMA, MemoryHashStore())
    guard.load(path)
    with pytest.raises(DuplicateFileError):
        guard.load(path)
