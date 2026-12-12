"""Tests for validation.py: each validator accepts clean input,
normalizes it, and rejects bad input with a clear ValueError."""

import pytest

from budget_manager.models import Transaction
from budget_manager.validation import (
    parse_record,
    validate_amount,
    validate_category,
    validate_category_for_kind,
    validate_currency,
    validate_date,
    validate_id,
    validate_kind,
    validate_month,
)


# ---------- validate_amount ----------

def test_amount_accepts_number_and_text():
    assert validate_amount(18.5) == 18.5
    assert validate_amount(10) == 10.0
    assert validate_amount(" 18.5 ") == 18.5


@pytest.mark.parametrize("bad", [0, -5, "-3"])
def test_amount_rejects_zero_and_negative(bad):
    with pytest.raises(ValueError, match="must be > 0"):
        validate_amount(bad)


@pytest.mark.parametrize("bad", ["abc", "", None, True])
def test_amount_rejects_non_numbers(bad):
    # True is the important one: bool is a subclass of int.
    with pytest.raises(ValueError, match="must be a number"):
        validate_amount(bad)


@pytest.mark.parametrize("good, expected", [
    (10.99, 10.99),
    (10.9, 10.9),
    (10, 10.0),
    ("10.50", 10.5),    # a trailing zero is not a decimal place
    ("10.500", 10.5),   # boundary: still 1 decimal place after normalizing
    (0.01, 0.01),       # boundary: the smallest amount, one cent
])
def test_amount_accepts_up_to_two_decimals(good, expected):
    assert validate_amount(good) == expected


@pytest.mark.parametrize("bad, shown", [
    (10.999, "'10.999'"),   # a float, as loaded from JSON
    ("10.999", "'10.999'"),
    ("0.001", "'0.001'"),   # boundary: 3 decimals, even below one cent
])
def test_amount_rejects_more_than_two_decimals(bad, shown):
    with pytest.raises(ValueError) as error:
        validate_amount(bad)
    assert str(error.value) == f"amount must have at most 2 decimal places, got {shown}"


# ---------- kind, category, currency ----------

def test_kind_is_normalized():
    assert validate_kind(" Income ") == "income"


def test_kind_rejects_unknown():
    with pytest.raises(ValueError, match="kind must be one of"):
        validate_kind("gift")


def test_category_is_normalized():
    assert validate_category(" Food ") == "food"


def test_category_rejects_unknown():
    with pytest.raises(ValueError, match="unknown category 'pizza'"):
        validate_category("pizza")


def test_category_rejects_non_text():
    with pytest.raises(ValueError, match="must be text"):
        validate_category(5)


# ---------- category against kind ----------

EXPENSE_LIST = "entertainment, food, health, housing, other, transport"


def test_salary_is_not_an_expense_category():
    with pytest.raises(ValueError) as error:
        validate_category_for_kind("salary", "expense")
    assert str(error.value) == (
        f"category 'salary' is not an expense category; use one of: {EXPENSE_LIST}"
    )


def test_food_is_not_an_income_category():
    with pytest.raises(ValueError) as error:
        validate_category_for_kind("food", "income")
    assert str(error.value) == (
        "category 'food' is not an income category; use one of: other, salary"
    )


@pytest.mark.parametrize("kind", ["income", "expense"])
def test_other_fits_both_kinds(kind):
    # Boundary: the only category in both lists.
    assert validate_category_for_kind("other", kind) == "other"


def test_parse_record_rejects_category_of_the_other_kind():
    record = {**VALID_RECORD, "id": "T003", "category": "salary"}
    with pytest.raises(
        ValueError,
        match=r"Record 3 \(T003\): category 'salary' is not an expense category",
    ):
        parse_record(record, 3)


def test_parse_record_checks_the_cleaned_values():
    # " Salary " and "INCOME" are normalized first, then they match.
    record = {**VALID_RECORD, "category": " Salary ", "kind": "INCOME"}
    assert parse_record(record, 1).category == "salary"


def test_parse_record_accepts_other_as_income():
    record = {**VALID_RECORD, "category": "other", "kind": "income"}
    assert parse_record(record, 1).kind == "income"


def test_currency_is_uppercased():
    assert validate_currency(" eur ") == "EUR"


def test_currency_accepts_usd():
    assert validate_currency(" usd ") == "USD"


@pytest.mark.parametrize("value, expected", [(" jpy ", "JPY"), ("chf", "CHF"), ("Cad", "CAD")])
def test_currency_accepts_jpy_chf_cad(value, expected):
    assert validate_currency(value) == expected


def test_currency_rejects_unsupported():
    with pytest.raises(ValueError, match="unsupported currency"):
        validate_currency("GBP")


# ---------- validate_date and validate_month ----------

def test_date_accepts_real_date():
    assert validate_date(" 2026-09-04 ") == "2026-09-04"
    assert validate_date("2024-02-29") == "2024-02-29"  # leap year


@pytest.mark.parametrize("bad", ["2026-13-01", "2026-02-30", "2026-02-29", "04/09/2026", ""])
def test_date_rejects_impossible_dates(bad):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        validate_date(bad)


@pytest.mark.parametrize("bad", ["20260904", "2026-W36-5"])
def test_date_rejects_other_iso_formats(bad):
    # fromisoformat accepts these since Python 3.11; we must not.
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        validate_date(bad)


def test_month_accepts_and_rejects():
    assert validate_month("2026-09") == "2026-09"
    with pytest.raises(ValueError, match="YYYY-MM"):
        validate_month("2026-13")


# ---------- validate_id ----------

@pytest.mark.parametrize("good", ["T001", "T1000"])
def test_id_accepts_t_and_digits(good):
    assert validate_id(good) == good


@pytest.mark.parametrize("bad", ["t001", "T", "001", "T01a", "T²"])
def test_id_rejects_bad_shapes(bad):
    with pytest.raises(ValueError, match="'T' followed by digits"):
        validate_id(bad)


# ---------- parse_record ----------

VALID_RECORD = {
    "id": "T001",
    "date": "2026-09-04",
    "kind": "expense",
    "category": "food",
    "amount": 18.5,
    "currency": "EUR",
}


def test_parse_record_builds_transaction():
    expected = Transaction("T001", "2026-09-04", "expense", "food", 18.5, "EUR")
    assert parse_record(VALID_RECORD, 1) == expected


def test_parse_record_adds_position_and_id_to_errors():
    record = {**VALID_RECORD, "id": "T004", "amount": -12.0}
    with pytest.raises(ValueError, match=r"Record 4 \(T004\): amount must be > 0"):
        parse_record(record, 4)


def test_parse_record_rejects_three_decimals_from_json():
    record = {**VALID_RECORD, "id": "T002", "amount": 18.505}
    with pytest.raises(
        ValueError,
        match=r"Record 2 \(T002\): amount must have at most 2 decimal places, got '18.505'",
    ):
        parse_record(record, 2)


def test_parse_record_reports_missing_field():
    record = {key: value for key, value in VALID_RECORD.items() if key != "category"}
    with pytest.raises(ValueError, match="missing field"):
        parse_record(record, 1)


def test_parse_record_reports_extra_field():
    record = {**VALID_RECORD, "note": "lunch"}
    with pytest.raises(ValueError, match="unexpected field"):
        parse_record(record, 1)


def test_parse_record_without_id_still_has_prefix():
    record = {key: value for key, value in VALID_RECORD.items() if key != "id"}
    with pytest.raises(ValueError, match=r"Record 9 \(\?\)"):
        parse_record(record, 9)


def test_parse_record_rejects_non_dict():
    with pytest.raises(ValueError, match="must be an object"):
        parse_record("T010", 10)

@pytest.mark.parametrize("bad", ["inf", "-inf", "nan", float("inf")])
def test_amount_rejects_infinity_and_nan(bad):
    with pytest.raises(ValueError, match="finite"):
        validate_amount(bad)
