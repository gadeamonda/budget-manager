"""Tests for analysis.py: a few transactions become a DataFrame, exactly as
analyze does, and the tests check the pandas tables."""

from budget_manager.analysis import (
    expenses_by_category,
    monthly_totals,
    transactions_to_frame,
)
from budget_manager.models import Transaction

TRANSACTIONS = [
    Transaction("T001", "2026-09-01", "income", "salary", 2500.0, "EUR"),
    Transaction("T002", "2026-09-04", "expense", "food", 18.5, "EUR"),
    Transaction("T003", "2026-09-10", "expense", "food", 6.5, "EUR"),
    Transaction("T004", "2026-10-02", "expense", "housing", 700.0, "EUR"),
    Transaction("T005", "2026-10-03", "expense", "food", 64.0, "USD"),
]


def test_frame_has_real_types_and_month():
    df = transactions_to_frame(TRANSACTIONS)
    assert df["amount"].sum() == 3289.0
    assert df["date"].dt.year.unique().tolist() == [2026]
    assert list(df["month"]) == ["2026-09", "2026-09", "2026-09", "2026-10", "2026-10"]


def test_monthly_totals_per_currency_and_month():
    table = monthly_totals(transactions_to_frame(TRANSACTIONS))
    assert table.loc[("EUR", "2026-09"), "income"] == 2500.0
    assert table.loc[("EUR", "2026-09"), "expense"] == 25.0
    assert table.loc[("EUR", "2026-09"), "balance"] == 2475.0
    # October in EUR has no income: the column is still there, with 0.
    assert table.loc[("EUR", "2026-10"), "income"] == 0
    assert table.loc[("USD", "2026-10"), "balance"] == -64.0


def test_expenses_by_category_keeps_currencies_apart():
    table = expenses_by_category(transactions_to_frame(TRANSACTIONS))
    assert list(table.columns) == ["EUR", "USD"]
    assert table.loc["food", "EUR"] == 25.0
    assert table.loc["food", "USD"] == 64.0
    assert table.loc["housing", "USD"] == 0
    assert table.index[0] == "housing"  # largest first


def test_frame_of_no_transactions_is_empty():
    df = transactions_to_frame([])
    assert len(df) == 0
    assert "month" in df.columns