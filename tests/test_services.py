"""Tests for services.py: pure functions over a list of transactions.
No files are involved, so each test builds its own small list."""

from datetime import date

import pytest

from budget_manager.models import Transaction
from budget_manager.services import (
    add_transaction,
    filter_by_month,
    next_id,
    summarize,
    import_transactions,
    remove_transaction,
)


def make(id, day, kind, category, amount):
    """Shortcut to build a Transaction for the tests (always EUR)."""
    return Transaction(id, day, kind, category, amount, "EUR")


SEPTEMBER_AND_OCTOBER = [
    make("T001", "2026-09-01", "income", "salary", 2500.0),
    make("T002", "2026-09-04", "expense", "food", 18.5),
    make("T003", "2026-09-10", "expense", "transport", 45.0),
    make("T004", "2026-09-12", "expense", "food", 6.5),
    make("T005", "2026-10-02", "expense", "housing", 700.0),
]


# ---------- next_id ----------

def test_next_id_on_empty_list():
    assert next_id([]) == "T001"


def test_next_id_uses_highest_not_count():
    # Two transactions, but T009 exists: the next one is T010, not T003.
    transactions = [make("T009", "2026-09-01", "expense", "food", 1.0),
                    make("T001", "2026-09-01", "expense", "food", 1.0)]
    assert next_id(transactions) == "T010"


def test_next_id_grows_past_three_digits():
    assert next_id([make("T999", "2026-09-01", "expense", "food", 1.0)]) == "T1000"


# ---------- add_transaction ----------

def test_add_on_empty_list_creates_t001():
    result = add_transaction([], 18.5, "food", date_text="2026-09-04")
    assert len(result) == 1
    assert result[0] == make("T001", "2026-09-04", "expense", "food", 18.5)


def test_add_validates_and_cleans_raw_values():
    result = add_transaction([], "2500", " Salary ", kind="Income", date_text="2026-09-01")
    assert result[0] == make("T001", "2026-09-01", "income", "salary", 2500.0)


def test_add_uses_today_when_no_date():
    result = add_transaction([], 10, "food")
    assert result[0].date == date.today().isoformat()


def test_add_does_not_modify_the_original_list():
    original = [make("T001", "2026-09-01", "expense", "food", 5.0)]
    result = add_transaction(original, 10, "food", date_text="2026-09-02")
    assert len(original) == 1
    assert len(result) == 2


def test_add_invalid_value_raises_and_keeps_list():
    original = [make("T001", "2026-09-01", "expense", "food", 5.0)]
    with pytest.raises(ValueError, match="must be > 0"):
        add_transaction(original, -5, "food")
    assert len(original) == 1


def test_add_rejects_more_than_two_decimals_and_keeps_list():
    original = [make("T001", "2026-09-01", "expense", "food", 5.0)]
    with pytest.raises(ValueError, match="at most 2 decimal places, got '18.555'"):
        add_transaction(original, "18.555", "food")
    assert len(original) == 1


def test_add_rejects_salary_as_expense():
    with pytest.raises(ValueError, match="category 'salary' is not an expense category"):
        add_transaction([], 2500, "salary", date_text="2026-09-01")  # kind defaults to expense


def test_add_rejects_food_as_income():
    original = [make("T001", "2026-09-01", "expense", "food", 5.0)]
    with pytest.raises(ValueError, match="category 'food' is not an income category"):
        add_transaction(original, 10, "food", kind="income", date_text="2026-09-02")
    assert len(original) == 1


@pytest.mark.parametrize("kind", ["income", "expense"])
def test_add_accepts_other_for_both_kinds(kind):
    result = add_transaction([], 10, "other", kind=kind, date_text="2026-09-01")
    assert result[0].kind == kind


# ---------- filter_by_month ----------

def test_filter_by_month_keeps_only_that_month():
    result = filter_by_month(SEPTEMBER_AND_OCTOBER, "2026-09")
    assert [t.id for t in result] == ["T001", "T002", "T003", "T004"]


def test_filter_by_month_without_data_is_empty():
    assert filter_by_month(SEPTEMBER_AND_OCTOBER, "2026-11") == []


def test_filter_by_month_rejects_bad_month():
    with pytest.raises(ValueError, match="YYYY-MM"):
        filter_by_month(SEPTEMBER_AND_OCTOBER, "2026-13")


# ---------- summarize ----------

def test_summarize_totals_and_categories():
    result = summarize(filter_by_month(SEPTEMBER_AND_OCTOBER, "2026-09"))["EUR"]
    assert result["income"] == 2500.0
    assert result["expenses"] == 70.0
    assert result["balance"] == 2430.0
    assert result["expenses_by_category"] == {"food": 25.0, "transport": 45.0}


def test_summarize_empty_list():
    assert summarize([]) == {}


def test_summarize_rounds_float_noise():
    # 0.1 + 0.2 is 0.30000000000000004 with float; the summary shows 0.3.
    transactions = [make("T001", "2026-09-01", "expense", "food", 0.1),
                    make("T002", "2026-09-02", "expense", "food", 0.2)]
    assert summarize(transactions)["EUR"]["expenses"] == 0.3

def test_summarize_keeps_currencies_apart():
    transactions = [
        make("T001", "2026-09-01", "income", "salary", 2500.0),
        make("T002", "2026-09-02", "expense", "food", 20.0),
        Transaction("T003", "2026-09-03", "expense", "food", 64.0, "USD"),
    ]
    result = summarize(transactions)
    assert list(result) == ["EUR", "USD"]
    assert result["EUR"]["balance"] == 2480.0
    assert result["USD"]["balance"] == -64.0
    assert result["USD"]["expenses_by_category"] == {"food": 64.0}

def test_summarize_sorts_the_currencies_alphabetically():
    transactions = [
        Transaction("T001", "2026-09-01", "expense", "food", 1500.0, "JPY"),
        Transaction("T002", "2026-09-02", "expense", "food", 12.5, "CHF"),
        Transaction("T003", "2026-09-03", "income", "salary", 3000.0, "CAD"),
        make("T004", "2026-09-04", "expense", "food", 20.0),
    ]
    result = summarize(transactions)
    assert list(result) == ["CAD", "CHF", "EUR", "JPY"]
    assert result["JPY"]["expenses"] == 1500.0

# ---------- import_transactions ----------

def test_import_renumbers_after_existing_ids():
    existing = [make("T001", "2026-09-01", "income", "salary", 2500.0),
                make("T007", "2026-09-02", "expense", "food", 10.0)]
    imported = [make("T001", "2026-10-01", "expense", "food", 5.0),
                make("T002", "2026-10-02", "expense", "transport", 3.0)]
    result = import_transactions(existing, imported)
    assert [t.id for t in result] == ["T001", "T007", "T008", "T009"]
    assert len(existing) == 2  # the original list is not modified


def test_import_into_empty_list_starts_at_t001():
    imported = [make("T050", "2026-10-01", "expense", "food", 5.0)]
    assert [t.id for t in import_transactions([], imported)] == ["T001"]

# ---------- remove_transaction ----------

def test_remove_returns_a_new_list_without_that_id():
    result = remove_transaction(SEPTEMBER_AND_OCTOBER, "T003")
    assert [t.id for t in result] == ["T001", "T002", "T004", "T005"]
    assert len(SEPTEMBER_AND_OCTOBER) == 5  # the original list is not modified


def test_remove_missing_id_raises():
    with pytest.raises(ValueError, match="no transaction with id T999; nothing was deleted"):
        remove_transaction(SEPTEMBER_AND_OCTOBER, "T999")


def test_remove_from_empty_list_raises():
    with pytest.raises(ValueError, match="no transaction with id T001"):
        remove_transaction([], "T001")


def test_next_id_reuses_the_id_after_removing_the_highest():
    # Documented behavior: next_id is highest + 1, so T005 comes back.
    result = remove_transaction(SEPTEMBER_AND_OCTOBER, "T005")
    assert next_id(result) == "T005"


def test_next_id_does_not_reuse_a_lower_id():
    # Boundary: removing any id below the highest leaves a gap that is not reused.
    result = remove_transaction(SEPTEMBER_AND_OCTOBER, "T002")
    assert next_id(result) == "T006"
