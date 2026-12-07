"""Analysis: read the exported CSV with pandas and summarize it.

The CSV comes from storage.export_csv, which writes only validated
transactions, so the data here is always clean. Nothing here prints:
each function returns a DataFrame and cli.py shows it.
"""

from pathlib import Path

import pandas as pd


def load_csv(path: Path) -> pd.DataFrame:
    """Read the analysis CSV and add a "month" column ("YYYY-MM") to group by."""
    df = pd.read_csv(path, parse_dates=["date"])
    df["month"] = df["date"].dt.strftime("%Y-%m")
    return df


def monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """One row per currency and month: income, expenses and balance."""
    table = df.pivot_table(
        index=["currency", "month"], columns="kind",
        values="amount", aggfunc="sum", fill_value=0,
    )
    # A month with no income (or no expenses) still needs both columns.
    table = table.reindex(columns=["income", "expense"], fill_value=0)
    table["balance"] = table["income"] - table["expense"]
    table.columns.name = None
    return table.round(2)


def expenses_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Expenses per category, one column per currency, largest first."""
    expenses = df[df["kind"] == "expense"]
    table = expenses.pivot_table(
        index="category", columns="currency",
        values="amount", aggfunc="sum", fill_value=0,
    )
    table.columns.name = None
    table = table.sort_values(by=list(table.columns), ascending=False)
    return table.round(2)