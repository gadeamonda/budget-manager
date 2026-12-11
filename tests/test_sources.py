"""Tests for sources.py: reading and validating CSV and JSON files from outside."""

from pathlib import Path

import pytest

from budget_manager.models import Transaction
from budget_manager.sources import validate_source
from budget_manager.storage import StorageError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
SAMPLE_CSV = PROJECT_ROOT / "data" / "demo" / "sample_transactions.csv"
HEADER = "id,date,kind,category,amount,currency\n"


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# ---------- valid files ----------

def test_sample_csv_is_all_valid():
    transactions, errors, notices = validate_source(SAMPLE_CSV)
    assert len(transactions) == 27
    assert errors == []
    assert {t.currency for t in transactions} == {"EUR", "USD"}
    assert notices == []


def test_columns_can_be_in_any_order(tmp_path):
    path = write(tmp_path, "reordered.csv",
                 "currency,amount,category,kind,date,id\n"
                 "EUR,5,food,expense,2026-09-01,T001\n")
    transactions, errors, notices = validate_source(path)
    assert transactions[0].amount == 5.0
    assert errors == []


def test_header_only_has_no_records(tmp_path):
    assert validate_source(write(tmp_path, "header.csv", HEADER)) == ([], [], [])


# ---------- invalid records: reported, never fixed ----------

def test_invalid_csv_reports_every_bad_row():
    path = FIXTURES / "invalid_transactions.csv"
    before = path.read_bytes()

    transactions, errors, notices = validate_source(path)

    assert [t.id for t in transactions] == ["T001", "T015"]
    assert len(errors) == 14
    # T002 is in records 2 and 3: both copies are rejected, not only the second.
    assert errors[:2] == [
        "Record 2 (T002): duplicate id T002, every copy is rejected (records 2, 3)",
        "Record 3 (T002): duplicate id T002, every copy is rejected (records 2, 3)",
    ]
    assert path.read_bytes() == before  # the file was not modified


def test_json_uses_the_same_validation():
    transactions, errors, notices = validate_source(FIXTURES / "invalid_transactions.json")
    assert len(transactions) == 3
    assert len(errors) == 3


def test_row_with_fewer_values_is_an_invalid_record(tmp_path):
    path = write(tmp_path, "short.csv",
                 HEADER + "T001,2026-09-01,expense,food,5,EUR\n"
                          "T002,2026-09-02,expense,food,5\n")
    transactions, errors, notices = validate_source(path)
    assert [t.id for t in transactions] == ["T001"]
    assert errors[0].startswith("Record 2 (T002): unsupported currency")


# ---------- invalid files: the whole file is rejected ----------

def test_missing_column_rejects_the_file():
    with pytest.raises(StorageError, match=r"missing column\(s\): currency"):
        validate_source(FIXTURES / "invalid_missing_column.csv")


def test_column_names_are_read_without_spaces(tmp_path):
    path = write(tmp_path, "spaces.csv",
                 "id, date ,kind,category, amount,currency \n"
                 "T001,2026-09-01,expense,food,5,EUR\n")
    transactions, errors, notices = validate_source(path)
    assert transactions == [Transaction("T001", "2026-09-01", "expense", "food", 5.0, "EUR")]
    assert errors == []
    assert notices == []


def test_names_that_repeat_after_removing_spaces_reject_the_file(tmp_path):
    path = write(tmp_path, "repeated.csv",
                 "id,date,kind,category, amount,amount,currency\n"
                 "T001,2026-09-01,expense,food,5,6,EUR\n")
    with pytest.raises(StorageError, match=r"column\(s\) more than once: amount"):
        validate_source(path)


def test_a_column_written_twice_rejects_the_file(tmp_path):
    # pandas would rename the second one "amount.1"; it must not be ignored.
    path = write(tmp_path, "twice.csv",
                 "id,date,kind,category,amount,amount,currency\n"
                 "T001,2026-09-01,expense,food,5,6,EUR\n")
    with pytest.raises(StorageError, match=r"column\(s\) more than once: amount"):
        validate_source(path)


def test_extra_column_is_ignored_with_a_notice(tmp_path):
    path = write(tmp_path, "notes.csv",
                 "id,date,kind,category,amount,currency,note\n"
                 "T001,2026-09-01,expense,food,5,EUR,lunch\n")
    transactions, errors, notices = validate_source(path)
    assert transactions == [Transaction("T001", "2026-09-01", "expense", "food", 5.0, "EUR")]
    assert "lunch" not in transactions[0].to_dict().values()
    assert errors == []
    assert notices == ["ignored column(s): note"]


def test_trailing_comma_column_is_ignored_with_a_notice(tmp_path):
    # Boundary: a trailing comma makes a column with no name ("Unnamed: 6").
    path = write(tmp_path, "trailing.csv",
                 "id,date,kind,category,amount,currency,\n"
                 "T001,2026-09-01,expense,food,5,EUR,\n")
    transactions, errors, notices = validate_source(path)
    assert [t.id for t in transactions] == ["T001"]
    assert errors == []
    assert notices == ["ignored column(s): Unnamed: 6"]


def test_json_extra_field_stays_an_invalid_record(tmp_path):
    path = write(tmp_path, "extra.json",
                 '[{"id": "T001", "date": "2026-09-01", "kind": "expense", '
                 '"category": "food", "amount": 5, "currency": "EUR", "note": "lunch"}]')
    transactions, errors, notices = validate_source(path)
    assert transactions == []
    assert errors == ["Record 1 (T001): unexpected field(s): note"]
    assert notices == []


@pytest.mark.parametrize("rows", [
    "T001,2026-09-01,expense,food,5,EUR,oops\n",
    "T001,2026-09-01,expense,food,5,EUR\nT002,2026-09-02,expense,food,5,EUR,oops\n",
])
def test_row_with_more_values_rejects_the_file(tmp_path, rows):
    path = write(tmp_path, "extra.csv", HEADER + rows)
    with pytest.raises(StorageError, match="more values than columns"):
        validate_source(path)


def test_empty_file_is_an_error(tmp_path):
    with pytest.raises(StorageError, match="is empty"):
        validate_source(write(tmp_path, "empty.csv", ""))


def test_other_extensions_are_rejected(tmp_path):
    with pytest.raises(StorageError, match=r"must be a \.csv or \.json file"):
        validate_source(write(tmp_path, "data.txt", "hello"))


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(StorageError, match="does not exist"):
        validate_source(tmp_path / "nope.csv")