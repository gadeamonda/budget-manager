"""Tests for analysis.py: each test exports a few transactions to a CSV in
tmp_path, exactly as analyze does, and checks the pandas tables."""

from budget_manager.analysis import expenses_by_category, load_csv, monthly_totals
from budget_manager.models import Transaction
from budget_manager.storage import export_csv

TRANSACTIONS = [
    Transaction("T001", "2026-09-01", "income", "salary", 2500.0, "EUR"),
    Transaction("T002", "2026-09-04", "expense", "food", 18.5, "EUR"),
    Transaction("T003", "2026-09-10", "expense", "food", 6.5, "EUR"),
    Transaction("T004", "2026-10-02", "expense", "housing", 700.0, "EUR"),
    Transaction("T005", "2026-10-03", "expense", "food", 64.0, "USD"),
]


def load(tmp_path):
    path = tmp_path / "transactions.csv"
    export_csv(path, TRANSACTIONS)
    return load_csv(path)


def test_load_csv_adds_month(tmp_path):
    df = load(tmp_path)
    assert list(df["month"]) == ["2026-09", "2026-09", "2026-09", "2026-10", "2026-10"]


def test_monthly_totals_per_currency_and_month(tmp_path):
    table = monthly_totals(load(tmp_path))
    assert table.loc[("EUR", "2026-09"), "income"] == 2500.0
    assert table.loc[("EUR", "2026-09"), "expense"] == 25.0
    assert table.loc[("EUR", "2026-09"), "balance"] == 2475.0
    # October in EUR has no income: the column is still there, with 0.
    assert table.loc[("EUR", "2026-10"), "income"] == 0
    assert table.loc[("USD", "2026-10"), "balance"] == -64.0


def test_expenses_by_category_keeps_currencies_apart(tmp_path):
    table = expenses_by_category(load(tmp_path))
    assert list(table.columns) == ["EUR", "USD"]
    assert table.loc["food", "EUR"] == 25.0
    assert table.loc["food", "USD"] == 64.0
    assert table.loc["housing", "USD"] == 0
    assert table.index[0] == "housing"  # largest first