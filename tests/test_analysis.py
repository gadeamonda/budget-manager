"""Tests for analysis.py: a few transactions become a DataFrame, exactly as
analyze does, and the tests check the pandas tables."""

import pandas as pd
import pytest

from budget_manager.analysis import (
    category_ranking,
    export_reports,
    filter_frame,
    invalid_rows,
    monthly_summary,
    overview,
    split_error_message,
    transactions_to_frame,
)
from budget_manager.models import Transaction
from budget_manager.sources import validate_source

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


# ---------- normal summaries ----------
# EUR: income 2500; expenses 18.5 + 6.5 (food) + 700 (housing) = 725.
# USD: one expense of 64 (food).

def test_overview_per_currency():
    table = overview(transactions_to_frame(TRANSACTIONS))
    assert table.loc["EUR"].to_dict() == {
        "transactions": 4, "income": 2500.0, "expenses": 725.0, "balance": 1775.0,
    }
    assert table.loc["USD"].to_dict() == {
        "transactions": 1, "income": 0.0, "expenses": 64.0, "balance": -64.0,
    }


def test_monthly_summary_per_currency_and_month():
    table = monthly_summary(transactions_to_frame(TRANSACTIONS))
    assert table.loc[("EUR", "2026-09"), "income"] == 2500.0
    assert table.loc[("EUR", "2026-09"), "expenses"] == 25.0
    assert table.loc[("EUR", "2026-09"), "balance"] == 2475.0
    # October in EUR has no income: the column is still there, with 0.
    assert table.loc[("EUR", "2026-10"), "income"] == 0
    assert table.loc[("USD", "2026-10"), "balance"] == -64.0


def test_category_ranking_highest_first_within_each_currency():
    table = category_ranking(transactions_to_frame(TRANSACTIONS))
    assert list(table.index) == [("EUR", "housing"), ("EUR", "food"), ("USD", "food")]
    assert list(table["rank"]) == [1, 2, 1]
    assert list(table["expenses"]) == [700.0, 25.0, 64.0]


def test_category_share_uses_the_total_of_its_own_currency():
    table = category_ranking(transactions_to_frame(TRANSACTIONS))
    assert table.loc[("EUR", "housing"), "share_pct"] == 96.55  # 700 / 725
    assert table.loc[("EUR", "food"), "share_pct"] == 3.45      # 25 / 725
    assert table.loc[("USD", "food"), "share_pct"] == 100.0     # 64 / 64, not / 789


# ---------- filters ----------

def test_filter_by_month():
    df = filter_frame(transactions_to_frame(TRANSACTIONS), month="2026-09")
    assert list(df["id"]) == ["T001", "T002", "T003"]


def test_filter_by_category():
    df = filter_frame(transactions_to_frame(TRANSACTIONS), category="food")
    assert list(df["id"]) == ["T002", "T003", "T005"]


def test_filter_by_month_and_category():
    df = filter_frame(transactions_to_frame(TRANSACTIONS), month="2026-10", category="food")
    assert list(df["id"]) == ["T005"]
    assert overview(df).loc["USD", "expenses"] == 64.0


def test_filter_without_matches_is_empty():
    df = filter_frame(transactions_to_frame(TRANSACTIONS), month="2025-01")
    assert df.empty


# ---------- boundary cases ----------

def test_only_income_has_zero_expenses_and_no_ranking():
    df = filter_frame(transactions_to_frame(TRANSACTIONS), category="salary")
    assert overview(df).loc["EUR", "expenses"] == 0.0
    assert category_ranking(df).empty  # nothing to divide: analyze shows N/A


def test_frame_of_no_transactions_is_empty():
    df = transactions_to_frame([])
    assert len(df) == 0
    assert "month" in df.columns




# ---------- export and read back ----------

def test_export_writes_every_report_with_named_columns(tmp_path):
    df = transactions_to_frame(TRANSACTIONS)
    paths = export_reports(df, tmp_path / "reports", analyzed_file=tmp_path / "data.json",
                           errors=[])

    assert [path.name for path in paths] == [
        "overview.csv", "monthly_summary.csv", "category_ranking.csv", "transactions.csv",
        "invalid_rows.csv",
    ]
    monthly = pd.read_csv(tmp_path / "reports" / "monthly_summary.csv")
    assert list(monthly.columns) == ["currency", "month", "income", "expenses", "balance"]
    ranking = pd.read_csv(tmp_path / "reports" / "category_ranking.csv")
    assert list(ranking.columns) == ["currency", "category", "rank", "expenses", "share_pct"]


def test_exported_reports_read_back_with_the_same_values(tmp_path):
    df = transactions_to_frame(TRANSACTIONS)
    export_reports(df, tmp_path, analyzed_file=tmp_path / "data.json", errors=[])

    monthly = pd.read_csv(tmp_path / "monthly_summary.csv", dtype={"month": str})
    assert monthly.to_dict("records") == [
        {"currency": "EUR", "month": "2026-09", "income": 2500.0, "expenses": 25.0, "balance": 2475.0},
        {"currency": "EUR", "month": "2026-10", "income": 0.0, "expenses": 700.0, "balance": -700.0},
        {"currency": "USD", "month": "2026-10", "income": 0.0, "expenses": 64.0, "balance": -64.0},
    ]
    ranking = pd.read_csv(tmp_path / "category_ranking.csv")
    assert ranking.to_dict("records") == [
        {"currency": "EUR", "category": "housing", "rank": 1, "expenses": 700.0, "share_pct": 96.55},
        {"currency": "EUR", "category": "food", "rank": 2, "expenses": 25.0, "share_pct": 3.45},
        {"currency": "USD", "category": "food", "rank": 1, "expenses": 64.0, "share_pct": 100.0},
    ]


def test_exported_transactions_are_a_valid_source_again(tmp_path):
    df = filter_frame(transactions_to_frame(TRANSACTIONS), category="food")
    export_reports(df, tmp_path, analyzed_file=tmp_path / "data.json", errors=[])
    transactions, errors, notices = validate_source(tmp_path / "transactions.csv")
    assert errors == []
    assert notices == []
    assert transactions == [TRANSACTIONS[1], TRANSACTIONS[2], TRANSACTIONS[4]]


def test_export_never_overwrites_the_analyzed_file(tmp_path):
    analyzed = tmp_path / "transactions.csv"
    analyzed.write_text("the original data", encoding="utf-8")
    df = transactions_to_frame(TRANSACTIONS)

    with pytest.raises(ValueError, match="would overwrite"):
        export_reports(df, tmp_path, analyzed_file=analyzed, errors=[])

    assert analyzed.read_text(encoding="utf-8") == "the original data"
    assert not (tmp_path / "overview.csv").exists()  # nothing was written


def test_export_never_overwrites_an_analyzed_file_named_invalid_rows(tmp_path):
    analyzed = tmp_path / "invalid_rows.csv"
    analyzed.write_text("the original data", encoding="utf-8")
    df = transactions_to_frame(TRANSACTIONS)

    with pytest.raises(ValueError, match="would overwrite"):
        export_reports(df, tmp_path, analyzed_file=analyzed, errors=[])

    assert analyzed.read_text(encoding="utf-8") == "the original data"
    assert not (tmp_path / "overview.csv").exists()


ERRORS = [
    "Record 2 (T002): duplicate id T002, every copy is rejected (records 2, 3)",
    "Record 5 (T005): amount must be > 0, got -45.0",
    "Record 9 (?): missing field(s): id",
    "Record 10: must be an object with fields, got 'T010'",
]


def test_exported_invalid_rows_read_back(tmp_path):
    df = transactions_to_frame(TRANSACTIONS)
    export_reports(df, tmp_path, analyzed_file=tmp_path / "data.json", errors=ERRORS)

    rows = pd.read_csv(tmp_path / "invalid_rows.csv", dtype=str, keep_default_na=False)
    assert rows.to_dict("records") == [
        {"record": "2", "id": "T002",
         "reason": "duplicate id T002, every copy is rejected (records 2, 3)"},
        {"record": "5", "id": "T005", "reason": "amount must be > 0, got -45.0"},
        {"record": "9", "id": "?", "reason": "missing field(s): id"},
        {"record": "10", "id": "", "reason": "must be an object with fields, got 'T010'"},
    ]


def test_invalid_rows_without_errors_is_header_only(tmp_path):
    # Boundary: written even with nothing skipped, so every export has the same files.
    df = transactions_to_frame(TRANSACTIONS)
    export_reports(df, tmp_path, analyzed_file=tmp_path / "data.json", errors=[])
    assert (tmp_path / "invalid_rows.csv").read_text(encoding="utf-8") == "record,id,reason\n"


# ---------- split_error_message ----------

@pytest.mark.parametrize("message, expected", [
    ("Record 4 (T004): amount must be > 0, got -12.0",
     (4, "T004", "amount must be > 0, got -12.0")),
    # The reason may itself contain "): " and parentheses.
    ("Record 2 (T002): duplicate id T002, every copy is rejected (records 2, 3)",
     (2, "T002", "duplicate id T002, every copy is rejected (records 2, 3)")),
    ("Record 10: must be an object with fields, got 'T010'",
     (10, "", "must be an object with fields, got 'T010'")),
    ("something else", ("", "", "something else")),
])
def test_split_error_message(message, expected):
    assert split_error_message(message) == expected


def test_invalid_rows_table_is_indexed_by_record():
    table = invalid_rows(ERRORS[:2])
    assert list(table.index) == [2, 5]
    assert list(table["id"]) == ["T002", "T005"]